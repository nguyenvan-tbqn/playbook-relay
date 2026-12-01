#!/usr/bin/env python3
"""Retrieval and confidence check (no model calls): does `plan` pick a fitting skill, and does its confidence say so?

For every task in tasks.json and every case in retrieval_cases.json it runs the planner and compares the chosen skill
with a human-written 'acceptable' pattern. The number that matters for the prompt hook is injection precision: of the
prompts where confidence is medium or high (the hook injects), how many got a fitting skill. Cases with
acceptable '^$' are off-topic; the right behaviour there is low confidence.

Usage: python3 bench/retrieval.py [--with-private] [--verbose] [--keywords]

--keywords sends each case's hand-written keyword query instead of the full sentence, to show how much better
retrieval is when the AI distils the request before calling `plan`.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--with-private", action="store_true")
    parser.add_argument("--verbose", action="store_true")
    parser.add_argument("--keywords", action="store_true", help="Query with the keyword form instead of the full sentence")
    args = parser.parse_args()
    os.environ.update({"PLAYBOOK_RELAY_NO_FETCH": "1", "PLAYBOOK_RELAY_LEARN": "off"})
    if not args.with_private:
        os.environ["PLAYBOOK_RELAY_PRIVATE"] = "off"
    sys.path.insert(0, str(ROOT / "scripts"))
    import hub
    import hub_plan

    cases = [{"id": t["id"], "prompt": t["prompt"], "acceptable": t["acceptable"], "keywords": t["keywords"]}
             for t in json.loads((HERE / "tasks.json").read_text(encoding="utf-8"))["tasks"]]
    cases += json.loads((HERE / "retrieval_cases.json").read_text(encoding="utf-8"))["cases"]
    if args.keywords:
        for case in cases:
            case["prompt"] = case["keywords"]

    rows = []
    with contextlib.closing(hub.open_index_db(allow_rebuild=False)) as conn:
        for case in cases:
            plan = hub_plan.make_plan(conn, case["prompt"], "brief", record=False)
            primary = (plan.get("primary") or {}).get("id", "")
            off_topic = case["acceptable"] == "^$"
            fits = False if off_topic else bool(primary and re.search(case["acceptable"], primary, re.I))
            rows.append({**case, "primary": primary, "confidence": plan["confidence"], "score": plan.get("score", 0),
                         "off_topic": off_topic, "fits": fits})
            if args.verbose:
                mark = "ok " if fits else ("-- " if off_topic else "BAD")
                print(f"{mark} {plan['confidence']:6} {plan.get('score', 0):5.1f} {case['id']:24} {primary}")

    on_topic = [r for r in rows if not r["off_topic"]]
    off = [r for r in rows if r["off_topic"]]
    fits_total = [r for r in on_topic if r["fits"]]
    print(f"cases: {len(on_topic)} on-topic, {len(off)} off-topic;  top-1 fits the task: {len(fits_total)}/{len(on_topic)}")
    print(f"{'hook injects at':18}{'injected':>10}{'fit':>6}{'precision':>11}{'fitting skills kept':>21}{'off-topic injected':>20}")
    for label, floor in (("medium or high", 1), ("high only", 2)):
        rank = {"low": 0, "medium": 1, "high": 2}
        injected = [r for r in on_topic if rank[r["confidence"]] >= floor]
        good = [r for r in injected if r["fits"]]
        off_inj = [r for r in off if rank[r["confidence"]] >= floor]
        precision = len(good) / len(injected) if injected else float("nan")
        print(f"{label:18}{len(injected):>10}{len(good):>6}{precision:>11.2f}{f'{len(good)}/{len(fits_total)}':>21}{f'{len(off_inj)}/{len(off)}':>20}")

if __name__ == "__main__":
    main()
