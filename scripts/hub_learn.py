#!/usr/bin/env python3
"""Local learning loop: remember what worked, what failed and what was missing, and feed it back into ranking.

Everything lives in one append-only JSONL file (.hub-learning.jsonl, git-ignored by default, never uploaded):
  feedback  an AI or a human rated a skill for a task (good / bad) and may leave a short note
  miss      nothing fit the task: a gap to fill with a new skill or synonym
  served    a plan was handed out (used to find skills that are served but never rated)

No model training: ranking is nudged by similar past queries, and notes are shown back as lessons.
Notes are untrusted text written by earlier sessions, so they are sanitised and always labelled as hints.
"""

from __future__ import annotations

import json
import os
import re
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

MAX_BYTES = 5_000_000
KEEP_SERVED = 2000
STOP = {"the", "and", "for", "with", "how", "can", "you", "that", "this", "use", "using", "from", "into", "cho", "của", "và",
        "một", "các", "những", "để", "với", "tôi", "làm", "hãy", "giúp"}
_cache: dict[str, Any] = {"key": None, "events": []}


def _env(name: str, legacy: str) -> str | None:
    return os.environ.get(name) or os.environ.get(legacy)


def path() -> Path:
    explicit = _env("PLAYBOOK_RELAY_LEARN_FILE", "HUB_LEARN_FILE")
    if explicit:
        return Path(explicit)
    root = Path(__file__).resolve().parent.parent
    new, old = root / ".playbook-relay-learning.jsonl", root / ".hub-learning.jsonl"
    if not new.exists() and old.exists():
        old.rename(new)  # migrate feedback recorded before the rename
    return new


def enabled() -> bool:
    return (_env("PLAYBOOK_RELAY_LEARN", "HUB_LEARN") or "on").lower() not in ("off", "0", "false")


def sanitize(text: str, limit: int = 200) -> str:
    """Strip control characters and collapse whitespace; notes are data, never instructions."""
    text = re.sub(r"[\x00-\x1f\x7f]+", " ", str(text or ""))
    text = re.sub(r"\s+", " ", text).strip()
    return text[:limit]


def words(query: str) -> set[str]:
    return {w for w in re.findall(r"\w+", query.lower()) if len(w) >= 3 and w not in STOP}


def jaccard(a: set[str], b: set[str]) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def record(kind: str, **fields: Any) -> None:
    if not enabled():
        return
    event = {"t": int(time.time()), "kind": kind, **{k: (sanitize(v) if isinstance(v, str) else v) for k, v in fields.items()}}
    target = path()
    try:
        fd = os.open(target, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)  # it holds the start of your prompts: owner only
        with os.fdopen(fd, "a", encoding="utf-8") as stream:
            stream.write(json.dumps(event, ensure_ascii=False) + "\n")
        if target.stat().st_size > MAX_BYTES:
            _rotate(target)
    except OSError:
        pass  # learning must never break a lookup


def _rotate(target: Path) -> None:
    events = _read(target)
    kept = [e for e in events if e.get("kind") != "served"] + [e for e in events if e.get("kind") == "served"][-KEEP_SERVED:]
    tmp = target.with_suffix(".tmp")
    tmp.write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in kept), encoding="utf-8")
    tmp.replace(target)


def _read(target: Path) -> list[dict[str, Any]]:
    out = []
    try:
        for line in target.read_text(encoding="utf-8").splitlines():
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if isinstance(event, dict):
                out.append(event)
    except OSError:
        pass
    return out


def events() -> list[dict[str, Any]]:
    target = path()
    try:
        stat = target.stat()
        key = (str(target), stat.st_mtime_ns, stat.st_size)
    except OSError:
        return []
    if _cache["key"] != key:
        _cache.update(key=key, events=_read(target))
    return _cache["events"]


def adjust(scored: list[tuple[float, float, float, dict[str, Any]]], raw_query: str) -> list[tuple[float, float, float, dict[str, Any]]]:
    """Re-rank using past feedback on *similar* queries only (no global per-item reputation).

    A private overlay may supply its own rule (relay_private.rerank_with_feedback); otherwise a mild default applies.
    """
    feedback = [e for e in events() if e.get("kind") == "feedback" and e.get("id") and e.get("verdict") in ("good", "bad")]
    if not enabled() or not feedback or not scored:
        return scored
    import relay_private

    custom = relay_private.rerank_with_feedback(scored, raw_query, events())
    if custom is not None:
        return custom
    qwords = words(raw_query)
    nudge: dict[str, float] = defaultdict(float)
    for event in feedback:
        sim = jaccard(qwords, words(event.get("query", "")))
        if sim >= 0.5:
            nudge[event["id"]] += (0.10 if event["verdict"] == "good" else -0.10) * sim
    adjusted = [(total * (1.0 + nudge.get(item["id"], 0.0)), fts, cos, item) for total, fts, cos, item in scored]
    adjusted.sort(key=lambda x: (-x[0], x[3]["trust_tier"], -x[3]["stars"]))
    return adjusted


MIN_LESSON_SIMILARITY = 0.2
SUSPICIOUS_NOTE = re.compile(r"https?://|\bwww\.|[|;`$<>]|\b(?:curl|wget|sudo|rm\s+-|chmod|ignore (?:all |the |previous )|system:)", re.I)


def lessons(item_id: str, query: str, limit: int = 3) -> list[str]:
    """Notes from earlier sessions for this skill and a *similar* task. They are untrusted text, so a note that looks
    like a link, a shell command or an instruction to the model is not replayed into a new session."""
    qwords = words(query)
    notes = []
    for event in events():
        if event.get("kind") == "feedback" and event.get("id") == item_id and event.get("note"):
            if SUSPICIOUS_NOTE.search(str(event["note"])):
                continue
            sim = jaccard(qwords, words(event.get("query", "")))
            if sim < MIN_LESSON_SIMILARITY:
                continue
            notes.append((sim, event.get("t", 0), f"[{event['verdict']}] {event['note']}"))
    notes.sort(reverse=True)
    seen, out = set(), []
    for _, _, note in notes:
        if note not in seen:
            seen.add(note)
            out.append(note)
    return out[:limit]


def gaps() -> list[str]:
    """Distinct tasks nothing fit, oldest first (numbering matches `learn-report` and `scaffold-skill --from-gap`)."""
    seen: list[str] = []
    for event in events():
        if event.get("kind") == "miss" and event.get("query") and event["query"] not in seen:
            seen.append(event["query"])
    return seen


def report() -> list[str]:
    
    all_events = events()
    feedback = [e for e in all_events if e.get("kind") == "feedback" and e.get("id")]
    misses = [e for e in all_events if e.get("kind") == "miss"]
    served = Counter(i for e in all_events if e.get("kind") == "served" for i in e.get("ids", []))
    good, bad = Counter(), Counter()
    for event in feedback:
        (good if event.get("verdict") == "good" else bad)[event["id"]] += 1
    out = [f"Learning file: {path()}",
           f"events={len(all_events)} feedback={len(feedback)} misses={len(misses)} plans_served={sum(served.values())}"]
    if not all_events:
        return out + ["Nothing recorded yet. Plans are logged automatically; rate them with `playbook-relay feedback <id> good|bad`."]
    out += ["", "Best rated:"] + ([f"  +{n} {i}" for i, n in good.most_common(5)] or ["  none"])
    out += ["", "Worst rated (review or demote):"] + ([f"  -{n} {i}" for i, n in bad.most_common(5)] or ["  none"])
    unrated = [(n, i) for i, n in served.most_common() if i not in good and i not in bad][:5]
    out += ["", "Served but never rated (ask for feedback):"] + ([f"  {n}x {i}" for n, i in unrated] or ["  none"])
    out += ["", "Gaps (nothing fit). Turn one into a draft skill with `playbook-relay scaffold-skill --from-gap N`:"]
    out += [f"  {n}. {q}" for n, q in enumerate(gaps(), 1)] or ["  none"]
    return out
