from hiring_radar.analysis import count_term
from hiring_radar.hn import Post
from hiring_radar.skills import term_pattern


def make_post(post_id: int, html: str) -> Post:
    return Post(id=post_id, thread_id=1, author="a", created_at="", html=html)


def test_custom_term_matches_whole_words_only():
    pattern = term_pattern("COBOL")
    assert pattern.search("Legacy COBOL systems")
    assert pattern.search("cobol and fortran")
    assert not pattern.search("COBOLT robotics")


def test_count_term_returns_ids_of_matching_posts():
    posts = [
        make_post(1, "Mainframe | COBOL"),
        make_post(2, "Acme | Python"),
        make_post(3, "Bank | cobol, JCL"),
    ]
    assert count_term(posts, term_pattern("COBOL")) == [1, 3]