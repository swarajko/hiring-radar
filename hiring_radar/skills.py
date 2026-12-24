import re

# Skills we look for. Each skill has one or more spellings (aliases).
SKILLS: dict[str, list[str]] = {
    # Languages
    "Python": ["Python"],
    "JavaScript": ["JavaScript"],
    "TypeScript": ["TypeScript"],
    "Java": ["Java"],
    "Kotlin": ["Kotlin"],
    "Go": ["Golang", "Go"],
    "Rust": ["Rust"],
    "C++": ["C++"],
    "C#": ["C#"],
    "Ruby": ["Ruby"],
    "Elixir": ["Elixir"],
    "Swift": ["Swift"],
    "PHP": ["PHP"],
    "Scala": ["Scala"],
    # Frameworks
    "React": ["React", "ReactJS", "React.js"],
    "Vue": ["Vue", "Vue.js"],
    "Node.js": ["Node.js", "NodeJS"],
    "Next.js": ["Next.js", "NextJS"],
    "Django": ["Django"],
    "Rails": ["Rails", "Ruby on Rails"],
    # Cloud and infrastructure
    "AWS": ["AWS"],
    "GCP": ["GCP", "Google Cloud"],
    "Azure": ["Azure"],
    "Kubernetes": ["Kubernetes", "K8s"],
    "Docker": ["Docker"],
    "Terraform": ["Terraform"],
    # Data
    "SQL": ["SQL"],
    "PostgreSQL": ["PostgreSQL", "Postgres"],
    "Redis": ["Redis"],
    "Kafka": ["Kafka"],
    # AI
    "LLM": ["LLM", "LLMs", "large language model", "large language models"],
    "Machine Learning": ["Machine Learning", "ML"],
    "PyTorch": ["PyTorch"],
    "RAG": ["RAG"],
    "MCP": ["MCP", "Model Context Protocol"],
    "AI agents": ["AI agent", "AI agents", "agentic"],
}

# Spellings that are also ordinary English words are matched case-sensitively,
# so "Go" counts but "go ahead" does not.
CASE_SENSITIVE = {"Go", "Rust", "Swift", "RAG", "MCP"}


def _compile(aliases: list[str], case_sensitive: bool) -> re.Pattern[str]:
    body = "|".join(re.escape(alias) for alias in aliases)
    # The spelling must not be part of a longer word: no letter, digit, _, +
    # or # directly before or after it.
    pattern = rf"(?<![A-Za-z0-9_+#])(?:{body})(?![A-Za-z0-9_+#])"
    return re.compile(pattern, 0 if case_sensitive else re.IGNORECASE)


PATTERNS: dict[str, re.Pattern[str]] = {
    name: _compile(aliases, name in CASE_SENSITIVE)
    for name, aliases in SKILLS.items()
}


def find_skills(text: str) -> set[str]:
    """Return the skills mentioned in text. Each skill appears at most once."""
    return {name for name, pattern in PATTERNS.items() if pattern.search(text)}

def term_pattern(term: str) -> re.Pattern[str]:
    """Whole-word, case-insensitive pattern for a keyword outside the curated list."""
    return _compile([term.strip()], case_sensitive=False)