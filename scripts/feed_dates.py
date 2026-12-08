"""Publish dates from Microsoft's blog RSS feeds.

Opening each announcement page gets refused (HTTP 403) from GitHub's runners, but feeds are meant to be read
by software, so we use those instead:

  * Fabric blog:              https://blog.fabric.microsoft.com/en-us/blog/feed/?paged=N
                            (currently redirects to the community board feed below, ~20 newest posts)
  * Fabric community blog:    https://community.fabric.microsoft.com/t5/s/rss/board?board.id=fbc_fabricupdatesblogs

Posts are matched by their slug (blog) or numeric id (community, e.g. .../ba-p/5363136). The index is kept in
post-dates.json on the data branch. Each run reads the newest few pages, and also continues a one-off deep
crawl of older pages a bit at a time until the feed runs out. Any refusal (403/429) stops that feed for the run.
"""
from __future__ import annotations

import os
import re
import xml.etree.ElementTree as ET
from datetime import date, datetime
from email.utils import parsedate_to_datetime
from urllib.parse import urlparse

from common import DATA_DIR, http_get, read_json, today, write_json

BLOG_FEED = "https://blog.fabric.microsoft.com/en-us/blog/feed/"
COMMUNITY_FEED = "https://community.fabric.microsoft.com/t5/s/rss/board?board.id=fbc_fabricupdatesblogs"
FRESH_PAGES = 3          # always re-read the newest pages
DEEP_PAGES_PER_RUN = 25  # older pages read per run until the archive is exhausted
MAX_PAGE = 400
MIN_DATE = date(2023, 5, 1)

LOCALE_RE = re.compile(r"^[a-z]{2}(-[a-z]{2,4})?$", re.I)
ID_RE = re.compile(r"(?:/ba-p/|/blog/[^/]+/[^/]+/|/blog/fbc_[a-z]+/[^/]+/)(\d{5,9})(?:[/?#]|$)", re.I)


def blog_slug(url: str) -> str | None:
    """.../en-US/blog/<slug>/ or .../blog/<slug>?ft=All  ->  <slug> (lower case)."""
    p = urlparse(url)
    if "blog.fabric.microsoft.com" not in p.netloc.lower():
        return None
    parts = [x for x in p.path.split("/") if x]
    if "blog" not in parts:
        return None
    rest = parts[parts.index("blog") + 1:]
    if not rest or (len(rest) == 1 and rest[0].lower() == "feed"):
        return None
    return rest[0].lower()


def community_id(url: str) -> str | None:
    if "community.fabric.microsoft.com" not in urlparse(url).netloc.lower():
        return None
    m = ID_RE.search(url)
    return m.group(1) if m else None


def _date(text: str) -> date | None:
    text = (text or "").strip()
    d = None
    try:
        d = parsedate_to_datetime(text).date()
    except (TypeError, ValueError):
        m = re.search(r"(20\d\d)-(\d\d)-(\d\d)", text)
        if m:
            try:
                d = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            except ValueError:
                d = None
    return d if d and MIN_DATE <= d <= date.today() else None


def parse_feed(xml: str) -> list[tuple[str, date]]:
    """[(link, publish date)] from RSS 2.0 / Atom. Falls back to a regex when the XML is malformed."""
    items: list[tuple[str, date]] = []
    try:
        root = ET.fromstring(xml.encode("utf-8") if isinstance(xml, str) else xml)
        for el in root.iter():
            tag = el.tag.split("}")[-1]
            if tag not in ("item", "entry"):
                continue
            link = date_txt = None
            for ch in el:
                t = ch.tag.split("}")[-1]
                if t == "link":
                    link = (ch.text or ch.attrib.get("href") or "").strip() or link
                elif t in ("pubDate", "published", "date") and not date_txt:
                    date_txt = ch.text
                elif t == "updated" and not date_txt:
                    date_txt = ch.text
                elif t == "guid" and not link and (ch.text or "").startswith("http"):
                    link = ch.text.strip()
            d = _date(date_txt or "")
            if link and d:
                items.append((link, d))
        return items
    except ET.ParseError:
        pass
    for block in re.findall(r"<item\b.*?</item>", xml, re.S | re.I):
        link = re.search(r"<link>\s*(?:<!\[CDATA\[)?\s*([^<\s]+)", block, re.I)
        dt = re.search(r"<(?:pubDate|dc:date)>\s*([^<]+)<", block, re.I)
        d = _date(dt.group(1)) if dt else None
        if link and d:
            items.append((link.group(1), d))
    return items


def _fetch(name: str, url: str) -> str | None:
    fixtures = os.environ.get("HQ_FEEDS_DIR")
    if fixtures:  # tests
        path = os.path.join(fixtures, name + ".xml")
        return open(path, encoding="utf-8").read() if os.path.exists(path) else None
    return http_get(url, timeout=30, accept="application/rss+xml, application/xml;q=0.9, */*;q=0.5").decode("utf-8", "replace")


class FeedIndex:
    def __init__(self, data: dict):
        self.data = data
        self.blog = data.setdefault("blog", {})
        self.community = data.setdefault("community", {})
        self.stats = {"blog_pages": 0, "community_items": 0, "new_dates": 0, "blocked": [], "errors": []}

    def lookup(self, url: str) -> str | None:
        slug = blog_slug(url)
        if slug and slug in self.blog:
            return self.blog[slug]
        cid = community_id(url)
        if cid and cid in self.community:
            return self.community[cid]
        return None

    def _add(self, link: str, d: date) -> None:
        d_s = d.isoformat()
        slug, cid = blog_slug(link), community_id(link)
        if slug and self.blog.get(slug) != d_s:
            self.blog[slug] = d_s; self.stats["new_dates"] += 1
        if cid and self.community.get(cid) != d_s:
            self.community[cid] = d_s; self.stats["new_dates"] += 1


def refresh() -> FeedIndex:
    path = DATA_DIR / "post-dates.json"
    idx = FeedIndex(read_json(path, {}) or {})
    d = idx.data

    def read_blog_page(n: int) -> int | None:
        """Returns number of items on the page, or None when we should stop (refused / error)."""
        url = BLOG_FEED + (f"?paged={n}" if n > 1 else "")
        try:
            xml = _fetch(f"blog-{n}", url)
        except Exception as e:
            msg = str(e)
            (idx.stats["blocked"] if any(c in msg for c in ("403", "429")) else idx.stats["errors"]).append(f"blog p{n}: {msg[:60]}")
            return None
        if xml is None:
            return 0
        items = parse_feed(xml)
        idx.stats["blog_pages"] += 1
        for link, dt in items:
            idx._add(link, dt)
        return len(items)

    # newest pages every run
    for n in range(1, FRESH_PAGES + 1):
        got = read_blog_page(n)
        if got is None or got == 0:
            break
    # one-off deep crawl of the archive, a slice per run
    if not d.get("blog_done") and not idx.stats["blocked"] and not idx.stats["errors"]:
        n = max(int(d.get("blog_next_page", FRESH_PAGES + 1)), FRESH_PAGES + 1)
        for _ in range(DEEP_PAGES_PER_RUN):
            if n > MAX_PAGE:
                d["blog_done"] = True
                break
            before = idx.stats["new_dates"]
            got = read_blog_page(n)
            if got is None:
                break
            # An empty page is the end of the archive. A page that adds nothing new means the feed isn't
            # really paged (the blog feed currently redirects to the community board feed), so stop wasting requests.
            if got == 0 or idx.stats["new_dates"] == before:
                d["blog_done"] = True
                break
            n += 1
        d["blog_next_page"] = n

    # community board feed (newest posts)
    try:
        xml = _fetch("community", COMMUNITY_FEED)
        for link, dt in (parse_feed(xml) if xml else []):
            idx._add(link, dt); idx.stats["community_items"] += 1
    except Exception as e:
        msg = str(e)
        (idx.stats["blocked"] if any(c in msg for c in ("403", "429")) else idx.stats["errors"]).append(f"community: {msg[:60]}")

    d["checked"] = today()
    write_json(path, d)
    print("feed_dates:", {**idx.stats, "blog_known": len(idx.blog), "community_known": len(idx.community),
                          "blog_next_page": d.get("blog_next_page"), "blog_done": bool(d.get("blog_done"))})
    return idx
