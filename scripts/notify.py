"""Send push notifications (OneSignal) for anything new this run.

Reads data/changes/*.json written by the update scripts. Does nothing unless both
ONESIGNAL_APP_ID and ONESIGNAL_API_KEY are set, so the pipeline works fine without push.

Segments: subscribers can be tagged `drops`, `videos`, `repos` = "1" (the site's
Notifications panel sets these). A topic with no subscribers is simply not delivered.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(__file__))
from common import CHANGES_DIR, read_json  # noqa: E402

SITE_URL = os.environ.get("HQ_SITE_URL", "https://hey-fabricators.github.io/hq/")
MAX_PER_TOPIC = 3  # never spam: summarise anything beyond this


def build_messages() -> list[dict]:
    msgs = []
    drops = (read_json(CHANGES_DIR / "drops.json", {}) or {}).get("items", [])
    new = [d for d in drops if d.get("event") == "new"]
    ga = [d for d in drops if d.get("event") == "went_ga"]
    for d in ga[:MAX_PER_TOPIC]:
        msgs.append({"topic": "drops", "title": "Now GA in Fabric", "body": d["title"], "url": f"{SITE_URL}#drops"})
    for d in new[:MAX_PER_TOPIC]:
        tag = "Preview" if d.get("status") == "preview" else "GA"
        msgs.append({"topic": "drops", "title": f"New Fabric drop ({tag})", "body": d["title"], "url": f"{SITE_URL}#drops"})
    extra = max(0, len(new) - MAX_PER_TOPIC) + max(0, len(ga) - MAX_PER_TOPIC)
    if extra:
        msgs.append({"topic": "drops", "title": "More Fabric drops", "body": f"{extra} more updates on Hey Fabs HQ", "url": f"{SITE_URL}#drops"})
    for v in (read_json(CHANGES_DIR / "videos.json", {}) or {}).get("items", [])[:MAX_PER_TOPIC]:
        msgs.append({"topic": "videos", "title": "New Hey Fabricators! video", "body": v["title"], "url": v["url"]})
    for r in (read_json(CHANGES_DIR / "repos.json", {}) or {}).get("items", [])[:MAX_PER_TOPIC]:
        msgs.append({"topic": "repos", "title": "New Hey Fabs repo", "body": r["title"], "url": r["url"]})
    return msgs


def send(msg: dict, app_id: str, api_key: str) -> int:
    payload = {"app_id": app_id, "target_channel": "push", "headings": {"en": msg["title"]},
               "contents": {"en": msg["body"]}, "url": msg["url"],
               "filters": [{"field": "tag", "key": msg["topic"], "relation": "=", "value": "1"}]}
    req = urllib.request.Request("https://api.onesignal.com/notifications", data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json", "Authorization": f"Key {api_key}"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.status


def main() -> int:
    msgs = build_messages()
    app_id, api_key = os.environ.get("ONESIGNAL_APP_ID"), os.environ.get("ONESIGNAL_API_KEY")
    if not msgs:
        print("notify: nothing new")
        return 0
    if not (app_id and api_key):
        print(f"notify: {len(msgs)} message(s) ready but ONESIGNAL_* secrets not set; skipping")
        for m in msgs:
            print("  -", m["topic"], "|", m["title"], "|", m["body"])
        return 0
    for m in msgs:
        print("notify:", m["topic"], m["body"], send(m, app_id, api_key))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
