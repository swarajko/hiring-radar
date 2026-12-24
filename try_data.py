import asyncio

from hiring_radar.clean import clean_text
from hiring_radar.hn import fetch_posts, list_threads


async def main() -> None:
    threads = await list_threads(limit=3)
    for t in threads:
        print(t.label, t.id, t.title)

    posts = await fetch_posts(threads[0])
    print(f"\n{len(posts)} posts in {threads[0].label}")
    for p in posts[:3]:
        print("-", p.url)
        print("  ", clean_text(p.html).split("\n", 1)[0][:120])


asyncio.run(main())