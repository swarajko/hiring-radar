import html
import re

_BREAK = re.compile(r"<\s*(?:p|br)\s*/?\s*>", re.IGNORECASE)
_TAG = re.compile(r"<[^>]+>")


def clean_text(raw: str | None) -> str:
    """Convert an HN comment's HTML into plain text."""
    if not raw:
        return ""
    text = _BREAK.sub("\n", raw)  # paragraph and line breaks become newlines
    text = _TAG.sub("", text)  # remove all remaining tags
    text = html.unescape(text)  # turn &#x2F; into /, &amp; into &, etc.
    return re.sub(r"\n{3,}", "\n\n", text).strip()