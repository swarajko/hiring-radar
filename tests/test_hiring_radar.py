import pytest

from hiring_radar.clean import clean_text
from hiring_radar.skills import find_skills


def test_java_is_not_matched_inside_javascript():
    assert "Java" not in find_skills("We use JavaScript and TypeScript")


def test_java_is_matched_when_standalone():
    assert "Java" in find_skills("Stack: Python, Java, .NET")
    assert "Java" in find_skills("Java/Spring Boot services")


def test_go_matches_the_language_not_ordinary_words():
    assert "Go" in find_skills("We mostly use Rust, Go, and TypeScript")
    assert "Go" in find_skills("Backend (Go): the management plane")
    assert "Go" not in find_skills("own go-to-market strategy")
    assert "Go" not in find_skills("small PRs that go to production")


@pytest.mark.xfail(strict=True, reason="Known limit: a capitalized sentence-start 'Go-to-market' looks like the language")
def test_go_to_market_at_sentence_start():
    assert "Go" not in find_skills("Go-to-market lead needed")


def test_cpp_and_csharp_are_matched():
    found = find_skills("Experience with C++ and C#")
    assert {"C++", "C#"} <= found


def test_a_skill_is_counted_once_per_post():
    assert find_skills("Python, Python, and more Python") == {"Python"}


def test_postgres_and_sql_are_separate():
    assert find_skills("We run Postgres") == {"PostgreSQL"}
    assert find_skills("PostgreSQL") == {"PostgreSQL"}


def test_clean_text_turns_paragraph_tags_into_newlines():
    assert clean_text("Acme | Dev<p>Remote") == "Acme | Dev\nRemote"


def test_clean_text_strips_other_tags():
    assert clean_text('<a href="x">link</a>') == "link"


def test_clean_text_unescapes_entities():
    assert clean_text("https:&#x2F;&#x2F;example.com &amp; more") == "https://example.com & more"


def test_escaped_angle_brackets_stay_as_text():
    assert clean_text("use &lt;b&gt; tags") == "use <b> tags"


def test_clean_text_handles_empty_input():
    assert clean_text(None) == ""
    assert clean_text("") == ""