import asyncio
import sys

from hiring_radar.agent import run_agent


async def main() -> None:
    if len(sys.argv) < 2:
        print('Usage: uv run python ask.py "your question"')
        sys.exit(1)

    result = await run_agent(" ".join(sys.argv[1:]))
    print("\n" + result.answer)

    bad = sorted(result.unverified_ids)
    verified = len(result.cited_ids) - len(bad)
    print(
        f"\n--- Citation check: {len(result.cited_ids)} cited, "
        f"{verified} found in tool results, {len(bad)} unverified"
    )
    if bad:
        print("UNVERIFIED IDs:", bad)
    if result.hit_limit:
        print("NOTE: the turn budget ran out, so this answer was forced from partial evidence.")
    print(f"--- {result.turns} turns, {len(result.tool_calls)} tool calls")


asyncio.run(main())