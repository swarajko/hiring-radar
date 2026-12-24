import calendar
import json
import re
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import os

import httpx2

API = "https://hn.algolia.com/api/v1"
CACHE_DIR = Path(__file__).parent.parent / ".cache"
SNAPSHOT_ENV = "HIRING_RADAR_DATA_DIR"


def _snapshot_dir() -> Path | None:
    """If set, read frozen data from this folder instead of calling the network."""
    value = os.environ.get(SNAPSHOT_ENV)
    return Path(value) if value else None
TITLE_RE = re.compile(r"Who is hiring\?\s*\((\w+)\s+(\d{4})\)", re.IGNORECASE)
MONTHS = {name: i for i, name in enumerate(calendar.month_name) if name}


@dataclass(frozen=True)
class Thread:
    id: int
    year: int
    month: int
    title: str

    @property
    def label(self) -> str:
        return f"{self.year}-{self.month:02d}"


@dataclass(frozen=True)
class Post:
    id: int
    thread_id: int
    author: str
    created_at: str
    html: str

    @property
    def url(self) -> str:
        return f"https://news.ycombinator.com/item?id={self.id}"


async def _get_json(url: str) -> dict:
    async with httpx2.AsyncClient() as client:
        response = await client.get(
            url, timeout=60.0, headers={"User-Agent": "hiring-radar/0.1"}
        )
        response.raise_for_status()
        return response.json()


async def list_threads(limit: int = 12) -> list[Thread]:
    """Return the newest 'Who is hiring?' threads, newest first."""
    snapshot = _snapshot_dir()
    if snapshot is not None:
        raw = json.loads((snapshot / "threads.json").read_text(encoding="utf-8"))
        frozen = sorted(
            (Thread(**item) for item in raw),
            key=lambda t: (t.year, t.month),
            reverse=True,
        )
        return frozen[:limit]
    data = await _get_json(
        f"{API}/search_by_date?tags=story,author_whoishiring&hitsPerPage=100"
    )
    threads = []
    for hit in data["hits"]:
        match = TITLE_RE.search(hit.get("title") or "")
        if not match:
            continue  # skips 'Who wants to be hired?' and freelancer threads
        month = MONTHS.get(match.group(1).capitalize())
        if month is None:
            continue
        threads.append(
            Thread(
                id=int(hit["objectID"]),
                year=int(match.group(2)),
                month=month,
                title=hit["title"],
            )
        )
    threads.sort(key=lambda t: (t.year, t.month), reverse=True)
    return threads[:limit]


def _cache_is_fresh(path: Path, thread: Thread) -> bool:
    if not path.exists():
        return False
    month_start = datetime(thread.year, thread.month, 1, tzinfo=timezone.utc)
    thread_is_old = (datetime.now(timezone.utc) - month_start).days > 60
    age_hours = (time.time() - path.stat().st_mtime) / 3600
    return thread_is_old or age_hours < 6


def _posts_from_tree(tree: dict, thread: Thread) -> list[Post]:
    posts = []
    for child in tree.get("children", []):
        text = child.get("text")
        if not text:  # deleted or dead comments have no text
            continue
        posts.append(
            Post(
                id=child["id"],
                thread_id=thread.id,
                author=child.get("author") or "",
                created_at=child.get("created_at") or "",
                html=text,
            )
        )
    return posts


async def fetch_posts(thread: Thread) -> list[Post]:
    """Return the top-level comments (the job posts) of one thread."""
    snapshot = _snapshot_dir()
    if snapshot is not None:
        path = snapshot / f"thread_{thread.id}.json"
        return _posts_from_tree(json.loads(path.read_text(encoding="utf-8")), thread)

    CACHE_DIR.mkdir(exist_ok=True)
    path = CACHE_DIR / f"thread_{thread.id}.json"
    if _cache_is_fresh(path, thread):
        tree = json.loads(path.read_text(encoding="utf-8"))
    else:
        tree = await _get_json(f"{API}/items/{thread.id}")
        path.write_text(json.dumps(tree), encoding="utf-8")
    return _posts_from_tree(tree, thread)