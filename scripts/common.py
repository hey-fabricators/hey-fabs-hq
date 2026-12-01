"""Shared helpers for the Hey Fabs HQ data pipeline (standard library only)."""
from __future__ import annotations

import json
import os
import re
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# Where generated JSON lives. In CI this points at the checked-out `data` branch.
DATA_DIR = Path(os.environ.get("HQ_DATA_DIR", ROOT / "site" / "data"))
CHANGES_DIR = DATA_DIR / "changes"

USER_AGENT = "hey-fabs-hq/1.0 (+https://github.com/hey-fabricators)"


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def today() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def http_get(url: str, token: str | None = None, accept: str | None = None, timeout: int = 30) -> bytes:
    headers = {"User-Agent": USER_AGENT}
    if accept:
        headers["Accept"] = accept
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def read_json(path: Path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def write_json(path: Path, payload) -> bool:
    """Write JSON only if the content changed. Returns True when the file changed."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=False) + "\n"
    if path.exists() and path.read_text(encoding="utf-8") == text:
        return False
    path.write_text(text, encoding="utf-8")
    return True


def record_changes(name: str, items: list[dict]) -> None:
    """Remember which items are new this run so notify.py can announce them."""
    write_json(CHANGES_DIR / f"{name}.json", {"generated_at": now_iso(), "items": items})


def slugify(text: str) -> str:
    text = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return text or "item"
