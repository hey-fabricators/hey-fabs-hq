"""Find the publish date of the announcement blog posts that What's new links to.

Microsoft's What's new page has no dates on previews, but many rows link to a Fabric blog or community
post. Opening that post and reading its publish date gives a real day instead of a month (or nothing).

Everything here is best effort: a page that can't be fetched or parsed just stays undated, and the
result (including failures) is cached in drops-state.json so each URL is not hammered on every run.
"""
from __future__ import annotations

import html as htmllib
import json
import os
import re
import time
from datetime import date, timedelta
from urllib.parse import urlparse

from common import http_get, slugify, today

BLOG_HOSTS = ("community.fabric.microsoft.com", "blog.fabric.microsoft.com", "techcommunity.microsoft.com")
MAX_FETCHES_PER_RUN = int(os.environ.get("HQ_MAX_POST_FETCHES", "120"))
RETRY_AFTER_DAYS = 7  # re-try a page that was readable but gave no date after this long
RETRY_ERROR_AFTER_DAYS = 1  # re-try a page that errored (blocked, timeout) after this long
MIN_DATE = date(2023, 5, 1)  # Fabric went GA in Nov 2023; nothing sensible predates its announcement

META_NAMES = ("article:published_time", "og:published_time", "datepublished", "date", "publish_date",
              "pubdate", "dc.date", "dc.date.issued", "parsely-pub-date", "sailthru.date")
META_RE = re.compile(r"<meta\b[^>]*>", re.I)
ATTR_RE = re.compile(r"""([a-zA-Z_:.-]+)\s*=\s*("([^"]*)"|'([^']*)')""")
TIME_RE = re.compile(r"<time\b[^>]*\bdatetime\s*=\s*[\"']([^\"']+)[\"']", re.I)
ISO_RE = re.compile(r"(?<!\d)(20\d\d)-(\d\d)-(\d\d)(?!\d)")  # no \b: "2025-11-18T09:00" has none after the day
US_RE = re.compile(r"(?<!\d)(\d{1,2})-(\d{1,2})-(20\d\d)(?!\d)")  # Khoros/community style: MM-DD-YYYY
JSONLD_RE = re.compile(r"<script[^>]+application/ld\+json[^>]*>(.*?)</script>", re.I | re.S)


def is_blog_url(url: str) -> bool:
    parsed = urlparse(url)
    host = parsed.netloc.lower()
    if len(parsed.path.strip("/")) < 3:  # a site's front page isn't an announcement post
        return False
    return any(host == h or host.endswith("." + h) for h in BLOG_HOSTS)


def _valid(d: date | None) -> date | None:
    if d and MIN_DATE <= d <= date.today() + timedelta(days=2):
        return d
    return None


def _from_iso(text: str) -> date | None:
    m = ISO_RE.search(text or "")
    if not m:
        return None
    try:
        return _valid(date(int(m.group(1)), int(m.group(2)), int(m.group(3))))
    except ValueError:
        return None


def _jsonld_dates(blob: str):
    try:
        data = json.loads(blob.strip())
    except (json.JSONDecodeError, ValueError):
        return
    stack = [data]
    while stack:
        cur = stack.pop()
        if isinstance(cur, dict):
            for k in ("datePublished", "dateCreated", "uploadDate"):
                if isinstance(cur.get(k), str):
                    yield cur[k]
            stack.extend(v for v in cur.values() if isinstance(v, (dict, list)))
        elif isinstance(cur, list):
            stack.extend(cur)


def extract_post_date(page: str) -> date | None:
    """Return the publish date found in an HTML page, or None."""
    # 1. structured data
    for blob in JSONLD_RE.findall(page):
        for raw in _jsonld_dates(htmllib.unescape(blob)):
            d = _from_iso(raw)
            if d:
                return d
    # 2. <meta> tags
    for tag in META_RE.findall(page):
        attrs = {m.group(1).lower(): htmllib.unescape(m.group(3) if m.group(3) is not None else m.group(4) or "")
                 for m in ATTR_RE.finditer(tag)}
        name = (attrs.get("property") or attrs.get("name") or attrs.get("itemprop") or "").lower()
        if name in META_NAMES:
            d = _from_iso(attrs.get("content", ""))
            if d:
                return d
    # 3. <time datetime="...">
    for raw in TIME_RE.findall(page):
        d = _from_iso(raw)
        if d:
            return d
    # 4. community.fabric.microsoft.com (Khoros) prints "MM-DD-YYYY" next to the post header
    head = page[: page.lower().find("lia-message-body") if "lia-message-body" in page.lower() else 60000]
    for m in re.finditer(r"(?:posted-on|post-date|local-date|message-date)[^>]*>(?:\s|<[^>]+>|&[#\w]+;|[‎‏​])*"
                         r"(\d{1,2})-(\d{1,2})-(20\d\d)", head, re.I):
        try:
            d = _valid(date(int(m.group(3)), int(m.group(1)), int(m.group(2))))
        except ValueError:
            d = None
        if d:
            return d
    return None


def debug_hints(page: str, n: int = 4) -> list[str]:
    """Date-looking snippets, printed in the log when extraction fails so the parser can be tuned."""
    out = []
    for rx in (ISO_RE, US_RE):
        for m in rx.finditer(page):
            s = page[max(0, m.start() - 70): m.end() + 20].replace("\n", " ")
            out.append(re.sub(r"\s+", " ", s))
            if len(out) >= n:
                return out
    return out


def _fetch(url: str) -> str | None:
    fixtures = os.environ.get("HQ_POSTS_DIR")
    if fixtures:  # tests: read <dir>/<slug>.html instead of the network
        path = os.path.join(fixtures, slugify(url)[:120] + ".html")
        return open(path, encoding="utf-8").read() if os.path.exists(path) else None
    return http_get(url, timeout=20).decode("utf-8", "replace")


def enrich(rows: list[dict], state: dict, key_for, lookup=None) -> dict:
    """Fill state[key]['post_date'] (earliest valid publish date among the row's blog links)."""
    stats = {"candidates": 0, "fetched": 0, "dated": 0, "failed": 0, "cached": 0, "skipped_budget": 0, "from_feeds": 0, "blocked_hosts": []}
    budget = MAX_FETCHES_PER_RUN
    blocked: set[str] = set()  # hosts that refused us this run (403/429): stop asking them
    hinted = 0
    for r in rows:
        urls = [l["url"] for l in r["links"] if is_blog_url(l["url"])]
        if not urls:
            continue
        stats["candidates"] += 1
        st = state[key_for(r["title"])]
        cache = st.setdefault("posts", {})
        found: list[str] = []
        for url in urls:
            via_feed = lookup(url) if lookup else None  # RSS feeds first: cheap, and not blocked like page fetches
            if via_feed:
                found.append(via_feed); stats["from_feeds"] += 1
                cache[url] = {"date": via_feed, "checked": today(), "via": "feed"}
                continue
            hit = cache.get(url)
            if hit is not None:
                if hit.get("date"):
                    found.append(hit["date"]); stats["cached"] += 1; continue
                age = (date.fromisoformat(today()) - date.fromisoformat(hit.get("checked", "2000-01-01"))).days
                if age < (RETRY_ERROR_AFTER_DAYS if hit.get("error") else RETRY_AFTER_DAYS):
                    continue
            host = urlparse(url).netloc.lower()
            if host in blocked:
                continue
            if budget <= 0:
                stats["skipped_budget"] += 1
                continue
            budget -= 1
            stats["fetched"] += 1
            try:
                page = _fetch(url)
                d = extract_post_date(page) if page else None
                if page and d is None and hinted < 3:
                    hinted += 1
                    print(f"post_dates: no date parsed from {url} ({len(page)} bytes); hints: {debug_hints(page)}")
                cache[url] = {"date": d.isoformat() if d else None, "checked": today()}
                if d:
                    found.append(d.isoformat()); stats["dated"] += 1
                else:
                    stats["failed"] += 1
            except Exception as e:  # network, 403, timeout...: remember so we don't retry every run
                cache[url] = {"date": None, "checked": today(), "error": str(e)[:80]}
                stats["failed"] += 1
                if any(code in str(e) for code in ("403", "429")):
                    # The site is refusing automated requests. Respect that: no more requests to it this run.
                    blocked.add(host)
                    if host not in stats["blocked_hosts"]:
                        stats["blocked_hosts"].append(host)
            if not os.environ.get("HQ_POSTS_DIR"):
                time.sleep(0.3)
        if found:
            st["post_date"] = min(found)
    return stats
