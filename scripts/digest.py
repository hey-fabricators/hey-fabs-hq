"""Weekly email digest of what's new, sent through Buttondown. DISABLED unless switched on.

It only does anything when BOTH are true:
  * BUTTONDOWN_API_KEY secret is set, and
  * the repo variable DIGEST_ENABLED is "true" (or you pass --force).
Mode (repo variable DIGEST_MODE): "draft" (default - creates a draft in Buttondown for you to review)
or "send" (sends to subscribers). Nothing is sent when nothing changed.

How "what's new" is worked out: digest-state.json (on the data branch) remembers every drop and roadmap item
as of the last digest. This run diffs today's data against it. The very first run only records that baseline.
Runs at most once a week (Mondays, or whenever 6.5+ days have passed since the last digest).

Usage: python scripts/digest.py [--dry-run] [--force]
  --dry-run  print the email, change nothing, send nothing (works with no API key)
  --force    ignore the weekday / 6.5-day gate (still needs the key unless --dry-run)
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(__file__))
from common import DATA_DIR, now_iso, read_json, write_json  # noqa: E402

SITE_URL = os.environ.get("HQ_SITE_URL", "https://hey-fabricators.github.io/hey-fabs-hq/")
STATE = DATA_DIR / "digest-state.json"
MAX_PER_SECTION = 12
GATE_DAYS = 6.5


def snapshot(drops: dict, roadmap: dict) -> dict:
    return {
        "drops": {d["id"]: d.get("status") for d in drops.get("items", [])},
        "roadmap": {r["id"]: {"status": r.get("status"), "when": r.get("when")} for r in roadmap.get("items", [])},
    }


def diff(old: dict, drops: dict, roadmap: dict) -> dict:
    d_by = {d["id"]: d for d in drops.get("items", [])}
    r_by = {r["id"]: r for r in roadmap.get("items", [])}
    out = {"new_drops": [], "went_ga": [], "rm_new": [], "rm_shipped": [], "rm_moved": []}
    for i, d in d_by.items():
        was = old["drops"].get(i)
        if was is None:
            out["new_drops"].append(d)
        elif was == "preview" and d.get("status") == "ga":
            out["went_ga"].append(d)
    for i, r in r_by.items():
        was = old["roadmap"].get(i)
        if was is None:
            if r.get("status") == "planned":
                out["rm_new"].append(r)
        elif was["status"] == "planned" and r.get("status") == "shipped":
            out["rm_shipped"].append(r)
        elif was["status"] == "planned" and r.get("status") == "planned" and was["when"] != r.get("when"):
            out["rm_moved"].append((r, was["when"]))
    return out


def has_changes(ch: dict) -> bool:
    return any(ch.values())


def _section(title: str, lines: list[str], total: int) -> str:
    if not lines:
        return ""
    more = f"\n\n…and {total - len(lines)} more on [Hey Fabs HQ]({SITE_URL})." if total > len(lines) else ""
    return f"## {title}\n\n" + "\n".join(lines) + more + "\n\n"


def render(ch: dict, today: str) -> tuple[str, str]:
    def drop_line(d):
        tag = "Preview" if d.get("status") == "preview" else "GA"
        link = (d.get("links") or [{}])[0].get("url") or f"{SITE_URL}#drops"
        return f"- **{d['title']}** ({d.get('workload', 'Fabric')}, {tag}) – [details]({link})"

    def rm_line(r):
        what = "going GA" if r.get("type") == "ga" else "going to preview" if r.get("type") == "preview" else "planned"
        return f"- **{r['title']}** ({r['product']}, {what}, target {r['when']})"

    new, ga = ch["new_drops"], ch["went_ga"]
    body = f"Here's what changed in Microsoft Fabric since last week.\n\n"
    body += _section("New in Fabric", [drop_line(d) for d in new[:MAX_PER_SECTION]], len(new))
    body += _section("Now generally available", [drop_line(d) for d in ga[:MAX_PER_SECTION]], len(ga))
    body += _section("Newly on the roadmap", [rm_line(r) for r in ch["rm_new"][:MAX_PER_SECTION]], len(ch["rm_new"]))
    body += _section("Roadmap dates that moved",
                     [f"- **{r['title']}** ({r['product']}): {old} → {r['when']}" for r, old in ch["rm_moved"][:MAX_PER_SECTION]],
                     len(ch["rm_moved"]))
    body += _section("Roadmap items that shipped", [rm_line(r) for r in ch["rm_shipped"][:MAX_PER_SECTION]], len(ch["rm_shipped"]))
    body += f"---\n\nFull timeline and roadmap: [Hey Fabs HQ]({SITE_URL}). Made by the Hey Fabricators! team."
    counts = len(new) + len(ga)
    subject = f"Fabric weekly: {counts} update{'s' if counts != 1 else ''}" if counts else "Fabric weekly: roadmap changes"
    return f"{subject} ({today})", body


def push(subject: str, body: str, mode: str, key: str) -> None:
    payload = {"subject": subject, "body": body, "status": "about_to_send" if mode == "send" else "draft"}
    headers = {"Content-Type": "application/json", "Authorization": f"Token {key}"}
    if mode == "send":
        headers["X-Buttondown-Live-Dangerously"] = "true"  # Buttondown requires this the first time a key sends live
    req = urllib.request.Request("https://api.buttondown.com/v1/emails", data=json.dumps(payload).encode(), headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            print(f"digest: Buttondown accepted it as '{payload['status']}' (HTTP {resp.status})")
    except urllib.error.HTTPError as e:
        raise SystemExit(f"digest: Buttondown refused it (HTTP {e.code}): {e.read().decode()[:400]}")


def main(argv: list[str]) -> int:
    dry, force = "--dry-run" in argv, "--force" in argv
    key = os.environ.get("BUTTONDOWN_API_KEY", "")
    enabled = os.environ.get("DIGEST_ENABLED", "").lower() == "true"
    mode = os.environ.get("DIGEST_MODE", "draft").lower()
    if not dry and not (enabled and key) and not force:
        print("digest: disabled (set DIGEST_ENABLED=true and the BUTTONDOWN_API_KEY secret to switch on)")
        return 0
    if not dry and not key:
        print("digest: no BUTTONDOWN_API_KEY; nothing to do")
        return 0

    drops, roadmap = read_json(DATA_DIR / "drops.json", {}) or {}, read_json(DATA_DIR / "roadmap.json", {}) or {}
    if not drops.get("items"):
        print("digest: no drops data yet")
        return 0
    state = read_json(STATE, None)
    now = datetime.now(timezone.utc)
    snap = snapshot(drops, roadmap)

    if state is None:  # first ever run: just remember where we are
        if not dry:
            write_json(STATE, {"last_digest": now_iso(), **snap})
        print("digest: baseline recorded; first email goes out after the next weekly run")
        return 0

    last = datetime.fromisoformat(state["last_digest"])
    age_days = (now - last).total_seconds() / 86400
    if not force and not dry and not (now.weekday() == 0 and age_days >= GATE_DAYS):
        print(f"digest: not due ({age_days:.1f} days since last; goes out on Mondays)")
        return 0

    ch = diff(state, drops, roadmap)
    if not has_changes(ch):
        print("digest: nothing changed this week; skipping the email")
        if not dry:
            write_json(STATE, {"last_digest": now_iso(), **snap})
        return 0

    subject, body = render(ch, now.date().isoformat())
    if dry:
        print(f"SUBJECT: {subject}\n\n{body}")
        return 0
    push(subject, body, mode, key)
    write_json(STATE, {"last_digest": now_iso(), **snap})
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
