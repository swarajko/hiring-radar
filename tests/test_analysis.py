from hiring_radar.analysis import count_skills
from hiring_radar.hn import Post


def make_post(post_id: int, html: str) -> Post:
    return Post(id=post_id, thread_id=1, author="a", created_at="", html=html)


def test_count_skills_returns_post_ids_as_evidence():
    posts = [
        make_post(1, "Acme | Python, Rust"),
        make_post(2, "Beta | Python"),
        make_post(3, "Gamma | Java"),
    ]
    hits = count_skills(posts)
    assert hits["Python"] == [1, 2]
    assert hits["Rust"] == [1]
    assert hits["Java"] == [3]
    assert "Go" not in hits