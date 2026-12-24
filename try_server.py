import asyncio
import sys

from mcp import Client, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp_types import TextContent

params = StdioServerParameters(command=sys.executable, args=["-m", "hiring_radar.server"])


def text_of(result) -> str:
    return "\n".join(c.text for c in result.content if isinstance(c, TextContent))


async def main() -> None:
    async with Client(stdio_client(params)) as client:
        tools = await client.list_tools()
        print("Tools:", [t.name for t in tools.tools], "\n")

        calls = [
            ("list_hiring_threads", {"limit": 3}),
            ("search_posts", {"query": "Rust", "limit": 2}),
            ("skill_trend", {"skills": ["Rust", "Go"], "months": 3}),
            ("skill_trend", {"skills": ["Cobol"]}),
            ("search_posts", {"query": "Rust", "month": "1999-01"}),
        ]
        for name, args in calls:
            print(f"=== {name} {args}")
            print(text_of(await client.call_tool(name, args)), "\n")


asyncio.run(main())