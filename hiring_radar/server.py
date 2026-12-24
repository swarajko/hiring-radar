import asyncio
import logging
import re

from mcp.server import MCPServer

from .analysis import count_skills, count_term
from .clean import clean_text
from .hn import Post, Thread, fetch_posts, list_threads
from .skills import SKILLS, term_pattern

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
    """Count how many job posts mention each skill or keyword, month by month.

    Every number comes with example post links so it can be verified. A post
    counts once per skill however often it repeats the word. Percentages are
    the share of that month's posts. Skills from the curated list (for example
    Python, Rust, Go, React, AWS, LLM) use hand-checked matching rules. Any
    other word (for example 'COBOL') is counted as a plain whole-word,
    case-insensitive keyword and labeled as such; very short or ambiguous
    words may over-count.

    Args:
        skills: One to 5 skill names or keywords, e.g. ['Rust', 'COBOL']
        months: How many recent months to cover, from 1 to 12. Defaults to 6.
    """
    if not skills or len(skills) > 5:
        return "Give between 1 and 5 skills, e.g. ['Rust', 'Go']."

    items: list[tuple[str, bool]] = []  # (name, is_curated)
    for raw in skills:
        term = raw.strip()
        if not 2 <= len(term) <= 40:
            return f"Invalid keyword '{raw}'. Use 2 to 40 characters."
        curated = SKILL_LOOKUP.get(term.lower())
        item = (curated, True) if curated else (term, False)
        if item not in items:
            items.append(item)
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
    patterns = {name: term_pattern(name) for name, curated in items if not curated}
    ids_by_month: dict[str, dict[str, list[int]]] = {}
    for thread, posts in rows:
        curated_hits = count_skills(posts)
        ids_by_month[thread.label] = {
            name: curated_hits.get(name, []) if curated else count_term(posts, patterns[name])
            for name, curated in items
        }
    totals = {t.label: len(posts) for t, posts in rows}
    first, last = rows[0][0].label, rows[-1][0].label

    lines = [f"Posts mentioning each skill, by month ({first} to {last}):"]
    for name, curated in items:
        kind = "" if curated else " (custom keyword: plain whole-word match, not hand-checked)"
        lines.append(f"\n{name}{kind}")
        shares = []
        for thread, _ in rows:
            ids = ids_by_month[thread.label][name]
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
    lines.append("\nCounts come from keyword matching; small differences are noise.")
    return "\n".join(lines)


if __name__ == "__main__":
    mcp.run(transport="stdio")