"""Build data/videos.json from the Hey Fabricators YouTube channel's public RSS feed.

No API key needed. YouTube's feed only exposes the latest ~15 uploads, so each run merges
with the existing file and the archive grows over time.

Env: HQ_YT_FEED_FILE parses a local XML file instead of fetching (used for tests).
"""
from __future__ import annotations

import json
import os
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(__file__))
from common import DATA_DIR, http_get, now_iso, read_json, record_changes, write_json  # noqa: E402

CHANNEL_ID = "UCjsYKYnqkgN-t0ThciAfzyw"
CHANNEL_URL = "https://www.youtube.com/@Hey-Fabricators"
FEED_URL = f"https://www.youtube.com/feeds/videos.xml?channel_id={CHANNEL_ID}"
NS = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015",
      "m": "http://search.yahoo.com/mrss/"}


def parse_feed(xml_bytes: bytes) -> list[dict]:
    root = ET.fromstring(xml_bytes)
    out = []
    for e in root.findall("a:entry", NS):
        vid = e.findtext("yt:videoId", namespaces=NS)
        if not vid:
            continue
        group = e.find("m:group", NS)
        desc = (group.findtext("m:description", namespaces=NS) if group is not None else "") or ""
        stats = group.find("m:community/m:statistics", NS) if group is not None else None
        out.append({
            "id": vid, "title": (e.findtext("a:title", namespaces=NS) or "").strip(),
            "published": e.findtext("a:published", namespaces=NS),
            "url": f"https://www.youtube.com/watch?v={vid}",
            "thumbnail": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg",
            "description": " ".join(desc.split())[:280],
            "views": int(stats.get("views")) if stats is not None and stats.get("views") else None,
            "is_short": "/shorts/" in (e.find("a:link", NS).get("href", "") if e.find("a:link", NS) is not None else ""),
        })
    return out


def main() -> int:
    local = os.environ.get("HQ_YT_FEED_FILE")
    xml_bytes = open(local, "rb").read() if local else http_get(FEED_URL)
    fresh = parse_feed(xml_bytes)

    old = read_json(DATA_DIR / "videos.json", {}) or {}
    merged = {v["id"]: v for v in old.get("videos", [])}
    new = [v for v in fresh if v["id"] not in merged] if old else []
    for v in fresh:
        merged[v["id"]] = {**merged.get(v["id"], {}), **v}  # refresh titles/views
    videos = sorted(merged.values(), key=lambda v: v.get("published") or "", reverse=True)

    write_json(DATA_DIR / "videos.json", {"generated_at": now_iso(), "channel_id": CHANNEL_ID,
                                          "channel_url": CHANNEL_URL, "videos": videos})
    record_changes("videos", [{"id": v["id"], "title": v["title"], "url": v["url"], "event": "new"} for v in new])
    print(json.dumps({"videos": len(videos), "new": len(new)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
