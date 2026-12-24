import argparse
import asyncio
import calendar
import json
import os
import re
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from openai import AsyncOpenAI

from hiring_radar.agent import (
    API_KEY, BASE_URL, MODEL, REASONING_EFFORT, _complete, run_agent,
)
from hiring_radar.analysis import count_skills
from hiring_radar.hn import Thread, fetch_posts, list_threads
from hiring_radar.skills import CASE_SENSITIVE, SKILLS

HERE = Path(__file__).parent
DATA = HERE / "data"
RESULTS = HERE / "results"
WEB = HERE / "web_answers"

COUNT_SKILLS = ["Python", "TypeScript", "Terraform", "Docker"]
AGENT = "Agent + MCP tools"
PLAIN = "Plain model, no tools"
WEB_NAME = "Plain model + web search (manual)"

FORMAT_COUNT = (
    "Reply with a short explanation, then end with a final line in exactly this "
    "form: FINAL: <integer>   (or FINAL: UNKNOWN if you cannot determine it)."
)
FORMAT_DIR = (
    "Reply with a short explanation, then end with a final line in exactly this "
    "form: FINAL: UP, FINAL: DOWN or FINAL: FLAT   (or FINAL: UNKNOWN if you "
    "cannot determine it)."
)


@dataclass
class Question:
    id: str
    kind: str  # "count" or "direction"
    text: str
    truth: object  # an int for counts, "UP"/"DOWN"/"FLAT" for directions


def month_label(t: Thread) -> str:
    return f"{calendar.month_name[t.month]} {t.year}"


async def build_questions() -> list[Question]:
    threads = await list_threads(limit=3)
    if len(threads) < 3:
        raise SystemExit("Snapshot needs 3 threads. Run: uv run python -m evals.build_snapshot")
    newer, older = threads[1], threads[2]  # skip the newest month: it is still open
    stats = {}
    for t in (older, newer):
        posts = await fetch_posts(t)
        hits = count_skills(posts)
        stats[t.label] = (len(posts), {s: len(ids) for s, ids in hits.items()})

    def share(t: Thread, skill: str) -> float:
        total, counts = stats[t.label]
        return 100 * counts.get(skill, 0) / total

    questions: list[Question] = []
    n = 0
    for skill in COUNT_SKILLS:
        for t in (older, newer):
            n += 1
            text = (
                f"In the Hacker News thread 'Ask HN: Who is hiring? ({month_label(t)})', "
                f"how many top-level comments (job posts) mention {skill} as a whole "
                f"word, ignoring case? {FORMAT_COUNT}"
            )
            questions.append(Question(f"q{n:02d}", "count", text, stats[t.label][1].get(skill, 0)))

    # Directions: only skills whose matching rule is a single plain word, so the
    # question wording matches exactly what we count.
    clean = [
        s for s, aliases in SKILLS.items()
        if len(aliases) == 1 and s not in CASE_SENSITIVE and aliases[0].lower() == s.lower()
    ]
    busy = [
        s for s in clean
        if max(stats[older.label][1].get(s, 0), stats[newer.label][1].get(s, 0)) >= 8
    ]
    busy.sort(key=lambda s: abs(share(newer, s) - share(older, s)), reverse=True)
    for skill in busy[:4]:
        n += 1
        delta = share(newer, skill) - share(older, skill)
        truth = "UP" if delta >= 1.0 else "DOWN" if delta <= -1.0 else "FLAT"
        text = (
            f"Using the Hacker News threads 'Ask HN: Who is hiring? ({month_label(older)})' "
            f"and 'Ask HN: Who is hiring? ({month_label(newer)})': did the share of "
            f"top-level comments (job posts) that mention {skill} (whole word, ignoring "
            f"case) rise, fall or stay flat? Answer UP if the share rose by 1.0 "
            f"percentage points or more, DOWN if it fell by 1.0 percentage points or "
            f"more, FLAT otherwise. {FORMAT_DIR}"
        )
        questions.append(Question(f"q{n:02d}", "direction", text, truth))
    return questions


def score(kind: str, truth: object, answer: str) -> str:
    found = re.findall(r"FINAL:\s*\**\s*[~≈]?\s*([A-Za-z0-9,]+)", answer or "", re.IGNORECASE)
    if not found:
        return "unparsed"
    raw = found[-1].replace(",", "").upper()
    if raw == "UNKNOWN":
        return "unknown"
    if kind == "count":
        if not raw.isdigit():
            return "unparsed"
        value, true_value = int(raw), int(truth)
        if value == true_value:
            return "correct"
        return "close" if abs(value - true_value) <= 0.1 * true_value else "wrong"
    if raw not in ("UP", "DOWN", "FLAT"):
        return "unparsed"
    return "correct" if raw == truth else "wrong"


def prepare_web(questions: list[Question]) -> None:
    WEB.mkdir(exist_ok=True)
    (WEB / "questions.md").write_text(
        "\n\n".join(f"### {q.id}\n{q.text}" for q in questions), encoding="utf-8"
    )
    answers = WEB / "answers.txt"
    if answers.exists():
        print("answers.txt already exists, so it was left untouched.")
    else:
        answers.write_text("\n\n".join(f"### {q.id}\n" for q in questions) + "\n", encoding="utf-8")
    print(f"Wrote {WEB / 'questions.md'} and {answers}")


def load_web_answers() -> dict[str, str]:
    path = WEB / "answers.txt"
    if not path.exists():
        return {}
    parts = re.split(r"^### (q\d+)[^\n]*\n", path.read_text(encoding="utf-8"), flags=re.MULTILINE)
    return {parts[i]: parts[i + 1].strip() for i in range(1, len(parts) - 1, 2)}


def print_table(title: str, systems: dict, kind: str | None = None) -> None:
    print(f"\n{title}")
    print(f"{'System':<36}{'n':>3} {'exact':>6} {'close':>6} {'wrong':>6} {'unknown':>8} {'unparsed':>9}")
    for name, rows in systems.items():
        rows = [r for r in rows if kind is None or r["kind"] == kind]
        c = Counter(r["outcome"] for r in rows)
        print(
            f"{name:<36}{len(rows):>3} {c['correct']:>6} {c['close']:>6} "
            f"{c['wrong']:>6} {c['unknown']:>8} {c['unparsed']:>9}"
        )


def write_report(systems: dict, questions: list[Question], repeat: int) -> Path:
    n_count = sum(q.kind == "count" for q in questions)
    lines = [
        "# Benchmark: agent with MCP tools vs. baselines",
        "",
        f"- Model: `{MODEL}`",
        f"- Date: {datetime.now():%Y-%m-%d}",
        f"- Questions: {len(questions)} ({n_count} exact-count, {len(questions) - n_count} "
        "trend-direction) computed from frozen Hacker News snapshots",
        f"- Runs per question for the automated systems: {repeat}",
        "",
        "| System | Answers | Exact | Close (within 10%) | Wrong | Unknown | Unparsed |",
        "|---|---|---|---|---|---|---|",
    ]
    for name, rows in systems.items():
        c = Counter(r["outcome"] for r in rows)
        lines.append(
            f"| {name} | {len(rows)} | {c['correct']} | {c['close']} | {c['wrong']} "
            f"| {c['unknown']} | {c['unparsed']} |"
        )
    lines += ["", "## Per question (first run)", "",
              "| Question | Kind | Truth | " + " | ".join(systems) + " |",
              "|---|---|---|" + "---|" * len(systems)]
    for q in questions:
        cells = [next((r["outcome"] for r in rows if r["id"] == q.id), "-") for rows in systems.values()]
        lines.append(f"| {q.id} | {q.kind} | {q.truth} | " + " | ".join(cells) + " |")
    lines += [
        "", "## Method and caveats", "",
        "- Ground truth comes from this project's own keyword matcher on frozen snapshots. "
        "The benchmark measures whether a system reproduces those defined counts; it is "
        "not a measurement of the real job market.",
        "- Every system is asked to end with a `FINAL:` line; answers without one count as unparsed.",
        "- 'Plain model, no tools' answers from training knowledge only.",
        "- 'Plain model + web search' is manual: the same model in Google AI Studio with "
        "the Google Search toggle on, a fresh chat per question, one attempt each.",
        "- Small sample (12 questions): indicative, not statistically conclusive.",
    ]
    path = HERE / f"benchmark_report_{MODEL}.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--prepare-web", action="store_true", help="write the manual-baseline files and exit")
    parser.add_argument("--repeat", type=int, default=1, help="runs per question for automated systems")
    parser.add_argument("--no-web", action="store_true", help="leave the manual web-search column out")
    parser.add_argument("--resume", help="earlier results JSON: keep finished answers, re-run only crashed ones")
    args = parser.parse_args()

    if not (DATA / "threads.json").exists():
        raise SystemExit("No snapshot found. Run: uv run python -m evals.build_snapshot")
    os.environ["HIRING_RADAR_DATA_DIR"] = str(DATA)
    questions = await build_questions()

    if args.prepare_web:
        prepare_web(questions)
        return
    if not API_KEY:
        raise SystemExit("Set GEMINI_API_KEY in your .env file.")

    llm = AsyncOpenAI(api_key=API_KEY, base_url=BASE_URL)
    extra = {"reasoning_effort": REASONING_EFFORT} if REASONING_EFFORT else {}
    previous: dict[tuple[str, str], dict] = {}
    if args.resume:
        if args.repeat != 1:
            raise SystemExit("--resume works with --repeat 1 only.")
        saved = json.loads(Path(args.resume).read_text(encoding="utf-8"))
        if saved.get("model") != MODEL:
            raise SystemExit(
                f"Saved results used {saved.get('model')} but LLM_MODEL is {MODEL}. Use the same model."
            )
        for name in (AGENT, PLAIN):
            for row in saved["systems"].get(name, []):
                crashed = row["outcome"] == "unparsed" and not row["answer"]
                if not crashed:
                    previous[(name, row["id"])] = row

    async def ask_agent(q: Question) -> str:
        return (await run_agent(q.text, data_dir=DATA)).answer

    async def ask_plain(q: Question) -> str:
        reply = await _complete(
            llm, model=MODEL, messages=[{"role": "user", "content": q.text}], **extra
        )
        return reply.choices[0].message.content or ""

    systems: dict[str, list[dict]] = {AGENT: [], PLAIN: []}
    for q in questions:
        line = [f"{q.id} {q.kind:<9} truth={q.truth!s:<5}"]
        for _ in range(args.repeat):
            for name, ask in ((AGENT, ask_agent), (PLAIN, ask_plain)):
                kept = previous.get((name, q.id))
                if kept is not None:
                    systems[name].append(kept)
                    line.append(f"{name.split()[0]}={kept['outcome']}(kept)")
                    continue
                try:
                    answer = await ask(q)
                except Exception as exc:  # a crash counts as a failed answer
                    answer = ""
                    print(f"  error in {name}: {type(exc).__name__}: {exc}")
                outcome = score(q.kind, q.truth, answer)
                systems[name].append(
                    {"id": q.id, "kind": q.kind, "truth": q.truth, "outcome": outcome, "answer": answer}
                )
                line.append(f"{name.split()[0]}={outcome}")
                await asyncio.sleep(8)  # stay under free-tier rate limits
        print("  ".join(line))

    if not args.no_web:
        web = load_web_answers()
        rows = [
            {"id": q.id, "kind": q.kind, "truth": q.truth,
             "outcome": score(q.kind, q.truth, web[q.id]), "answer": web[q.id]}
            for q in questions if web.get(q.id)
        ]
        if rows:
            systems[WEB_NAME] = rows

    print(f"\nModel: {MODEL}")
    print_table("All questions", systems)
    print_table("Exact-count questions", systems, "count")
    print_table("Trend-direction questions", systems, "direction")

    RESULTS.mkdir(exist_ok=True)
    out = RESULTS / f"benchmark-{datetime.now():%Y%m%d-%H%M%S}.json"
    out.write_text(json.dumps({"model": MODEL, "systems": systems}, indent=2), encoding="utf-8")
    print(f"\nSaved {out}\nSaved {write_report(systems, questions, args.repeat)}")


asyncio.run(main())