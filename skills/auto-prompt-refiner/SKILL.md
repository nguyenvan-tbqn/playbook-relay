---
name: auto-prompt-refiner
description: >-
  Automatically analyze, structure, and refine brief, rough, or vague user requests against real codebase context before acting. Works across Antigravity, Claude Code, Gemini CLI, Codex, Cursor, Windsurf, Copilot, OpenCode, and Roo whenever a user gives a short or underspecified prompt.
---

# Auto-Prompt Refiner (Simple Input → Verified Plan → Action)

When the user writes a short, simple, or rough prompt (e.g. `"sửa lỗi đăng nhập"`, `"làm trang checkout"`, `"fix slow api"`, `"check hệ thống"`), transform it internally into an unambiguous execution brief before writing code or asking unnecessary questions.

## Core Pipeline

1. **Silent Context Grounding (Zero Guesswork)**
   - Inspect workspace cues first: `AGENTS.md`, `CLAUDE.md`, `DESIGN.md`, `package.json`, `pyproject.toml`, `go.mod`, `Cargo.toml`, recent errors/logs, and relevant files.
   - Fetch a targeted playbook in one call:
     `playbook-relay plan "<task in English or Vietnamese>" --detail explicit`
   - Need a prompt rewritten for another tool/Web AI? Run:
     `playbook-relay prompt "<rough ask>" --project . --compact`

2. **Internal Intent Expansion**
   Mentally synthesize a concrete specification from the rough input + observed files:
   - **Goal**: Exact deliverable or behavior change expected.
   - **Grounded Context**: Verified framework, entry files, existing conventions, and test commands on disk.
   - **Scope & Guardrails**: Files allowed to change; security/migration/compat constraints.
   - **Verification Gate**: Real command (`pytest`, `npm test`, build, curl, linter) proving completion.

3. **Strict Ask-Before-Acting Decision (Never Silently Auto-Decide)**
   - **Execute directly ONLY when ALL four are unambiguously clear** from the prompt + observed files: Goal, Target Files/Scope, Desired Behavior, and Reversibility/Safety (and nothing relies on guessing).
   - **STOP and ASK FIRST** whenever **anything** is uncertain or consequential: `>=2` interpretations exist, target scope/stack/options are missing, `plan` returns `confidence: low`, or an action installs/deletes/overwrites/migrates/mutates external state (pair with `ask-first-never-assume`, `first-ask`, `clarify`, or `interactive_feedback` MCP if connected).
   - Present `1–4` concise multiple-choice questions naming the exact fork and a `(Recommended)` default, then **wait for the user's answer** before modifying files or running mutating commands.

## Optional Tool-Specific Upgrades

- **Claude Code / Codex / Gemini CLI auto-hooks**: enable `playbook-relay hooks install` (uses `UserPromptSubmit` / `BeforeAgent`) or inspect `sources/prompt-enhancement/claude-code-prompt-improver/hooks/hooks.json` for custom hook interception.
- **UI/Frontend prompts**: pair with `enhance-prompt` (`google-labs-code/stitch-skills`) and `DESIGN.md`.
- **Large greenfield/brownfield specs**: follow `spec-kit` (`specify` → `clarify` → `plan` → `tasks`) or `openspec-propose`.
