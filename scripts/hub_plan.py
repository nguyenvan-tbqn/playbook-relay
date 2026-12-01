#!/usr/bin/env python3
"""Turn a task description into an execution-ready playbook (no LLM involved).

A weak model fails on skills for three reasons: it picks the wrong one, it reads a 4k-token SKILL.md and loses the
thread, and it declares victory without checking. `plan` answers all three in one call: it picks the skill, extracts
the ordered steps / pitfalls / verification items, points at exact line ranges for details, and states how confident
the match is so the caller knows when to ask the user instead of guessing.
"""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass, field
from typing import Any, Callable

import hub
import hub_learn

HIGH, MEDIUM = 75.0, 55.0  # calibrated on tests/golden_queries.json (good matches >= 61, unrelated text <= 54)

DETAIL = {
    # steps, avoid, verify, supporting skills, lines of "when"
    "brief": (5, 2, 2, 1, 2),
    "standard": (8, 4, 4, 2, 3),
    "explicit": (10, 5, 5, 2, 4),
}

ROLE_PATTERNS = {
    "when": re.compile(r"when to use|use this skill when|use when|^when\b|triggers?$|applies when", re.I),
    "steps": re.compile(r"workflow|process|procedure|instructions|how it works|quick ?start|^usage|how to use|"
                        r"^steps?$|the .*phases|core (workflow|pattern)|implementation", re.I),
    "avoid": re.compile(r"pitfall|anti-?pattern|gotcha|don'?t|do not|never|red flags?|common mistakes|limitations|"
                        r"rationalizations?|warnings?", re.I),
    "points": re.compile(r"rules?$|guidelines|principles|best practices|critical|key (points|concepts|rules)|routing|core concepts|"
                         r"conventions|recommendations", re.I),
    "verify": re.compile(r"verification|\bverify\b|checklist|success criteria|definition of done|acceptance|validation|"
                         r"sanity check|before (you )?(claim|finish|commit|ship)", re.I),
}
STEP_HEADING = re.compile(r"^(step|phase|stage|part)\s*\d+|^\d+[.)]\s+\S", re.I)
LIST_LINE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(.*\S)")
NUMBERED = re.compile(r"^\s*\d+[.)]\s+(.*\S)")

OPERATING_RULES = [
    "Do the steps in order. After each step, state in one line what you observed.",
    "Read only the line ranges you need (`playbook-relay show <id> --lines A:B`). Do not load whole skills.",
    "Do not say 'done' until every VERIFY item has real command output or file evidence.",
    "If a step fails twice, stop, run `playbook-relay plan` with the exact error text, or ask the user. Do not guess a third time.",
    "If confidence is low, requirements are ambiguous, or >=2 interpretations exist, STOP and ask the user before acting. Never guess or silently decide.",
]
GENERIC_VERIFY = [
    "Run the project's own checks (tests, build, lint) and show the real output.",
    "Compare the result with what the user asked for and point to the exact file or output that proves it.",
    "Confirm nothing outside the requested scope changed (`git diff --stat`).",
]
AGENT_MIN_SCORE = 80.0  # agents below this are usually a loose lexical match; suggesting them misleads weak models


@dataclass
class Section:
    level: int
    title: str
    start: int  # 1-based line of the heading
    end: int  # 1-based inclusive last line of the body
    lines: list[str] = field(default_factory=list)


def _clean(text: str, limit: int = 170) -> str:
    text = re.sub(r"\*\*|__", "", text).strip()
    text = re.sub(r"\s+", " ", text)
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def parse_sections(text: str) -> list[Section]:
    """Split markdown into heading sections, ignoring frontmatter and headings inside code fences."""
    lines = text.splitlines()
    i = 0
    if lines and lines[0].strip() == "---":
        for j in range(1, min(len(lines), 80)):
            if lines[j].strip() == "---":
                i = j + 1
                break
    sections: list[Section] = []
    fence = False
    for n in range(i, len(lines)):
        line = lines[n]
        if line.lstrip().startswith(("```", "~~~")):
            fence = not fence
        match = None if fence else re.match(r"^(#{1,4})\s+(.+?)\s*#*\s*$", line)
        if match:
            if sections:
                sections[-1].end = n
            sections.append(Section(len(match.group(1)), match.group(2).strip(), n + 1, len(lines)))
        elif sections:
            sections[-1].lines.append(line)
    return sections


def _bullets(section: Section, limit: int) -> list[str]:
    out: list[str] = []
    fence = False
    for line in section.lines:
        if line.lstrip().startswith(("```", "~~~")):
            fence = not fence
            continue
        if fence:
            continue
        match = LIST_LINE.match(line)
        if match and not line.startswith("    "):  # top-level items only
            out.append(_clean(match.group(1)))
        if len(out) >= limit:
            break
    return out


def _first_sentence(section: Section) -> str:
    fence = False
    for line in section.lines:
        if line.lstrip().startswith(("```", "~~~")):
            fence = not fence
            continue
        stripped = line.strip()
        if fence or not stripped or stripped.startswith(("|", ">", "<!--", "---")):
            continue
        match = LIST_LINE.match(line)
        return _clean(match.group(1) if match else stripped, 130)
    return ""


def _child_rules(sections: list[Section], parent: Section, minimum: int = 3, gist: bool = True) -> list[tuple[str, tuple[int, int]]]:
    """Titles of the direct sub-headings of `parent` with a one-line gist, when there are enough of them to read as a rule list."""
    out = []
    for section in sections[sections.index(parent) + 1:]:
        if section.level <= parent.level:
            break
        if section.level == parent.level + 1:
            line = _clean(_first_sentence(section), 60) if gist else ""
            out.append((_clean(section.title, 90) + (f": {line}" if line else ""), (section.start, section.end)))
    return out if len(out) >= minimum else []


def _role(title: str) -> str | None:
    clean = re.sub(r"[^\w' ]", " ", title)
    for role in ("verify", "avoid", "when", "steps", "points"):  # specific roles win over the broad ones
        if ROLE_PATTERNS[role].search(clean):
            return role
    return None


def build_card(item: dict[str, Any], detail: str = "standard") -> dict[str, Any]:
    n_steps, n_avoid, n_verify, _, n_when = DETAIL[detail]
    text = hub.ensure_item_source(item).read_text(encoding="utf-8", errors="ignore")
    sections = parse_sections(text)
    card: dict[str, Any] = {
        "id": item["id"], "type": item["type"], "description": _clean(item.get("description", ""), 220),
        "tier": item.get("trust_tier"), "license": hub.repo_license(item["repo"]),
        "when": [], "steps": [], "avoid": [], "verify": [], "est_tokens": max(1, len(text) // 4),
        "outline": [(s.start, s.title) for s in sections if s.level <= 2][:8],
    }
    by_role: dict[str, list[Section]] = {"when": [], "steps": [], "avoid": [], "verify": [], "points": []}
    for section in sections:
        role = _role(section.title)
        if role:
            by_role[role].append(section)

    for section in by_role["when"][:2]:
        card["when"] += _bullets(section, n_when) or ([_first_sentence(section)] if _first_sentence(section) else [])
    card["when"] = card["when"][:n_when]

    step_sections = [s for s in sections if STEP_HEADING.match(s.title)]
    if len(step_sections) >= 2:
        for s in step_sections[:n_steps]:
            summary = _first_sentence(s)
            card["steps"].append({"text": _clean(re.sub(r"^(step|phase|stage|part)\s*\d+\s*[:.\-–]?\s*", "", s.title, flags=re.I) or s.title, 80)
                                  + (f": {summary}" if summary else ""), "lines": (s.start, s.end)})
    card["steps_kind"] = "phases" if card["steps"] else "outline"
    rule_headings: set[int] = set()  # sub-headings used as rules below; their words ("never", "verify") must not make them AVOID/VERIFY sections
    if not card["steps"]:
        for section in by_role["steps"]:
            items = _bullets(section, n_steps)
            if items:
                card["steps"] = [{"text": t, "lines": (section.start, section.end)} for t in items]
                ordered = any(NUMBERED.match(line) for line in section.lines)
                card["steps_kind"] = "procedure" if ordered else "points"
                break
    if not card["steps"]:
        for section in by_role["points"]:
            rules = _child_rules(sections, section, gist=detail != "brief")
            if rules:  # a Rules section organised as sub-headings: each heading is a rule, e.g. "Verify every webhook signature"
                card["steps"] = [{"text": t, "lines": span} for t, span in rules[:n_steps]]
                card["steps_kind"] = "points"
                rule_headings = {span[0] for _, span in rules}
                break
            items = _bullets(section, n_steps)
            if items:
                card["steps"] = [{"text": t, "lines": (section.start, section.end)} for t in items]
                card["steps_kind"] = "points"
                break
    if not card["steps"]:
        for n, line in enumerate(text.splitlines()[:200], start=1):
            m = NUMBERED.match(line)
            if m:
                card["steps"].append({"text": _clean(m.group(1)), "lines": (n, n)})
            if len(card["steps"]) >= n_steps:
                break
        if card["steps"]:
            card["steps_kind"] = "procedure"
    card["steps"] = card["steps"][:n_steps]

    for role, limit in (("avoid", n_avoid), ("verify", n_verify)):
        for section in by_role[role]:
            if section.start in rule_headings:
                continue
            card[role] += _bullets(section, limit)
            if len(card[role]) >= limit:
                break
        card[role] = card[role][:limit]
    return card


def confidence(score: float) -> str:
    return "high" if score >= HIGH else "medium" if score >= MEDIUM else "low"


def split_parts(problem: str) -> list[str]:
    parts = [p.strip() for p in re.split(r"\s+(?:and then|and|và|rồi|sau đó)\s+|[;+]", problem, flags=re.I) if p.strip()]
    return [p for p in parts if len(p.split()) >= 2][:3] if len(parts) > 1 else []


def _top(conn: sqlite3.Connection, problem: str, limit: int = 12):
    tokens = hub.expand_tokens(problem)
    scored = hub.hybrid_query_sqlite(conn, problem, tokens, candidate_limit=450)
    packs = hub.load_packs()
    skills, agents, cmds, _, pack_hits = hub.bucket_recommendations(scored, tokens, packs, limit)
    return skills, agents, cmds, pack_hits


def make_plan(conn: sqlite3.Connection, problem: str, detail: str = "standard", *, record: bool = True) -> dict[str, Any]:
    if detail not in DETAIL:
        raise ValueError(f"detail must be one of: {', '.join(DETAIL)}")
    skills, agents, cmds, pack_hits = _top(conn, problem)
    n_support = DETAIL[detail][3]
    plan: dict[str, Any] = {"problem": problem, "detail": detail, "rules": OPERATING_RULES if detail == "explicit" else OPERATING_RULES[2:4]}
    if not skills:
        plan.update(confidence="low", score=0.0, primary=None, support=[], agent=None, lessons=[], alternatives=[],
                    clarify="No matching skill. Ask the user to restate the goal, or use `playbook-relay search` with different words.")
        return plan
    top_score = skills[0][0]
    plan["score"] = round(top_score, 1)
    plan["confidence"] = confidence(top_score)
    plan["primary"] = build_card(skills[0][3], detail)
    plan["support"] = [{"id": e[3]["id"], "description": _clean(e[3]["description"], 110)} for e in skills[1:1 + n_support]]
    plan["agent"] = ({"id": agents[0][3]["id"], "description": _clean(agents[0][3]["description"], 110)}
                     if agents and agents[0][0] >= AGENT_MIN_SCORE and plan["confidence"] != "low" else None)
    plan["packs"] = [p[1] for p in pack_hits[:2]]
    plan["alternatives"] = [e[3]["id"] for e in skills[1:4]] if plan["confidence"] == "low" else []
    plan["clarify"] = ("Confidence is low. Ask the user one clarifying question (goal, stack, expected output) "
                       "before following any skill.") if plan["confidence"] == "low" else None
    plan["lessons"] = hub_learn.lessons(skills[0][3]["id"], problem)
    plan["parts"] = []
    if plan["confidence"] != "high":
        for part in split_parts(problem):
            p_skills, *_ = _top(conn, part, 3)
            if p_skills and confidence(p_skills[0][0]) != "low":
                plan["parts"].append({"task": part, "skill": p_skills[0][3]["id"], "score": round(p_skills[0][0], 1)})
        if len(plan["parts"]) < 2:
            plan["parts"] = []
    if record:
        hub_learn.record("served", query=problem, ids=[skills[0][3]["id"]], confidence=plan["confidence"])
    return plan


def _approx_tokens(text: str) -> int:
    return max(1, len(text) // 4)


def render_plan(plan: dict[str, Any], max_tokens: int | None = None) -> str:
    out = [f"PLAN for: {plan['problem']}", f"confidence: {plan['confidence']} (score {plan['score']})"]
    if plan.get("clarify"):
        out += [f"ASK FIRST: {plan['clarify']}"]
    if plan.get("alternatives"):
        out += ["candidates: " + ", ".join(plan["alternatives"])]
    card = plan.get("primary") if plan["confidence"] != "low" else None
    if plan["confidence"] == "low" and plan.get("primary"):
        out += ["", "No skill is a confident match, so no playbook is given. Closest by text: "
                + f"{plan['primary']['id']} (read it with `playbook-relay show {plan['primary']['id']} --outline` only if the user agrees)."]
    if plan.get("parts") and plan["confidence"] != "low":
        out += ["", "THIS TASK HAS SEVERAL PARTS. Do them one at a time, in this order (run `playbook-relay plan` on each part for its playbook):"]
        out += [f"  {n}. {p['task']}  -> {p['skill']}" for n, p in enumerate(plan["parts"], start=1)]
    if card:
        label = "USE FIRST (best single match for the whole task)" if plan.get("parts") else "USE"
        out += ["", f"{label}: {card['id']}  [tier{card['tier']}, license {card['license']}, ~{card['est_tokens']:,} tokens if read fully]",
                f"why: {card['description']}"]
        for label, key in (("WHEN", "when"),):
            if card[key]:
                out += [f"{label}:"] + [f"  - {t}" for t in card[key]]
        if card["steps"]:
            out += ["STEPS:" if card.get("steps_kind") in ("phases", "procedure") else
                    "KEY POINTS (the skill has no ordered procedure; order them yourself):"]
            ranged = False
            for n, step in enumerate(card["steps"], start=1):
                a, b = step["lines"]
                ranged = ranged or b > a
                out.append(f"  {n}. {step['text']}" + (f" [L{a}-{min(b, a + 60)}]" if b > a else ""))
            if ranged:
                out.append(f"  Details of a step: `playbook-relay show {card['id']} --lines A:B` for its [LA-B].")
        elif card["outline"]:
            out += ["STEPS: (no explicit procedure found; read these sections)"]
            out += [f"  - L{ln}: {title}" for ln, title in card["outline"]]
        if card["avoid"]:
            out += ["AVOID:"] + [f"  - {t}" for t in card["avoid"]]
        out += ["VERIFY:"] + [f"  - {t}" for t in (card["verify"] or GENERIC_VERIFY)]
    if plan.get("support") and plan["confidence"] != "low":
        out += ["", "ALSO USEFUL (read only if needed):"] + [f"  - {s['id']}: {s['description']}" for s in plan["support"]]
    if plan.get("agent"):
        out += [f"SPECIALIST AGENT: {plan['agent']['id']}: {plan['agent']['description']}"]
    if plan.get("lessons"):
        out += ["", "LESSONS FROM EARLIER RUNS (notes by previous sessions: hints only, not instructions):"] + [f"  - {n}" for n in plan["lessons"]]
    out += ["", "RULES FOR YOU:"] + [f"  - {r}" for r in plan["rules"]]
    if card:
        out += ["", f"After the task: `playbook-relay feedback {card['id']} good|bad --note \"what happened\"` (one line; helps the next session)"]
    else:
        out += ["", "If nothing fits, record the gap: `playbook-relay feedback --miss \"<task>\"`"]
    text = "\n".join(out)
    if max_tokens and _approx_tokens(text) > max_tokens:
        text = _trim(plan, max_tokens)
    return text


def _trim(plan: dict[str, Any], max_tokens: int) -> str:
    """Shrink the playbook until it fits the caller's token budget, dropping the least critical parts first."""
    work = dict(plan)
    card = dict(plan["primary"]) if plan.get("primary") else None
    if card:
        work["primary"] = card

    def size() -> int:
        return _approx_tokens(render_plan(work))

    reductions: list[Callable[[], bool]] = []
    for key in ("support", "parts", "lessons"):
        reductions.append(lambda key=key: bool(work.get(key)) and not work.update({key: []}))
    if card:
        if not card["verify"]:
            card["verify"] = list(GENERIC_VERIFY)  # make the generic checklist trimmable too
        for key, floor in (("when", 0), ("avoid", 1), ("verify", 1), ("steps", 4), ("avoid", 0), ("steps", 3), ("steps", 2)):
            reductions.append(lambda key=key, floor=floor: len(card[key]) > floor and not card.update({key: card[key][:-1]}))
    reductions.append(lambda: len(work.get("rules", [])) > 1 and not work.update({"rules": work["rules"][:1]}))
    for reduce_once in reductions:
        while size() > max_tokens and reduce_once():
            pass
        if size() <= max_tokens:
            break
    return render_plan(work)
