"""Build data/drops.json from Microsoft's public "What's new in Microsoft Fabric" page.

Source of truth: the Markdown behind learn.microsoft.com/fabric/fundamentals/whats-new
(MicrosoftDocs/fabric-docs on GitHub). It has two tables:

  * Features currently in preview   (feature | learn more)          -> no dates
  * Generally available features    (month | feature | learn more) -> month only

So dates are built up like this, best evidence first:
  1. GA rows carry a month.
  2. A month/year inside a linked blog URL (e.g. "Fabric-September-2026-Feature-Summary").
  3. The first time *this pipeline* saw the item (stored in drops-state.json).
  4. Optional --backfill N: replay the docs file's git history to find real first-seen dates.
  5. The publish day of a linked Fabric blog/community post: from the blogs' RSS feeds (scripts/feed_dates.py),
     else by reading the page (scripts/post_dates.py), when allowed.
Items with none of these stay undated until the pipeline has seen them.

Usage:
  python scripts/update_drops.py                      # normal scheduled run
  python scripts/update_drops.py --source file.md     # parse a local copy (tests)
  python scripts/update_drops.py --backfill 60        # one-off: replay last 60 commits
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(__file__))
from common import DATA_DIR, http_get, now_iso, read_json, record_changes, slugify, today, write_json  # noqa: E402
import feed_dates  # noqa: E402
import post_dates  # noqa: E402

REPO = "MicrosoftDocs/fabric-docs"
DOC_PATH = "docs/fundamentals/whats-new.md"
RAW_URL = f"https://raw.githubusercontent.com/{REPO}/main/{DOC_PATH}"
LEARN_BASE = "https://learn.microsoft.com"

MONTHS = ["january", "february", "march", "april", "may", "june", "july",
          "august", "september", "october", "november", "december"]
MONTH_RE = re.compile(r"(" + "|".join(MONTHS) + r")[-_ ]+(20\d\d)", re.I)

# First path segment of a docs link -> workload. Order of WORKLOADS is the UI order.
PATH_WORKLOAD = {
    "data-factory": "Data Factory", "data-engineering": "Data Engineering",
    "data-warehouse": "Data Warehouse", "real-time-intelligence": "Real-Time Intelligence",
    "real-time-hub": "Real-Time Intelligence", "database": "Databases", "onelake": "OneLake",
    "data-science": "Data Science", "governance": "Governance & Security", "security": "Governance & Security",
    "admin": "Admin & Capacity", "enterprise": "Admin & Capacity", "fundamentals": "Platform",
    "cicd": "Developer & CI/CD", "git-integration": "Developer & CI/CD", "developer": "Developer & CI/CD",
    "mirroring": "OneLake", "power-bi": "Power BI", "iq": "Fabric IQ & AI",
}
KEYWORDS = [  # fallback when the link path says nothing; first match wins
    ("Power BI", ["power bi", "semantic model", "direct lake", "report", "dax", "paginated"]),
    ("Data Factory", ["pipeline", "dataflow", "copy job", "data factory", "connector", "airflow"]),
    ("Real-Time Intelligence", ["eventstream", "eventhouse", "kql", "real-time", "activator", "anomaly"]),
    ("Data Warehouse", ["warehouse", "sql analytics endpoint"]),
    ("Databases", ["sql database", "cosmos", "postgres", "database hub"]),
    ("Data Engineering", ["spark", "notebook", "lakehouse", "livy", "environment", "runtime"]),
    ("Data Science", ["automl", "machine learning", "mlflow", "ai function"]),
    ("OneLake", ["onelake", "shortcut", "mirror", "iceberg", "delta"]),
    ("Fabric IQ & AI", ["copilot", "data agent", "fabric iq", "mcp", "ontology"]),
    ("Governance & Security", ["purview", "sensitivity", "private link", "permission", "governance", "audit", "encryption"]),
    ("Admin & Capacity", ["capacity", "admin", "billing", "tenant", "surge"]),
    ("Developer & CI/CD", ["git", "deployment pipeline", "rest api", "api", "terraform", "cli", "cicd"]),
]
WORKLOADS = ["Data Factory", "Data Engineering", "Data Warehouse", "Real-Time Intelligence", "Databases",
             "OneLake", "Data Science", "Fabric IQ & AI", "Power BI", "Governance & Security",
             "Admin & Capacity", "Developer & CI/CD", "Platform"]

LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
STATUS_TAG_RE = re.compile(r"\s*\((?:Preview|Generally Available|GA|Public Preview)\)", re.I)


def split_row(line: str) -> list[str]:
    line = line.strip()
    if line.startswith("|"):
        line = line[1:]
    if line.endswith("|"):
        line = line[:-1]
    return [c.strip() for c in re.split(r"(?<!\\)\|", line)]


def resolve_link(url: str) -> str:
    url = url.split("?")[0] if "learn.microsoft.com" in url and "view=" not in url else url
    if url.startswith("http"):
        return url
    if url.startswith("/"):
        return f"{LEARN_BASE}/en-us{url}"
    # relative to docs/fundamentals/ -> learn.microsoft.com/fabric/...
    clean = re.sub(r"^(\.\./)+", "", url)
    clean = re.sub(r"\.md(?=$|#)", "", clean)
    if clean.startswith("fundamentals/") or "/" not in clean.split("#")[0]:
        clean = clean.replace("fundamentals/", "", 1)
        return f"{LEARN_BASE}/en-us/fabric/fundamentals/{clean}"
    return f"{LEARN_BASE}/en-us/fabric/{clean}"


def md_to_text(md: str) -> str:
    text = LINK_RE.sub(r"\1", md)
    text = re.sub(r"[*_`]{1,3}", "", text)
    text = re.sub(r"<[^>]+>", "", text)
    return re.sub(r"\s+", " ", text).strip()


def classify(title: str, text: str, raw_links: list[str]) -> str:
    for link in raw_links:
        parts = re.sub(r"^(\.\./)+", "", link).split("/")
        if link.startswith("../") and parts and parts[0] in PATH_WORKLOAD and parts[0] != "fundamentals":
            return PATH_WORKLOAD[parts[0]]
        if "/power-bi/" in link:
            return "Power BI"
    hay = f"{title} {text}".lower()
    for workload, words in KEYWORDS:
        if any(w in hay for w in words):
            return workload
    return "Platform"


def date_from_links(links: list[str]) -> str | None:
    for link in links:
        m = MONTH_RE.search(link)
        if m:
            return f"{m.group(2)}-{MONTHS.index(m.group(1).lower()) + 1:02d}-01"
    return None


def month_to_date(label: str) -> str | None:
    m = MONTH_RE.search(label)
    return f"{m.group(2)}-{MONTHS.index(m.group(1).lower()) + 1:02d}-01" if m else None


def parse_whats_new(markdown: str) -> list[dict]:
    """Parse the two tables into raw rows (no dates beyond what the page itself states)."""
    section = None
    rows: list[dict] = []
    for line in markdown.splitlines():
        if line.startswith("## "):
            head = line[3:].strip().lower()
            section = "preview" if "preview" in head else "ga" if "generally available" in head else None
            continue
        if section is None or not line.lstrip().startswith("|"):
            continue
        cells = split_row(line)
        plain = [c.replace("*", "").strip().lower() for c in cells]
        if not cells or set("".join(cells)) <= set(":- ") or "feature" in plain[:2] or plain[0] == "month":
            continue
        if section == "preview" and len(cells) >= 2:
            month_label, title_md, body_md = "", cells[0], "|".join(cells[1:])
        elif section == "ga" and len(cells) >= 3:
            month_label, title_md, body_md = cells[0], cells[1], "|".join(cells[2:])
        else:
            continue
        raw_links = [m.group(2) for m in LINK_RE.finditer(body_md)] + [m.group(2) for m in LINK_RE.finditer(title_md)]
        title_full = md_to_text(title_md)
        if not title_full:
            continue
        title = STATUS_TAG_RE.sub("", title_full).strip()
        links = []
        for m in LINK_RE.finditer(body_md):
            url = resolve_link(m.group(2))
            if url not in [l["url"] for l in links]:
                links.append({"label": md_to_text(m.group(1))[:90], "url": url})
        rows.append({
            "section": section, "month_label": md_to_text(month_label), "title": title,
            "summary": md_to_text(body_md)[:420], "links": links[:4],
            "workload": classify(title, md_to_text(body_md), raw_links),
            "tagged_preview": bool(re.search(r"\(Preview\)", title_full, re.I)),
            "tagged_ga": bool(re.search(r"\(Generally Available\)", title_full, re.I)),
        })
    return rows


def key_for(title: str) -> str:
    return slugify(STATUS_TAG_RE.sub("", title))


def build(rows: list[dict], state: dict, first_seen_default: str | None) -> tuple[list[dict], list[dict]]:
    """Merge parsed rows with state. Returns (items, new_items)."""
    items, new_items = [], []
    for r in rows:
        key = key_for(r["title"])
        status = "preview" if r["section"] == "preview" else "ga"
        st = state.setdefault(key, {"first_seen": first_seen_default, "seen_as": []})
        prev_seen = list(st["seen_as"])
        if status not in st["seen_as"]:
            st["seen_as"].append(status)
        just_went_ga = status == "ga" and "preview" in prev_seen and "ga" not in prev_seen
        if just_went_ga:
            st["went_ga"] = True
        if status == "ga" and not st.get("ga_seen") and (st.get("_new") or just_went_ga):
            st["ga_seen"] = today()
        link_date = date_from_links([l["url"] for l in r["links"]])
        ga_date = month_to_date(r["month_label"]) if status == "ga" else None
        if status == "ga":
            ga_seen = st.get("ga_seen")
            post = st.get("post_date")
            if ga_seen and (not ga_date or ga_seen[:7] == ga_date[:7]):
                date_val, precision, basis = ga_seen, "day", "added-to-docs"
            elif post and ga_date and post[:7] == ga_date[:7]:  # only trust a post from the GA month itself
                date_val, precision, basis = post, "day", "linked-post"
            elif ga_date:
                date_val, precision, basis = ga_date, "month", "ga-month"
            else:
                date_val, precision, basis = st.get("first_seen"), "day", "first-seen"
        else:
            if st.get("first_seen") and st.get("first_seen_basis") == "history":
                date_val, precision, basis = st["first_seen"], "day", "git-history"
            elif st.get("post_date"):
                date_val, precision, basis = st["post_date"], "day", "linked-post"
            elif link_date:
                date_val, precision, basis = link_date, "month", "linked-post"
            elif st.get("first_seen") and st.get("first_seen_basis") == "run":
                date_val, precision, basis = st["first_seen"], "day", "first-seen"
            else:
                date_val, precision, basis = None, None, None
        went_ga = bool(st.get("went_ga"))
        item = {
            "id": key, "title": r["title"], "summary": r["summary"], "status": status,
            "workload": r["workload"], "date": date_val, "date_precision": precision, "date_basis": basis,
            "went_ga": went_ga, "links": r["links"],
        }
        items.append(item)
        if st.get("_new"):
            new_items.append({**item, "event": "new"})
        elif just_went_ga:
            new_items.append({**item, "event": "went_ga"})
    return items, new_items


def run(markdown: str, backfill_markdowns: list[tuple[str, str]] | None = None) -> dict:
    state_path = DATA_DIR / "drops-state.json"
    state = read_json(state_path, {}) or {}
    bootstrap = not state

    # Optional history replay: oldest -> newest, record the first commit date each key appears.
    for commit_date, md in backfill_markdowns or []:
        for r in parse_whats_new(md):
            key = key_for(r["title"])
            if key not in state:
                state[key] = {"first_seen": commit_date, "first_seen_basis": "history",
                              "seen_as": ["preview" if r["section"] == "preview" else "ga"]}
            else:
                s = "preview" if r["section"] == "preview" else "ga"
                if s not in state[key]["seen_as"]:
                    state[key]["seen_as"].append(s)
                # Items already known from an earlier run (cold start, or first seen live) get their real
                # first-listed date from history. Oldest commit comes first, so the first write wins.
                if state[key].get("first_seen_basis") != "history":
                    state[key]["first_seen"], state[key]["first_seen_basis"] = commit_date, "history"
            if r["section"] == "ga" and not state[key].get("ga_seen"):
                state[key]["ga_seen"] = commit_date  # first day the GA row existed on Microsoft's page
        bootstrap = False

    rows = parse_whats_new(markdown)
    run_date = today()
    for r in rows:
        key = key_for(r["title"])
        if key not in state:
            # First sighting by this pipeline. On a cold start we do NOT pretend everything
            # shipped today; only items first seen on later runs get a first-seen date.
            state[key] = {"first_seen": None if bootstrap else run_date,
                          "first_seen_basis": None if bootstrap else "run", "seen_as": [], "_new": not bootstrap}
    feeds = feed_dates.refresh()
    post_stats = post_dates.enrich(rows, state, key_for, lookup=feeds.lookup)
    print("post_dates:", json.dumps(post_stats))
    items, new_items = build(rows, state, None)
    for st in state.values():
        st.pop("_new", None)

    # sort: dated newest-first, then undated alphabetically
    items.sort(key=lambda i: (i["date"] is None, "" if i["date"] is None else _neg(i["date"]), i["title"].lower()))
    payload = {
        "generated_at": now_iso(), "source": f"https://github.com/{REPO}/blob/main/{DOC_PATH}",
        "learn_url": f"{LEARN_BASE}/en-us/fabric/fundamentals/whats-new",
        "workloads": WORKLOADS, "counts": {
            "total": len(items), "preview": sum(i["status"] == "preview" for i in items),
            "ga": sum(i["status"] == "ga" for i in items), "went_ga": sum(i["went_ga"] for i in items),
            "undated": sum(i["date"] is None for i in items)},
        "items": items,
    }
    changed = write_json(DATA_DIR / "drops.json", payload)
    write_json(state_path, state)
    record_changes("drops", [{"id": i["id"], "title": i["title"], "status": i["status"], "event": i["event"],
                              "workload": i["workload"], "url": (i["links"][0]["url"] if i["links"] else payload["learn_url"])}
                             for i in new_items])
    return {"changed": changed, "counts": payload["counts"], "new": len(new_items)}


def _neg(iso: str) -> str:
    """Sort key that orders ISO dates descending when sorted ascending."""
    y, m, d = (int(x) for x in iso.split("-"))
    return f"{99999999 - (y * 10000 + m * 100 + d):08d}"


def fetch_history(limit: int) -> list[tuple[str, str]]:
    """Return [(commit_date, markdown)] oldest-first for the last `limit` commits of the docs file."""
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    commits: list[dict] = []
    page = 1
    while len(commits) < limit:  # the API caps each page at 100, so keep paging
        per = min(100, limit - len(commits))
        api = f"https://api.github.com/repos/{REPO}/commits?path={DOC_PATH}&per_page={per}&page={page}"
        batch = json.loads(http_get(api, token=token, accept="application/vnd.github+json"))
        commits += batch
        if len(batch) < per:
            break
        page += 1
    out = []
    for c in reversed(commits[:limit]):  # oldest first
        sha, when = c["sha"], c["commit"]["committer"]["date"][:10]
        md = http_get(f"https://raw.githubusercontent.com/{REPO}/{sha}/{DOC_PATH}").decode("utf-8", "replace")
        out.append((when, md))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", help="local markdown file instead of fetching from GitHub")
    ap.add_argument("--backfill", type=int, default=0, help="replay N commits of history for first-seen dates")
    args = ap.parse_args()
    if args.source:
        markdown = open(args.source, encoding="utf-8").read()
    else:
        markdown = http_get(RAW_URL).decode("utf-8", "replace")
    history = fetch_history(args.backfill) if args.backfill else None
    result = run(markdown, history)
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
