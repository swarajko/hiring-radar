import re
from collections import defaultdict

from .clean import clean_text
from .hn import Post
from .skills import find_skills



def count_skills(posts: list[Post]) -> dict[str, list[int]]:
    """Map each skill to the IDs of the posts that mention it.

    A post counts once per skill, however many times it repeats the word.
    """
    hits: dict[str, list[int]] = defaultdict(list)
    for post in posts:
        for skill in find_skills(clean_text(post.html)):
            hits[skill].append(post.id)
    return dict(hits)

def count_term(posts: list[Post], pattern: re.Pattern[str]) -> list[int]:
    """Return the IDs of posts whose cleaned text matches the pattern."""
    return [p.id for p in posts if pattern.search(clean_text(p.html))]