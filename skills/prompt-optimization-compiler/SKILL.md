---
name: prompt-optimization-compiler
description: >-
  Optimize, compile, and rewrite prompts automatically using PlaybookRelay's integrated prompt-enhancement suite: prompt-optimizer (MCP), DSPy (MIPROv2), Meta prompt-ops (PDO), Salesforce promptomatix, Fabric (improve_prompt), LangGPT, stitch-skills (enhance-prompt), Spec-Kit, OpenSpec, and BMAD. Use when tuning prompts, compiling structured specs from short ideas, or improving LLM task accuracy.
---

# Prompt Optimization Compiler Suite

Unified guide to the prompt-rewriting, spec-expansion, and algorithmic prompt optimization repositories integrated under `sources/prompt-enhancement/`.

## Choose the Right Tool by Job

1. **Interactive / Instant Prompt Rewrite (Raw Idea → Polished Prompt)**
   - **General Chat / Multi-Model + MCP**: `sources/prompt-enhancement/prompt-optimizer` (`linshenkx/prompt-optimizer`) — Web/Desktop/Docker & MCP server with side-by-side A/B evaluation.
   - **Modular Rewrite Pattern**: `sources/prompt-enhancement/fabric/data/patterns/improve_prompt/system.md` (`danielmiessler/fabric`).
   - **UI/UX & App Design Prompts**: `enhance-prompt` (`sources/prompt-enhancement/google-stitch-skills/plugins/stitch-utilities/skills/enhance-prompt/SKILL.md`).
   - **Role/System Prompt Template**: `sources/prompt-enhancement/langgpt` (`langgptai/LangGPT`) — Role, Profile, Workflow, Rules, Initialization.

2. **Pre-Execution Hook Interception (Claude Code / Codex / Gemini CLI)**
   - **PlaybookRelay Built-In Hook**: `playbook-relay hooks install` (runs `UserPromptSubmit` / `BeforeAgent` via `scripts/hub_hooks.py`).
   - **Deep Vagueness Detector Hook**: `sources/prompt-enhancement/claude-code-prompt-improver` (`severity1/claude-code-prompt-improver` — `hooks/hooks.json` + `skills/prompt-improver/SKILL.md`).
   - **Tag-Triggered LLM Rewriter Hook**: `sources/prompt-enhancement/claude-code-prompt-optimizer` (`0-to-1-Labs/claude-code-prompt-optimizer`).

3. **Simple Idea → Full Clarified Spec & Tasks Before Coding**
   - **GitHub Spec-Kit**: `cmd:github/spec-kit/specify` → `cmd:github/spec-kit/clarify` → `cmd:github/spec-kit/plan` → `cmd:github/spec-kit/tasks`.
   - **OpenSpec**: `skill:fission-ai/openspec/openspec-propose` & `openspec-explore` (`sources/prompt-enhancement/openspec`).
   - **BMAD Multi-Agent Analysis**: `bmad-agent-analyst` → `bmad-agent-pm` → `bmad-agent-architect` (`sources/prompt-enhancement/bmad-method`).

4. **Algorithmic / Metric-Driven Prompt Optimization (Evals & Pipelines)**
   - **Stanford DSPy** (`sources/prompt-enhancement/dspy`): compile typed signatures with MIPROv2 / BootstrapFewShot against eval metrics.
   - **Meta `prompt-ops`** (`sources/prompt-enhancement/meta-prompt-ops`): automated prompt migration & label-free Prompt Duel Optimizer (PDO).
   - **Salesforce `promptomatix`** (`sources/prompt-enhancement/promptomatix`): automatic prompt generation and refinement from task description + synthetic test cases.
