---
name: ask-first-never-assume
description: >-
  Enforce strict ask-before-acting discipline: whenever requirements are missing, ambiguous, have >=2 valid interpretations, or carry destructive/irreversible side effects, STOP and ask the user concise targeted questions instead of silently deciding.
---

# Ask First, Never Silently Assume

Bias toward **asking one clear question before acting** rather than guessing and building the wrong thing or changing files unasked.

## Core Rules

1. **Read-Only Grounding First (Never Ask What Disk Already Shows)**
   - Inspect workspace configs (`AGENTS.md`, `CLAUDE.md`, `package.json`, `pyproject.toml`, `git status`), relevant files, and error logs read-only first.
   - Do not ask the user questions whose answers are already explicitly written in the repo.

2. **Mandatory Stop Conditions (STOP & ASK Before Editing or Mutating)**
   Pause and ask the user **before** modifying files, running mutating commands, installing packages, or committing to an architecture whenever **any** of these is true:
   - **Ambiguity / Fork**: The request can reasonably be interpreted in `>=2` ways (behavior, UI vs API, scope, format, naming, library choice).
   - **Missing Constraints**: Target files, environment, edge-case behavior, or acceptance criteria are unspecified and cannot be inferred safely from local code.
   - **Uncertain Diagnosis or Low Confidence**: `playbook-relay plan` reports `confidence: low`, or a fix/root cause is speculative rather than verified.
   - **High Stakes / Irreversible Side Effects**: Deleting or overwriting existing data, database/schema migrations, billing/auth/security changes, deployments, force-pushes, or modifying user-wide configs.

3. **How to Ask Efficiently**
   - State briefly what you already checked on disk so the user doesn't repeat themselves.
   - Ask `1–5` sharp, numbered or multiple-choice questions naming the exact decision fork, concrete tradeoffs, and a clear `(Recommended)` default.
   - Use native/interactive question tools when available: host `ask_question`, or HITL MCP (`interactive_feedback` / `ask-user-questions`) — then **wait for the user's reply** instead of guessing and running ahead.

4. **Low-Stakes Clarifications Only**
   - Only proceed on an assumption when stakes are trivial, reversible in seconds, and one obvious repo convention dominates — and **explicitly state the assumption upfront** so it is trivial to correct.

5. **Evidence-Only Reporting**
   - Before saying "done", run real verification commands and report only file paths, symbols, counts, and outputs directly observed. Never claim unverified checks or invent missing details.
