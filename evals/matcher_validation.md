# Skill matcher validation

Hand-labeled random samples from the frozen Hacker News snapshots (sampling is seeded; labeled post IDs are in `matcher_labels_public.json`).

| Skill | Matches in data | Sampled matches correct | Precision | Sampled near-misses that were real | Est. recall |
|---|---|---|---|---|---|
| Go | 50 | 6/6 | 100% | 0/4 of 250 | 100% |
| Rust | 52 | 6/6 | 100% | 1/4 of 52 | 80% |
| Swift | 14 | 6/6 | 100% | 0/0 of 0 | 100% |
| Ruby | 15 | 6/6 | 100% | 0/0 of 0 | 100% |
| Java | 27 | 6/6 | 100% | 0/4 of 20 | 100% |
| RAG | 18 | 6/6 | 100% | 0/4 of 67 | 100% |
| MCP | 33 | 6/6 | 100% | 1/1 of 1 | 97% |
| Rails | 16 | 6/6 | 100% | 0/4 of 6 | 100% |

**Pooled precision:** 48/48 = 100% (95% Wilson interval 93% to 100%; equal weight per skill)
**Estimated recall:** 94% (scaled up from the sampled near-misses)

## Caveats

- These are the 8 skills where a keyword matcher is most likely to fail: a stress test, not a measurement over the full skill list.
- One labeler, no second annotator.
- Samples are small, so per-skill figures are rough.
- Recall is estimated only against near-misses, meaning posts where a skill's spelling appears but our rules rejected it. Mentions in entirely different words are invisible to this check.
