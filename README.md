# Hiring Radar
![tests](https://github.com/swarajko/hiring-radar/actions/workflows/tests.yml/badge.svg)

An evidence-first MCP server and agent for Hacker News "Who is hiring?" threads.
Every number comes from computed counts and links to the posts behind it.

## What's in here
- **MCP server** (`hiring_radar/server.py`): `list_hiring_threads`, `search_posts`, `skill_trend`.
- **Agent** (`hiring_radar/agent.py`): a tool-calling loop over any OpenAI-compatible API
  (tested with Gemini's free tier). It records which post links the tools returned and
  flags any cited link that was not.
- **Evals** (`evals/`): 9 cases on a frozen snapshot, including a prompt-injection test
  with a planted post.

## Setup
    uv sync
    copy .env.example .env      # then add your Gemini key
    uv run python ask.py "Is Rust rising or falling in HN hiring posts?"
    uv run pytest
    uv run python -m evals.build_snapshot
    uv run python -m evals.run_evals

## Results

**Agent vs. baselines** (`gemini-3.5-flash-lite`, 12 verifiable questions: 8 exact counts, 4 trend directions, answers computed from frozen snapshots)

| System | Exact | Wrong | Abstained ("unknown") |
|---|---|---|---|
| Agent + MCP tools | 12/12 | 0 | 0 |
| Same model, no tools | 0/12 | 0 | 12 |
| Same model + web search (manual, AI Studio) | 1/12 (+1 within 10%) | 3 | 7 |

Full per-question table: `evals/benchmark_report_gemini-3.5-flash-lite.md`.
Reproduce the first two rows: `uv run python -m evals.benchmark --no-web`.

**Caveats:** ground truth comes from this project's own matcher, so this measures faithful
use of tools, not matcher correctness (see the matcher validation below). The web-search
column was run by hand with one attempt per question. Twelve questions is a small sample.

**Eval suite** (9 cases incl. a prompt-injection test, `gemini-3.8-flash`, one run): 9/9 passed.

## Limitations
- Matching is keyword-based on a fixed skill list. Curated skills were hand-checked on small
  samples; custom keywords are not checked.
- Honesty checks are phrase-matching heuristics. 9 cases with one run each is a smoke test,
  not statistical evidence.
- Known miss: a capitalized "Go-to-market" at a sentence start can match the Go language
  (tracked by an xfail test).
- Hacker News only, so the sample skews toward startups.

## Prior art
Similar tools exist (for example hn-hiring-trends-mcp and Skills Radar). This project was
built to learn MCP and agent design; its focus is verifiable citations and measured behavior.

## Origin
Started as a GitHub-issues server (kept in `archive/`), then pivoted.
