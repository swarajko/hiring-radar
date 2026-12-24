import asyncio
import random
import re
import sys

from hiring_radar.analysis import count_skills
from hiring_radar.clean import clean_text
from hiring_radar.hn import fetch_posts, list_threads
from hiring_radar.skills import PATTERNS


def context(text: str, start: int, end: int, width: int = 45) -> str:
    left = max(0, start - width)
    right = min(len(text), end + width)
    return text[left:right].replace("\n", " ")


async def main(skill: str | None) -> None:
    thread = (await list_threads(limit=1))[0]
    posts = await fetch_posts(thread)
    hits = count_skills(posts)

    if skill is None:
        print(f"{thread.label}: {len(posts)} posts\n")
        ranked = sorted(hits.items(), key=lambda kv: len(kv[1]), reverse=True)
        for name, ids in ranked[:15]:
            share = 100 * len(ids) / len(posts)
            print(f"{name:<18}{len(ids):>4} posts {share:5.1f}%  e.g. https://news.ycombinator.com/item?id={ids[0]}")
        return

    random.seed(1)
    pattern = PATTERNS[skill]
    by_id = {p.id: clean_text(p.html) for p in posts}
    matched_ids = hits.get(skill, [])

    print(f"{skill}: {len(matched_ids)} matches. Check each one is really this skill:\n")
    for pid in random.sample(matched_ids, min(8, len(matched_ids))):
        m = pattern.search(by_id[pid])
        print(f"- {pid}: ...{context(by_id[pid], m.start(), m.end())}...")

    naive = re.compile(re.escape(skill), re.IGNORECASE)
    rejected = []
    for pid, text in by_id.items():
        if pid not in matched_ids and (m := naive.search(text)):
            rejected.append((pid, text, m))
    print(f"\nNear misses we rejected: {len(rejected)}. Check each is really NOT this skill:\n")
    for pid, text, m in random.sample(rejected, min(5, len(rejected))):
        print(f"- {pid}: ...{context(text, m.start(), m.end())}...")


asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else None))