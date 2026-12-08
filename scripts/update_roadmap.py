"""Build data/roadmap.json from Microsoft's Fabric roadmap (roadmap.fabric.microsoft.com).

The roadmap site is a Power Pages app that loads one JSON document per product area:
    https://roadmap.fabric.microsoft.com/fabric-json/?productId=<guid>
The product list (id, name, query string) is embedded in the front page, so we read it from there and fall
back to the last list we saw. A product whose download fails keeps its previous items, so one bad day never
empties the page.

Usage:
  python scripts/update_roadmap.py
Tests: HQ_ROADMAP_DIR=<dir> reads <dir>/home.html and <dir>/product-<guid>.json instead of the network.
"""
from __future__ import annotations

import html as htmllib
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))
from common import DATA_DIR, http_get, now_iso, read_json, today, write_json  # noqa: E402

BASE = "https://roadmap.fabric.microsoft.com"
PRODUCT_RE = re.compile(
    r'ProductFamily\.id\s*=\s*"([0-9a-f-]{36})";\s*ProductFamily\.name\s*=\s*"([^"]+)";\s*ProductFamily\.queryString\s*=\s*"([^"]*)"', re.I)
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"]
QUARTER_RE = re.compile(r"\bQ([1-4])\s*(?:CY)?\s*(20\d\d)\b", re.I)
MONTH_RE = re.compile(r"\b(" + "|".join(MONTHS) + r")\s+(20\d\d)\b", re.I)
YEAR_RE = re.compile(r"\b(20\d\d)\b")


def fetch(path: str, fixture: str):
    d = os.environ.get("HQ_ROADMAP_DIR")
    if d:
        p = os.path.join(d, fixture)
        return open(p, encoding="utf-8").read() if os.path.exists(p) else None
    return http_get(BASE + path, timeout=45).decode("utf-8", "replace")


def clean(text: str, limit: int = 460) -> str:
    text = htmllib.unescape(re.sub(r"<[^>]+>", " ", text or ""))
    text = re.sub(r"\s+", " ", text).strip()
    return text if len(text) <= limit else text[: limit - 1].rsplit(" ", 1)[0] + "…"


def when_parts(label: str) -> tuple[str, int]:
    """('Q4 2025', 202512) – a display label and a sortable number (the end of the period)."""
    label = (label or "").strip()
    m = QUARTER_RE.search(label)
    if m:
        q, y = int(m.group(1)), int(m.group(2))
        return f"Q{q} {y}", y * 100 + q * 3
    m = MONTH_RE.search(label)
    if m:
        mo, y = MONTHS.index(m.group(1).lower()) + 1, int(m.group(2))
        return f"{m.group(1).capitalize()} {y}", y * 100 + mo
    m = YEAR_RE.search(label)
    if m:
        return label, int(m.group(1)) * 100 + 12
    return label or "Date to be announced", 999999


def norm_type(raw: str) -> str:
    t = (raw or "").lower()
    if "preview" in t:
        return "preview"
    if "general availab" in t or t.strip() in ("ga", "general availability"):
        return "ga"
    return "other"


def norm_status(raw: str) -> str:
    t = (raw or "").lower()
    if "ship" in t or "releas" in t or "complete" in t:
        return "shipped"
    if "plan" in t:
        return "planned"
    if "cancel" in t:
        return "cancelled"
    return "planned" if not t else t


KEYS = ["ReleaseItemID", "FeatureName", "ReleaseDate", "ReleaseType", "ReleaseTypeValue", "ReleaseStatus",
        "ReleaseStatusValue", "ReleaseSemester", "ProductID", "ProductName", "isPublishExternally", "FeatureDescription"]


def parse_results(raw: str) -> list[dict]:
    """Parse the feed. Falls back to field-by-field extraction when the JSON is malformed (the feed sometimes
    has unescaped double quotes inside a description, which no strict parser accepts)."""
    raw = raw.lstrip("\ufeff")
    try:
        return json.loads(raw, strict=False).get("results", [])
    except json.JSONDecodeError:
        pass
    out = []
    for chunk in raw.split('"ReleaseItemID"')[1:]:
        chunk = '"ReleaseItemID"' + chunk
        marks = sorted((m.start(), m.end(), m.group(1)) for m in re.finditer(r'"(' + "|".join(KEYS) + r')"\s*:\s*"', chunk))
        rec = {}
        for n, (start, end, key) in enumerate(marks):
            stop = marks[n + 1][0] if n + 1 < len(marks) else len(chunk)
            val = chunk[end:stop].rstrip()
            val = val.rstrip("{}], \t\r\n")  # trailing separators and the next object's opening brace
            if val.endswith('"'):
                val = val[:-1]
            rec[key] = val.replace('\\"', '"').replace("\\n", " ").replace("\\r", " ").replace("\\t", " ")
        if rec.get("ReleaseItemID"):
            out.append(rec)
    if not out:
        raise ValueError("feed is not valid JSON and nothing could be recovered")
    print(f"roadmap: feed was malformed JSON; recovered {len(out)} items field by field")
    return out


def load_products(previous: dict) -> list[dict]:
    products = []
    try:
        page = fetch("/", "home.html") or ""
        seen = set()
        for pid, name, qs in PRODUCT_RE.findall(page):
            if pid not in seen:
                seen.add(pid)
                products.append({"id": pid, "name": htmllib.unescape(name), "query": qs})
    except Exception as e:
        print(f"roadmap: couldn't read the product list ({e}); using the last known one")
    return products or previous.get("products", [])


def main() -> int:
    path = DATA_DIR / "roadmap.json"
    prev = read_json(path, {}) or {}
    state_path = DATA_DIR / "roadmap-state.json"
    state = read_json(state_path, {}) or {}  # id -> {"first_seen", "when"}

    products = load_products(prev)
    if not products:
        print("roadmap: no products known, leaving roadmap.json alone")
        return 0

    prev_by_product: dict[str, list[dict]] = {}
    for it in prev.get("items", []):
        prev_by_product.setdefault(it["product_id"], []).append(it)

    items: list[dict] = []
    ok = failed = 0
    failed_names: list[str] = []
    for p in products:
        results, err = None, None
        for attempt in (1, 2):  # one retry: the big product files occasionally time out
            try:
                raw = fetch(f"/fabric-json/?productId={p['id']}", f"product-{p['id']}.json")
                if raw is None:
                    raise RuntimeError("no data")
                results = parse_results(raw)
                break
            except Exception as e:
                err = e
        if results is None:
            e = err
            failed += 1
            failed_names.append(p["name"])
            print(f"roadmap: {p['name']} failed ({e}); keeping its previous {len(prev_by_product.get(p['id'], []))} items")
            items += prev_by_product.get(p["id"], [])
            continue
        ok += 1
        if not results:
            print(f"roadmap: {p['name']} returned no items")
        for r in results:
            if str(r.get("isPublishExternally", "true")).lower() == "false":
                continue
            rid = r.get("ReleaseItemID") or ""
            title = clean(r.get("FeatureName"), 140)
            if not rid or not title:
                continue
            label, sort = when_parts(r.get("ReleaseDate", ""))
            st = state.setdefault(rid, {"first_seen": today(), "when": label})
            moved_from = None
            if st.get("when") and st["when"] != label:
                moved_from, st["when"] = st["when"], label  # the date changed since we last looked
            elif st.get("moved_from"):
                moved_from = st["moved_from"]
            if moved_from:
                st["moved_from"] = moved_from
            items.append({
                "id": rid, "title": title, "product_id": p["id"], "product": p["name"],
                "type": norm_type(r.get("ReleaseType")), "type_label": r.get("ReleaseType") or "",
                "status": norm_status(r.get("ReleaseStatus")), "when": label, "sort": sort,
                "wave": clean(r.get("ReleaseSemester"), 60), "description": clean(r.get("FeatureDescription")),
                "url": f"{BASE}/?product={p['query']}" if p.get("query") else BASE,
                "first_seen": st["first_seen"], "moved_from": moved_from,
            })
    if ok == 0:
        print("roadmap: every product failed; keeping the previous file")
        return 0

    # planned first (soonest first), then shipped (most recent first)
    items.sort(key=lambda i: (i["status"] != "planned", i["sort"] if i["status"] == "planned" else -i["sort"], i["title"].lower()))
    payload = {
        "generated_at": now_iso(), "source": BASE, "products": products, "failed_products": failed_names,
        "counts": {"total": len(items), "planned": sum(i["status"] == "planned" for i in items),
                   "shipped": sum(i["status"] == "shipped" for i in items), "products": len(products)},
        "items": items,
    }
    changed = write_json(path, payload)
    write_json(state_path, state)
    print(json.dumps({"changed": changed, "products_ok": ok, "products_failed": failed, **payload["counts"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
