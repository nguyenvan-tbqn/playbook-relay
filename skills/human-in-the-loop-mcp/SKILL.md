---
name: human-in-the-loop-mcp
description: >-
  Use interactive Human-in-the-Loop (HITL) MCP servers (mcp-feedback-enhanced, interactive-feedback-mcp, hitl-mcp-server, ask-user-questions-mcp, feedback-loop-mcp, ask-human-mcp, user-feedback-mcp) to pause execution, collect user confirmation via Web UI / Desktop popup / TUI, and prevent silent assumptions.
---

# Human-in-the-Loop MCP Workflow

When connected to a Human-in-the-Loop MCP server (such as `mcp-feedback-enhanced` exposing `interactive_feedback`), use it to pause and get real user confirmation rather than guessing or closing a task unverified.

## Available Upstream HITL Implementations in PlaybookRelay

- **Primary Cross-Platform Web UI + Desktop Popup (`Minidoracat/mcp-feedback-enhanced`, >= v2.9.0)**
  - Run via `uvx mcp-feedback-enhanced` (Web UI bound to `127.0.0.1` with session token; set `MCP_WEB_PORT=0` or `8766` so it never collides with `playbook-relay serve` on `8765`, and `MCP_LANGUAGE=en`).
  - MCP tool: `interactive_feedback(project_directory="<abs_path>", summary="<concise summary + clear question/options>", timeout=600)`
- **Desktop GUI & Rule (`tuandinh-org/feedback-loop-mcp`)**: includes `rule:tuandinh-org/feedback-loop-mcp/rule`.
- **Interactive TUI + Skill (`paulp-o/ask-user-questions-mcp`)**: includes `skill:paulp-o/ask-user-questions-mcp/ask-user-questions`.
- **Other Local Reference Servers (`sources/human-in-the-loop/`)**: `noopstudios/interactive-feedback-mcp`, `GongRzhe/Human-In-the-Loop-MCP-Server`, `Masony817/ask-human-mcp`, `mrexodia/user-feedback-mcp`, `KOBA789/human-in-the-loop` (Discord).

## When to Trigger `interactive_feedback`

1. **Before Acting on Ambiguity**: Multiple valid interpretations exist, constraints/scope are missing, or destructive/irreversible actions are needed. Pass `project_directory` and concrete numbered options in `summary`.
2. **Mid-Task Verification Gate**: Unexpected errors appear after 1–2 debugging attempts, or scope needs expansion beyond what the user originally approved.
3. **Pre-Completion Confirmation (When User Requests Strict Sign-Off)**: Summarize exact changed files and verification results, and ask for sign-off; if feedback returns changes requested, execute them before finishing; if empty approval is returned, complete immediately without looping again.

## Guardrails

- Keep `MCP_WEB_HOST=127.0.0.1` (never bind `0.0.0.0` on shared networks) and use `mcp-feedback-enhanced >= v2.9.0` (fixes DNS rebinding & removes raw command execution).
- Never pass sensitive secrets in `summary` prompts.
- If the MCP server is unavailable in a given environment, fall back to the host's native `ask_question` tool or stop and ask directly in chat — **never silently guess**.
