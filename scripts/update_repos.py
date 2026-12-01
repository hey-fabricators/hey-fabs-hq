"""Build data/repos.json from the public repos of the Hey Fabricators GitHub org.

Which repos are featured (and how they are described) is controlled by config/repos.json,
so adding a repo to the site is a one-line change. Everything else (stars, last update,
language, topics) is read live from the GitHub API.

Env: HQ_ORG overrides the org; HQ_REPOS_FILE reads a saved API response (used for tests). GITHUB_TOKEN is optional but avoids rate limits.
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from common import DATA_DIR, ROOT, http_get, now_iso, read_json, record_changes, write_json  # noqa: E402

ORG = os.environ.get("HQ_ORG", "hey-fabricators")


def main() -> int:
    config = read_json(ROOT / "config" / "repos.json", {}) or {}
    featured = {f["name"].lower(): f for f in config.get("featured", [])}
    hidden = {n.lower() for n in config.get("hidden", [])}
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")

    local = os.environ.get("HQ_REPOS_FILE")  # tests: a saved API response
    raw = json.loads(open(local, encoding="utf-8").read()) if local else json.loads(
        http_get(f"https://api.github.com/orgs/{ORG}/repos?type=public&per_page=100&sort=pushed",
                 token=token, accept="application/vnd.github+json"))
    repos = []
    for r in raw:
        name = r["name"]
        if name.lower() in hidden or r.get("archived") or r.get("fork") and name.lower() not in featured:
            continue
        cfg = featured.get(name.lower(), {})
        repos.append({
            "name": name, "url": r["html_url"], "description": cfg.get("blurb") or r.get("description") or "",
            "title": cfg.get("title") or name.replace("-", " ").replace("_", " ").title(),
            "stars": r["stargazers_count"], "forks": r["forks_count"], "language": r.get("language"),
            "topics": r.get("topics", []), "homepage": r.get("homepage") or None,
            "pushed_at": r["pushed_at"], "featured": name.lower() in featured,
            "order": list(featured).index(name.lower()) if name.lower() in featured else 999,
        })
    repos.sort(key=lambda x: (x["order"], -(x["stars"]), x["pushed_at"]), reverse=False)

    old = read_json(DATA_DIR / "repos.json", {}) or {}
    old_names = {r["name"] for r in old.get("repos", [])}
    new = [r for r in repos if r["name"] not in old_names] if old else []
    write_json(DATA_DIR / "repos.json", {"generated_at": now_iso(), "org": ORG,
                                         "org_url": f"https://github.com/{ORG}", "repos": repos})
    record_changes("repos", [{"id": r["name"], "title": r["title"], "url": r["url"], "event": "new"} for r in new])
    print(json.dumps({"org": ORG, "repos": len(repos), "new": len(new)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
