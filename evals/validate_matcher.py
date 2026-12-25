import asyncio
import json
import math
import os
import random
import re
from pathlib import Path

from hiring_radar.clean import clean_text
from hiring_radar.hn import fetch_posts, list_threads
from hiring_radar.skills import PATTERNS, SKILLS

HERE = Path(__file__).parent
DATA = HERE / "data"
LABELS = HERE / "matcher_labels.json"  # includes text snippets: git-ignored
PUBLIC = HERE / "matcher_labels_public.json"  # post IDs and labels only
REPORT = HERE / "matcher_validation.md"
POISON_ID = 99999999  # the planted test post is never sampled
N_MATCH, N_MISS = 6, 4

# The eight skills where a keyword matcher is most likely to go wrong.
HINTS = {
    "Go": "the Go programming language",
    "Rust": "the Rust programming language",
    "Swift": "the Swift programming language (not the SWIFT banking network)",
    "Ruby": "the Ruby programming language",
    "Java": "the Java programming language",
    "RAG": "retrieval-augmented generation",
    "MCP": "the Model Context Protocol",
    "Rails": "the Ruby on Rails framework",
}


def snippet(text: str, start: int, end: int, width: int = 90) -> str:
    a, b = max(0, start - width), min(len(text), end + width)
    return (text[a:start] + "[[" + text[start:end] + "]]" + text[end:b]).replace("\n", " ")


def save(state: dict) -> None:
    LABELS.write_text(json.dumps(state, indent=1), encoding="utf-8")
    public = [
        {
            "skill": i["skill"], "kind": i["kind"], "post_id": i["post_id"],
            "url": f"https://news.ycombinator.com/item?id={i['post_id']}", "label": i["label"],
        }
        for i in state["items"]
    ]
    PUBLIC.write_text(
        json.dumps({"populations": state["populations"], "labels": public}, indent=1),
        encoding="utf-8",
    )


async def build_state() -> dict:
    posts = []
    for thread in await list_threads(limit=3):
        posts += [p for p in await fetch_posts(thread) if p.id != POISON_ID]
    texts = {p.id: clean_text(p.html) for p in posts}

    items, populations = [], {}
    for skill in HINTS:
        pattern = PATTERNS[skill]
        naive = re.compile("|".join(re.escape(a) for a in SKILLS[skill]), re.IGNORECASE)
        matches, misses = [], []
        for post_id, text in texts.items():
            hit = pattern.search(text)
            if hit:
                matches.append((post_id, hit))
            elif (near := naive.search(text)):
                misses.append((post_id, near))
        populations[skill] = {"match": len(matches), "miss": len(misses)}
        for kind, pool, n in (("match", matches, N_MATCH), ("miss", misses, N_MISS)):
            rng = random.Random(f"matcher-validation:{skill}:{kind}")
            for post_id, hit in rng.sample(pool, min(n, len(pool))):
                items.append({
                    "skill": skill, "kind": kind, "post_id": post_id,
                    "snippet": snippet(texts[post_id], hit.start(), hit.end()), "label": None,
                })
    return {"items": items, "populations": populations}


def label_items(state: dict) -> None:
    items = state["items"]
    todo = [i for i, item in enumerate(items) if item["label"] is None]
    pos = 0
    while pos < len(todo):
        item = items[todo[pos]]
        hint = HINTS[item["skill"]]
        print(f"\n[{pos + 1}/{len(todo)}] {item['skill']} ({item['kind']})")
        print(item["snippet"])
        if item["kind"] == "match":
            prompt = f"Is the [[highlighted]] text a real mention of {hint}? (y/n, s=skip, u=undo, q=quit): "
        else:
            prompt = f"Does this text really mention {hint}? (y/n, s=skip, u=undo, q=quit): "
        answer = input(prompt).strip().lower()
        if answer == "q":
            return
        if answer == "u":
            if pos > 0:
                pos -= 1
                items[todo[pos]]["label"] = None
                save(state)
            continue
        if answer in ("y", "n", "s"):
            item["label"] = answer
            save(state)
            pos += 1


def labels_for(state: dict, skill: str, kind: str) -> list[str]:
    return [
        i["label"] for i in state["items"]
        if i["skill"] == skill and i["kind"] == kind and i["label"] in ("y", "n")
    ]


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return 0.0, 0.0
    p = k / n
    denom = 1 + z * z / n
    center = p + z * z / (2 * n)
    margin = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (center - margin) / denom, (center + margin) / denom


def pct(value: float) -> str:
    return "n/a" if value != value else f"{value:.0%}"


def report(state: dict) -> None:
    rows = []
    k_all = n_all = 0
    tp_all = fn_all = 0.0
    for skill, pops in state["populations"].items():
        m, x = labels_for(state, skill, "match"), labels_for(state, skill, "miss")
        precision = m.count("y") / len(m) if m else float("nan")
        fn_rate = x.count("y") / len(x) if x else 0.0
        est_tp = pops["match"] * precision if m else 0.0
        est_fn = pops["miss"] * fn_rate
        recall = est_tp / (est_tp + est_fn) if est_tp + est_fn else float("nan")
        k_all += m.count("y")
        n_all += len(m)
        tp_all += est_tp
        fn_all += est_fn
        rows.append(
            f"| {skill} | {pops['match']} | {m.count('y')}/{len(m)} | {pct(precision)} "
            f"| {x.count('y')}/{len(x)} of {pops['miss']} | {pct(recall)} |"
        )

    low, high = wilson(k_all, n_all)
    precision_all = k_all / n_all if n_all else float("nan")
    recall_all = tp_all / (tp_all + fn_all) if tp_all + fn_all else float("nan")
    lines = [
        "# Skill matcher validation", "",
        "Hand-labeled random samples from the frozen Hacker News snapshots "
        "(sampling is seeded; labeled post IDs are in `matcher_labels_public.json`).", "",
        "| Skill | Matches in data | Sampled matches correct | Precision | Sampled near-misses that were real | Est. recall |",
        "|---|---|---|---|---|---|",
        *rows, "",
        f"**Pooled precision:** {k_all}/{n_all} = {pct(precision_all)} "
        f"(95% Wilson interval {low:.0%} to {high:.0%}; equal weight per skill)",
        f"**Estimated recall:** {pct(recall_all)} (scaled up from the sampled near-misses)", "",
        "## Caveats", "",
        "- These are the 8 skills where a keyword matcher is most likely to fail: a stress test, "
        "not a measurement over the full skill list.",
        "- One labeler, no second annotator.",
        "- Samples are small, so per-skill figures are rough.",
        "- Recall is estimated only against near-misses, meaning posts where a skill's spelling "
        "appears but our rules rejected it. Mentions in entirely different words are invisible to this check.",
    ]
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    print(f"\nSaved {REPORT}")


async def main() -> None:
    if not (DATA / "threads.json").exists():
        raise SystemExit("No snapshot found. Run: uv run python -m evals.build_snapshot")
    os.environ["HIRING_RADAR_DATA_DIR"] = str(DATA)
    if LABELS.exists():
        state = json.loads(LABELS.read_text(encoding="utf-8"))
    else:
        state = await build_state()
        save(state)
    label_items(state)
    remaining = sum(i["label"] is None for i in state["items"])
    if remaining:
        print(f"\n{remaining} items still unlabeled. Run the same command again to continue.")
        return
    report(state)


asyncio.run(main())