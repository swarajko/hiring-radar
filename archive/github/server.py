import logging
import os
from typing import Any
import base64
from urllib.parse import quote

from pathlib import Path

from dotenv import load_dotenv
import httpx2
from mcp.server import MCPServer

load_dotenv(Path(__file__).parent / ".env")
logger = logging.getLogger(__name__)

mcp = MCPServer("repo-intel")

GITHUB_API = "https://api.github.com"


def _headers(accept: str = "application/vnd.github+json") -> dict[str, str]:
    headers = {
        "Accept": accept,
        "User-Agent": "repo-intel-mcp/0.1",
    }
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


async def github_get(path: str, accept: str = "application/vnd.github+json") -> Any:
    """Call the GitHub API and return the parsed JSON."""
    async with httpx2.AsyncClient() as client:
        response = await client.get(
            f"{GITHUB_API}{path}", headers=_headers(accept), timeout=30.0
        )
        response.raise_for_status()
        return response.json()

def _check_repo(repo: str) -> str | None:
    """Return an error message if repo isn't 'owner/name', else None."""
    parts = repo.strip().split("/")
    if len(parts) != 2 or not all(parts):
        return "Invalid repo. Use the form 'owner/name', e.g. 'psf/requests'."
    return None


def _explain_error(exc: Exception, repo: str) -> str:
    """Turn an HTTP failure into a message the model can act on."""
    response = getattr(exc, "response", None)
    status = getattr(response, "status_code", None)
    if status == 404:
        return f"Not found: '{repo}'. Check the repo name, issue number, or file path."
    if status == 401:
        return "GitHub rejected the token. It may be invalid or expired."
    if status == 422:
        return "GitHub rejected the request (invalid search query?)."
    if status in (403, 429):
        return "GitHub rate limit reached. Try again later or set GITHUB_TOKEN."
    logger.error("GitHub request failed: %s", exc)
    return f"GitHub request failed (status {status})."


@mcp.tool()
async def list_issues(repo: str, state: str = "open", limit: int = 10) -> str:
    """List issues in a GitHub repository, newest first.

    Use this to see which issues exist before reading one in detail with
    get_issue. Pull requests are excluded.

    Args:
        repo: Repository in 'owner/name' form, e.g. 'psf/requests'
        state: 'open', 'closed', or 'all'. Defaults to 'open'.
        limit: How many issues to fetch, from 1 to 30. Defaults to 10.
    """
    if (error := _check_repo(repo)) is not None:
        return error
    if state not in ("open", "closed", "all"):
        return "Invalid state. Use 'open', 'closed', or 'all'."
    limit = max(1, min(limit, 30))

    try:
        data = await github_get(f"/repos/{repo}/issues?state={state}&per_page=100")
    except Exception as exc:
        return _explain_error(exc, repo)

    issues = [item for item in data if "pull_request" not in item][:limit]
    if not issues:
        return f"No {state} issues found in {repo}."

    lines = []
    for item in issues:
        labels = ", ".join(label["name"] for label in item["labels"]) or "none"
        lines.append(f"#{item['number']} [{item['state']}] {item['title']} (labels: {labels})")
    return "\n".join(lines)


@mcp.tool()
async def get_issue(repo: str, number: int) -> str:
    """Get the full details of one GitHub issue: title, author, labels, body.

    Use list_issues first to find the issue number. Long bodies are shortened.

    Args:
        repo: Repository in 'owner/name' form, e.g. 'psf/requests'
        number: The issue number, e.g. 6789 (without the '#')
    """
    if (error := _check_repo(repo)) is not None:
        return error
    if number < 1:
        return "Issue number must be a positive integer."

    try:
        item = await github_get(f"/repos/{repo}/issues/{number}")
    except Exception as exc:
        return _explain_error(exc, repo)

    labels = ", ".join(label["name"] for label in item["labels"]) or "none"
    body = item.get("body") or "(no description)"
    if len(body) > 2000:
        body = body[:2000] + "\n...[truncated]"

    return (
        f"#{item['number']} {item['title']}\n"
        f"State: {item['state']}\n"
        f"Author: {item['user']['login']}\n"
        f"Labels: {labels}\n"
        f"Created: {item['created_at']}\n"
        f"Comments: {item['comments']}\n\n"
        f"{body}"
    )

@mcp.tool()
async def get_issue_comments(repo: str, number: int, limit: int = 10) -> str:
    """Get the discussion comments on a GitHub issue, oldest first.

    Use this after get_issue when the discussion may contain reproduction
    steps, maintainer replies, or a proposed fix. Long comments are shortened.

    Args:
        repo: Repository in 'owner/name' form, e.g. 'psf/requests'
        number: The issue number, e.g. 6789 (without the '#')
        limit: How many comments to return, from 1 to 30. Defaults to 10.
    """
    if (error := _check_repo(repo)) is not None:
        return error
    if number < 1:
        return "Issue number must be a positive integer."
    limit = max(1, min(limit, 30))

    try:
        data = await github_get(
            f"/repos/{repo}/issues/{number}/comments?per_page={limit}"
        )
    except Exception as exc:
        return _explain_error(exc, repo)

    if not data:
        return f"Issue #{number} has no comments."

    blocks = []
    for comment in data:
        body = (comment.get("body") or "").strip()
        if len(body) > 800:
            body = body[:800] + " ...[truncated]"
        blocks.append(f"--- {comment['user']['login']} ({comment['created_at']}) ---\n{body}")
    return "\n\n".join(blocks)

@mcp.tool()
async def read_file(
    repo: str, path: str, start_line: int = 1, end_line: int = 150
) -> str:
    """Read a file, or list a directory, from a GitHub repo's default branch.

    Use this to inspect source code mentioned in an issue. Returns numbered
    lines, at most 200 per call; call again with a later range to read more.
    Pass a directory path such as 'src/requests' to list its contents.

    Args:
        repo: Repository in 'owner/name' form, e.g. 'psf/requests'
        path: Path inside the repo, e.g. 'src/requests/auth.py'
        start_line: First line to return, counting from 1. Defaults to 1.
        end_line: Last line to return. Max 200 lines per call. Defaults to 150.
    """
    if (error := _check_repo(repo)) is not None:
        return error
    path = path.strip().strip("/")
    if not path:
        return "Path is required, e.g. 'src/requests/auth.py'."
    if start_line < 1 or end_line < start_line:
        return "Invalid line range. Use start_line >= 1 and end_line >= start_line."
    end_line = min(end_line, start_line + 199)

    try:
        item = await github_get(f"/repos/{repo}/contents/{quote(path)}")
    except Exception as exc:
        return _explain_error(exc, f"{repo}:{path}")

    if isinstance(item, list):  # GitHub returns a list for directories
        names = [f"{e['name']}/" if e["type"] == "dir" else e["name"] for e in item]
        return f"Contents of {path}:\n" + "\n".join(names)

    if item.get("type") != "file" or item.get("encoding") != "base64":
        return f"'{path}' is not a readable text file (it may be too large)."

    text = base64.b64decode(item["content"]).decode("utf-8", errors="replace")
    lines = text.splitlines()
    total = len(lines)
    if start_line > total:
        return f"{path} has only {total} lines."

    chunk = lines[start_line - 1 : end_line]
    last = start_line + len(chunk) - 1
    numbered = "\n".join(f"{n}: {line}" for n, line in enumerate(chunk, start=start_line))
    return f"{path} (lines {start_line}-{last} of {total})\n{numbered}"

@mcp.tool()
async def search_code(repo: str, query: str, limit: int = 5) -> str:
    """Search for code inside one GitHub repository.

    Use this to find where a function, class, or error message is defined or
    used, then open the file with read_file. Returns file paths with a short
    matching snippet. Searches the default branch only.

    Args:
        repo: Repository in 'owner/name' form, e.g. 'psf/requests'
        query: A word or identifier to find, e.g. 'HTTPDigestAuth' or 'handle_401'
        limit: How many results to return, from 1 to 10. Defaults to 5.
    """
    if (error := _check_repo(repo)) is not None:
        return error
    query = query.strip()
    if not query:
        return "Query is required, e.g. 'HTTPDigestAuth'."
    if not os.environ.get("GITHUB_TOKEN"):
        return "Code search needs a GitHub token. Set GITHUB_TOKEN in the server's .env file."
    limit = max(1, min(limit, 10))

    try:
        data = await github_get(
            f"/search/code?q={quote(query)}+repo:{repo}&per_page={limit}",
            accept="application/vnd.github.text-match+json",
        )
    except Exception as exc:
        return _explain_error(exc, repo)

    items = data.get("items", [])
    if not items:
        return f"No code matches for '{query}' in {repo}."

    blocks = []
    for item in items:
        matches = item.get("text_matches") or []
        snippet = ""
        if matches:
            snippet = matches[0]["fragment"].strip().replace("\n", " ")[:200]
        blocks.append(f"{item['path']}\n    ...{snippet}...")
    return "\n".join(blocks)

if __name__ == "__main__":
    mcp.run(transport="stdio")