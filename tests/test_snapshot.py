import asyncio
import json

from hiring_radar.hn import fetch_posts, list_threads


def test_snapshot_mode_reads_local_files(tmp_path, monkeypatch):
    threads = [
        {"id": 1, "year": 2026, "month": 11, "title": "Ask HN: Who is hiring? (November 2026)"},
        {"id": 2, "year": 2026, "month": 12, "title": "Ask HN: Who is hiring? (December 2026)"},
    ]
    (tmp_path / "threads.json").write_text(json.dumps(threads))
    children = [
        {"id": 10, "author": "a", "created_at": "x", "text": "Acme | Python"},
        {"id": 11, "author": "b", "created_at": "x", "text": None},
    ]
    (tmp_path / "thread_2.json").write_text(json.dumps({"children": children}))
    monkeypatch.setenv("HIRING_RADAR_DATA_DIR", str(tmp_path))

    found = asyncio.run(list_threads(limit=5))
    assert [t.label for t in found] == ["2026-12", "2026-11"]
    posts = asyncio.run(fetch_posts(found[0]))
    assert [p.id for p in posts] == [10]  # the empty comment is skipped