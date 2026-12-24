import asyncio
import logging
import re

from mcp.server import MCPServer

from .analysis import count_skills
from .clean import clean_text
from .hn import Post, Thread, fetch_posts, list_threads
from .skills import SKILLS

logger = logging.getLogger(__name__)
mcp = MCPServer("hiring-radar")

MAX_MONTHS = 12
SKILL_LOOKUP = {name.lower(): name for name in SKILLS}
_slots = asyncio.Semaphore(4)  # at most 4 downloads at once, to be polite to the free API
NO_HN = "Could not reach Hacker News right now. Try again in a minute."


def _url(post_id: int) -> str:
    return f"https://news.ycombinator.com/item?id={post_id}"


async def _posts_for(thread: Thread) -> list[Post]:
    async with _slots:
        return await fetch_posts(thread)


@mcp.tool()
async def list_hiring_threads(limit: int = 6) -> str:
    """List the newest monthly 'Ask HN: Who is hiring?' threads, newest first.

    Use this to see which months are available before calling search_posts
    or skill_trend. Month labels use the form 'YYYY-MM', e.g. '2026-12'.

    Args:
        limit: How many threads to list, from 1 to 12. Defaults to 6.
    """
    limit = max(1, min(limit, MAX_MONTHS))
    try:
        threads = await list_threads(limit=limit)
    except Exception as exc:
        logger.error("list_hiring_threads failed: %s", exc)
        return NO_HN
    if not threads:
        return "No hiring threads found."
    return "\n".join(f"{t.label}  {_url(t.id)}" for t in threads)


@mcp.tool()
async def search_posts(query: str, month: str | None = None, limit: int = 5) -> str:
    """Find job posts that mention a word or phrase in one monthly thread.

    Returns each post's header line, a snippet around the match, and a link.
    Use it to read real examples, e.g. query 'visa sponsorship' or 'Rust'.
    For counts over time, use skill_trend instead.

    Args:
        query: Word or phrase to look for, case-insensitive, e.g. 'Rust'
        month: Thread month as 'YYYY-MM', e.g. '2026-12'. Defaults to the newest thread.
        limit: How many posts to return, from 1 to 10. Defaults to 5.
    """
    query = query.strip()
    if not query:
        return "Query is required, e.g. 'Rust'."
    if month is not None and not re.fullmatch(r"\d{4}-\d{2}", month):
        return "Invalid month. Use the form 'YYYY-MM', e.g. '2026-12'."
    limit = max(1, min(limit, 10))

    try:
        threads = await list_threads(limit=36)
        if month is None:
            thread = threads[0]
        else:
            thread = next((t for t in threads if t.label == month), None)
        if thread is None:
            available = ", ".join(t.label for t in threads[:12])
            return f"No thread found for {month}. Available months include: {available}."
        posts = await _posts_for(thread)
    except Exception as exc:
        logger.error("search_posts failed: %s", exc)
        return NO_HN

    pattern = re.compile(
        rf"(?<![A-Za-z0-9_+#]){re.escape(query)}(?![A-Za-z0-9_+#])", re.IGNORECASE
    )
    matches = []
    for post in posts:
        text = clean_text(post.html)
        found = pattern.search(text)
        if found:
            matches.append((post, text, found))

    if not matches:
        return f"0 of {len(posts)} posts in {thread.label} mention '{query}'."

    shown = matches[:limit]
    lines = [
        f"{len(matches)} of {len(posts)} posts in {thread.label} mention "
        f"'{query}'. Showing {len(shown)}:"
    ]
    for post, text, found in shown:
        header = text.split("\n", 1)[0][:140]
        start = max(0, found.start() - 60)
        snippet = text[start : found.end() + 60].replace("\n", " ")
        lines.append(f"\n{_url(post.id)}\n  {header}\n  ...{snippet}...")
    return "\n".join(lines)


@mcp.tool()
async def skill_trend(skills: list[str], months: int = 6) -> str:
    """Count how many job posts mention each skill, month by month.

    Every number comes with example post links so it can be verified. A post
    counts once per skill however often it repeats the word. Percentages are
    the share of that month's posts. The skill list is fixed (for example
    Python, Rust, Go, React, AWS, LLM); an unknown name returns the full list.

    Args:
        skills: One to 5 skill names, e.g. ['Rust', 'Go']
        months: How many recent months to cover, from 1 to 12. Defaults to 6.
    """
    if not skills or len(skills) > 5:
        return "Give between 1 and 5 skills, e.g. ['Rust', 'Go']."

    resolved, unknown = [], []
    for raw in skills:
        name = SKILL_LOOKUP.get(raw.strip().lower())
        if name:
            resolved.append(name)
        else:
            unknown.append(raw)
    if unknown:
        return f"Unknown skill(s): {', '.join(unknown)}. Supported skills: {', '.join(SKILLS)}."
    resolved = list(dict.fromkeys(resolved))  # drop duplicates, keep order
    months = max(1, min(months, MAX_MONTHS))

    try:
        threads = await list_threads(limit=months)
        if not threads:
            return "No hiring threads found."
        post_lists = await asyncio.gather(*(_posts_for(t) for t in threads))
    except Exception as exc:
        logger.error("skill_trend failed: %s", exc)
        return NO_HN

    rows = list(zip(threads, post_lists))[::-1]  # oldest first reads as a trend
    hits = {t.label: count_skills(posts) for t, posts in rows}
    totals = {t.label: len(posts) for t, posts in rows}
    first, last = rows[0][0].label, rows[-1][0].label

    lines = [f"Posts mentioning each skill, by month ({first} to {last}):"]
    for skill in resolved:
        lines.append(f"\n{skill}")
        shares = []
        for thread, _ in rows:
            ids = hits[thread.label].get(skill, [])
            total = totals[thread.label]
            share = 100 * len(ids) / (total or 1)
            shares.append(share)
            examples = ", ".join(_url(i) for i in ids[:2]) or "none"
            lines.append(
                f"  {thread.label}: {len(ids)}/{total} posts ({share:.1f}%)  e.g. {examples}"
            )
        if len(shares) > 1:
            lines.append(
                f"  Change {first} to {last}: {shares[-1] - shares[0]:+.1f} percentage points"
            )
    lines.append("\nCounts come from keyword matching on a fixed skill list; small differences are noise.")
    return "\n".join(lines)


if __name__ == "__main__":
    mcp.run(transport="stdio")