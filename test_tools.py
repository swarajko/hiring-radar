import asyncio
import sys
from pathlib import Path

from mcp import Client, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp_types import TextContent

SERVER = str(Path(__file__).parent / "server.py")
params = StdioServerParameters(command=sys.executable, args=[SERVER])


def text_of(result) -> str:
    """Join all text blocks from a tool result into one string."""
    return "\n".join(c.text for c in result.content if isinstance(c, TextContent))


async def main() -> None:
    async with Client(stdio_client(params)) as client:
        tools = await client.list_tools()
        print("Tools:", [t.name for t in tools.tools])

        # Test 1: asking for 5 issues should return exactly 5
        result = await client.call_tool("list_issues", {"repo": "psf/requests", "limit": 5})
        lines = text_of(result).splitlines()
        print(f"list_issues returned {len(lines)} lines")
        assert len(lines) == 5, f"expected 5 issues, got {len(lines)}"

        # Test 2: a badly formatted repo should give a helpful message
        result = await client.call_tool("list_issues", {"repo": "requests"})
        print(text_of(result))
        assert "owner/name" in text_of(result)

        # Test 3: comments on a known issue
        result = await client.call_tool(
            "get_issue_comments", {"repo": "psf/requests", "number": 7661}
        )
        out = text_of(result)
        print(out[:300])
        assert "---" in out or "no comments" in out

        # Test 4: read a slice of a known file
        result = await client.call_tool(
            "read_file",
            {"repo": "psf/requests", "path": "src/requests/auth.py",
             "start_line": 285, "end_line": 300},
        )
        out = text_of(result)
        print(out)
        assert "lines 285-300" in out

        # Test 5: a missing file gives a helpful message, not a crash
        result = await client.call_tool(
            "read_file", {"repo": "psf/requests", "path": "nope/missing.py"}
        )
        print(text_of(result))
        assert "Not found" in text_of(result)

        # Test 6: code search finds where HTTPDigestAuth lives
        result = await client.call_tool(
            "search_code", {"repo": "psf/requests", "query": "HTTPDigestAuth"}
        )
        out = text_of(result)
        print(out)
        assert "auth.py" in out

        print("All tests passed")


if __name__ == "__main__":
    asyncio.run(main())