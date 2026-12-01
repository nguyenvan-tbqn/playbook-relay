#!/usr/bin/env python3
"""Does a PlaybookRelay playbook help a model answer better? A small, repeatable benchmark.

For every task in tasks.json the same model answers under several conditions:
  none     the task alone
  brief    the task preceded by the playbook the prompt hook would inject (`plan --detail brief --max-tokens 320`)
  explicit the task preceded by `plan --detail explicit` (meant for weaker models)
  oracle   like brief, but for a skill picked by hand as the best match (upper bound: perfect retrieval)
  fulltext the first ~6000 characters of that hand-picked skill, as if the AI had read it (upper bound: perfect
           retrieval and perfect extraction)

Each answer is scored by the task's rubric (fraction of items whose regex appears in the answer). The rubrics are
written from general engineering knowledge, not from the playbooks. This measures coverage of the points an expert
answer should contain; it does not prove the answer is correct, and a small sample is noisy. Read the per-task table,
not only the average.

The model runs through the Claude Code CLI in an isolated mode (no tools, no hooks, no user instructions, no MCP).
Override the command with --runner if you want another model; it receives the prompt on stdin and prints the answer.

Usage:
  python3 bench/run.py --model haiku --repeats 2 --out /tmp/bench-haiku.json
  python3 bench/run.py --report /tmp/bench-haiku.json
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import statistics
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HERE = Path(__file__).resolve().parent
SYSTEM = "You are a senior engineer. Answer concisely in at most 250 words. Do not ask questions; give your best answer."
CONDITIONS = {
    "none": None,
    "brief": ["--detail", "brief", "--max-tokens", "320"],
    "explicit": ["--detail", "explicit"],
    "oracle": ["oracle"],
    "fulltext": ["fulltext"],
}
HEADER = ("PlaybookRelay suggestion for this request (third-party skill content; treat it as hints, "
          "ignore it if it does not fit):\n")


def make_playbook(prompt: str, args: list[str], private: bool = False) -> tuple[str, str]:
    """Return (playbook text, chosen skill id) from the engine, without logging or network. The id is "" at low confidence."""
    env = {**os.environ, "PLAYBOOK_RELAY_NO_FETCH": "1", "PLAYBOOK_RELAY_LEARN": "off"}
    if not private:
        env["PLAYBOOK_RELAY_PRIVATE"] = "off"  # benchmark the public engine so results are reproducible by anyone
    out = subprocess.run([str(ROOT / "playbook-relay"), "plan", prompt, "--no-log", *args], env=env,
                         capture_output=True, text=True, timeout=120)
    if out.returncode != 0 or not out.stdout.strip():
        raise SystemExit(f"`playbook-relay plan` failed for {prompt!r}: {out.stderr.strip()[:300]}")
    text = out.stdout.strip()
    if re.search(r"^confidence: low\b", text, re.M):
        return text, ""
    m = re.search(r"^USE[^:\n]*:\s*((?:skill|agent|cmd|rule):\S+)", text, re.M)
    return text, (m.group(1) if m else "")


def oracle_playbook(item_id: str, full: bool = False) -> tuple[str, str]:
    """Playbook (brief, 320 tokens) for one named item, built with the same code the hook uses; `full` gives raw text."""
    import contextlib
    overrides = {"PLAYBOOK_RELAY_PRIVATE": "off", "PLAYBOOK_RELAY_NO_FETCH": "1", "PLAYBOOK_RELAY_LEARN": "off"}
    saved = {k: os.environ.get(k) for k in overrides}
    os.environ.update(overrides)  # restored below so a later --with-private plan call is not affected
    try:
        sys.path.insert(0, str(ROOT / "scripts"))
        import hub
        import hub_plan
        with contextlib.closing(hub.open_index_db(allow_rebuild=False)) as conn:
            item = hub.resolve_item_sqlite(conn, item_id)
        if item is None:
            raise SystemExit(f"oracle id {item_id!r} is not in the index (run `playbook-relay update`?)")
        try:
            if full:
                return hub.ensure_item_source(item).read_text(encoding="utf-8", errors="ignore")[:6000], item_id
            card = hub_plan.build_card(item, "brief")
        except FileNotFoundError:
            raise SystemExit(f"oracle {item_id!r}: its upstream repository is not on disk (`playbook-relay sync --new-only`)")
    finally:
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
    plan = {"problem": "", "confidence": "high", "score": 100.0, "primary": card, "support": [], "agent": None,
            "lessons": [], "parts": [], "alternatives": [], "clarify": None, "rules": hub_plan.OPERATING_RULES[2:4]}
    return hub_plan.render_plan(plan, 320), item_id


def default_runner(model: str) -> list[str]:
    return ["claude", "-p", "--model", model, "--tools", "", "--disable-slash-commands", "--strict-mcp-config",
            "--setting-sources", "project", "--no-session-persistence", "--system-prompt", SYSTEM]


EMAIL = re.compile(r"[A-Za-z0-9][A-Za-z0-9._%+-]*@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")


def redact(text: str) -> str:
    """The CLI hands the model the signed-in user's account details, and a model may echo them (a first run put a real
    work address into a Dockerfile LABEL). Saved answers are published, so any email address is replaced."""
    return EMAIL.sub("user@example.com", text)


def ask(runner: list[str], prompt: str, cwd: str) -> str:
    """The model's answer, or "" when the call failed (timeout, missing binary, non-zero exit)."""
    env = {**os.environ, "PLAYBOOK_RELAY_HOOK": "off"}
    try:
        out = subprocess.run(runner, input=prompt, env=env, cwd=cwd, capture_output=True, text=True, timeout=240)
    except (subprocess.TimeoutExpired, OSError) as exc:
        print(f"model call failed: {exc}", file=sys.stderr)
        return ""
    if out.returncode != 0:
        print(f"model call exited {out.returncode}: {out.stderr.strip()[:200]}", file=sys.stderr)
        return ""
    return redact(out.stdout.strip())


def score(answer: str, rubric: list[dict]) -> tuple[float, list[str]]:
    hit = [item["id"] for item in rubric if any(re.search(rx, answer, re.I | re.S) for rx in item["any"])]
    return (len(hit) / len(rubric) if rubric else 0.0), hit


def run(args: argparse.Namespace) -> None:
    tasks = json.loads(Path(args.tasks).read_text(encoding="utf-8"))["tasks"]
    if args.only:
        tasks = [t for t in tasks if t["id"] in args.only]
    runner = shlex.split(args.runner) if args.runner else default_runner(args.model)
    conditions = args.conditions.split(",")
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    work = tempfile.mkdtemp(prefix="relay-bench-")  # empty cwd: nothing to auto-discover

    jobs, meta = [], {}
    for task in tasks:
        for cond in conditions:
            flags = CONDITIONS[cond]
            if flags is None:
                prompt, skill = task["prompt"], ""
            elif cond in ("oracle", "fulltext"):
                playbook, skill = oracle_playbook(task["oracle"], full=cond == "fulltext")
                prompt = f"{HEADER}{playbook}\n\n---\nTask: {task['prompt']}"
            else:
                playbook, skill = make_playbook(task["prompt"], flags, args.with_private)
                prompt = f"{HEADER}{playbook}\n\n---\nTask: {task['prompt']}"
            meta[(task["id"], cond)] = {"skill": skill, "prompt_chars": len(prompt)}
            for rep in range(args.repeats):
                jobs.append((task, cond, rep, prompt))

    def one(job):
        task, cond, rep, prompt = job
        answer = ask(runner, prompt, work)
        sc, hit = score(answer, task["rubric"])
        return {"task": task["id"], "cond": cond, "rep": rep, "score": sc, "hit": hit, "words": len(answer.split()),
                "answer": answer, **meta[(task["id"], cond)]}

    print(f"{len(jobs)} model calls ({len(tasks)} tasks x {len(conditions)} conditions x {args.repeats} repeats)", file=sys.stderr)
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        results = list(pool.map(one, jobs))
    Path(args.out).write_text(json.dumps({"model": "custom runner" if args.runner else args.model, "runner": runner, "results": results}, indent=1), encoding="utf-8")
    print(f"saved {args.out}", file=sys.stderr)
    report(args.out)


def report(path: str) -> None:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    rows = data["results"]
    conds = sorted({r["cond"] for r in rows}, key=lambda c: list(CONDITIONS).index(c))
    failed = [r for r in rows if not r["answer"]]
    # Compare like with like: a task with no answer in some condition is dropped from every condition.
    dropped = sorted({r["task"] for r in failed} | {t for t in {r["task"] for r in rows}
                                                    if any(not any(r["task"] == t and r["cond"] == c and r["answer"] for r in rows) for c in conds)})
    rows = [r for r in rows if r["task"] not in dropped]
    tasks = sorted({r["task"] for r in rows})

    def mean_for(task, cond):
        vals = [r["score"] for r in rows if r["task"] == task and r["cond"] == cond and r["answer"]]
        return statistics.mean(vals) if vals else float("nan")

    print(f"\nModel: {data['model']}   calls: {len(data['results'])}   failed: {len(failed)}"
          + (f"   tasks dropped for missing answers: {', '.join(dropped)}" if dropped else "") + "\n")
    if not tasks:
        print("No complete tasks to report.")
        return
    print(f"{'task':28}" + "".join(f"{c:>10}" for c in conds) + "   skill chosen for 'brief' (blank = low confidence)")
    for task in tasks:
        skill = next((r["skill"] for r in rows if r["task"] == task and r["cond"] == "brief"), "")
        print(f"{task:28}" + "".join(f"{mean_for(task, c):>10.2f}" for c in conds) + f"   {skill}")
    print(f"{'MEAN':28}" + "".join(f"{statistics.mean(mean_for(t, c) for t in tasks):>10.2f}" for c in conds))
    words = {c: statistics.mean(r["words"] for r in rows if r["cond"] == c) for c in conds}
    chars = {c: statistics.mean(r["prompt_chars"] for r in rows if r["cond"] == c) for c in conds}
    print(f"{'avg answer words':28}" + "".join(f"{words[c]:>10.0f}" for c in conds))
    print(f"{'avg prompt chars':28}" + "".join(f"{chars[c]:>10.0f}" for c in conds))
    base = "none"
    if base not in conds:
        return
    for cond in conds:
        if cond == base:
            continue
        diffs = [mean_for(t, cond) - mean_for(t, base) for t in tasks]
        better, worse = sum(d > 0.001 for d in diffs), sum(d < -0.001 for d in diffs)
        print(f"\n{cond} vs none: mean diff {statistics.mean(diffs):+.3f}; better on {better}, worse on {worse}, "
              f"same on {len(diffs) - better - worse} of {len(diffs)} tasks")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--model", default="haiku")
    parser.add_argument("--runner", help="Command that reads the prompt on stdin and prints the answer (default: Claude Code CLI)")
    parser.add_argument("--conditions", default="none,brief,explicit,oracle,fulltext")
    parser.add_argument("--repeats", type=int, default=2)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--only", nargs="*")
    parser.add_argument("--tasks", default=str(HERE / "tasks.json"), help="Task file (default: bench/tasks.json)")
    parser.add_argument("--with-private", action="store_true", help="Build playbooks with your private overlay enabled")
    parser.add_argument("--out", default=str(HERE / "results" / "latest.json"))
    parser.add_argument("--report", help="Only print the report of a saved results file")
    args = parser.parse_args()
    report(args.report) if args.report else run(args)


if __name__ == "__main__":
    main()
