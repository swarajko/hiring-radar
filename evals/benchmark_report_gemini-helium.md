# Benchmark: agent with MCP tools vs. baselines

- Model: `gemini-helium`
- Date: 2026-12-25
- Questions: 12 (8 exact-count, 4 trend-direction) computed from frozen Hacker News snapshots
- Runs per question for the automated systems: 1

| System | Answers | Exact | Close (within 10%) | Wrong | Unknown | Unparsed |
|---|---|---|---|---|---|---|
| Agent + MCP tools | 12 | 6 | 0 | 0 | 0 | 6 |
| Plain model, no tools | 12 | 0 | 0 | 0 | 6 | 6 |
| Plain model + web search (manual) | 12 | 1 | 1 | 0 | 10 | 0 |

## Per question (first run)

| Question | Kind | Truth | Agent + MCP tools | Plain model, no tools | Plain model + web search (manual) |
|---|---|---|---|---|---|
| q01 | count | 57 | correct | unknown | unknown |
| q02 | count | 56 | correct | unknown | close |
| q03 | count | 55 | correct | unknown | unknown |
| q04 | count | 46 | correct | unknown | unknown |
| q05 | count | 15 | correct | unknown | unknown |
| q06 | count | 12 | correct | unknown | unknown |
| q07 | count | 8 | unparsed | unparsed | unknown |
| q08 | count | 12 | unparsed | unparsed | unknown |
| q09 | direction | DOWN | unparsed | unparsed | unknown |
| q10 | direction | DOWN | unparsed | unparsed | correct |
| q11 | direction | UP | unparsed | unparsed | unknown |
| q12 | direction | UP | unparsed | unparsed | unknown |

## Method and caveats

- Ground truth comes from this project's own keyword matcher on frozen snapshots. The benchmark measures whether a system reproduces those defined counts; it is not a measurement of the real job market.
- Every system is asked to end with a `FINAL:` line; answers without one count as unparsed.
- 'Plain model, no tools' answers from training knowledge only.
- 'Plain model + web search' is manual: the same model in Google AI Studio with the Google Search toggle on, a fresh chat per question, one attempt each.
- Small sample (12 questions): indicative, not statistically conclusive.
