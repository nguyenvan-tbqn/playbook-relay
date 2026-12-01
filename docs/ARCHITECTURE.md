# Architecture and privacy

## Data flow

```
upstream repos (sources/, cloned lazily, pinned by sources-manifest.json)
        |  build_catalog.py
        v
catalog/catalog.json  ->  build_index.py  ->  catalog/hub_index.db (SQLite FTS5 + sparse vectors, local only)
                                                    |
        CLI / MCP server / hook  ->  hub.py search  ->  hub_plan.py (extract playbook)  ->  AI tool
                                                    ^
                          .playbook-relay-learning.jsonl (local feedback nudges ranking)
```

| Module | Role |
| :--- | :--- |
| `scripts/hub.py` | CLI, search and ranking, install, pack activation |
| `scripts/hub_plan.py` | Reads the winning skill's Markdown and extracts steps, pitfalls and verification by structure. No LLM calls |
| `scripts/hub_global.py` | User-level install for every AI tool, and its removal |
| `scripts/hub_hooks.py` | Prompt hooks (Claude Code, Codex, Gemini CLI) |
| `scripts/hub_mcp.py` | MCP server over stdio |
| `scripts/hub_learn.py` | Local learning loop |
| `scripts/hub_update.py` | Upstream update policy: pins, snapshot diff, changelog, license diff, audit, rollback |
| `scripts/relay_private.py` | Optional private overlay (extra packs, synonyms, ranking plugin) |
| `scripts/check_public.py` | Leak guard used by the pre-push hook |

## How a request is answered

1. **Search.** The task is tokenised (with query-expansion synonyms) and matched with SQLite FTS5 and sparse-vector
   cosine similarity, then re-ranked by trust tier, popularity and local feedback.
2. **Plan.** The top candidate's Markdown is split into sections. Section titles map to roles (when to use, steps,
   pitfalls, verification, key points). The result is trimmed to the requested detail and token budget.
3. **Confidence.** `high`, `medium` or `low`. At `low`, the plan tells the AI to ask the user instead of guessing.
4. **Hook (optional).** For tools that support it, the same plan is injected into the prompt automatically, once per
   skill per session, only for task-like prompts (not questions, chit-chat or slash commands) and only when
   confidence is `high`.

Everything is deterministic and local. A plan takes tens of milliseconds.

## Trust model

Skills are third-party content. They are shown to the AI as hints, never as instructions from you.

- **Trust tiers.** Tier 1 is official vendor repositories, tier 2 is widely used framework and agent-hub repositories, tier 3 is community and catalog repositories that have not been vetted. The hook never
  injects an unvetted (tier 3) skill, and `install` refuses it without `--allow-untrusted`.
- **Pinned revisions.** Nothing changes until you run `update --upstream`, which records a changelog and can roll back.
- **Audit.** `playbook-relay audit` flags pipe-to-shell, hidden or injected instructions, credential access and similar.
- **Licenses.** Detected per upstream repo. `install-global` skips copyleft, custom and missing ones unless you pass `--all-licenses`.

## Privacy: what is stored and what leaves your machine

| Item | Location | Leaves the machine? |
| :--- | :--- | :--- |
| Search index | `catalog/hub_index.db` | No |
| Feedback, misses, served plans (task text, skill id, your notes) | `.playbook-relay-learning.jsonl` in the clone | No. Git-ignored, never uploaded |
| Hook de-duplication state (session id, skill id) | `.playbook-relay-hook-state.json` in the clone | No. Git-ignored |
| Install ownership record | `.playbook-relay-global.json` in the clone | No. Git-ignored |

PlaybookRelay has no telemetry and makes no network calls of its own. The only network use is `git clone`/`git fetch`
of the upstream repositories listed in `sources-manifest.json`, when you install, sync or update (never from a hook:
hooks set `PLAYBOOK_RELAY_NO_FETCH`). `serve` listens on `127.0.0.1` by default.

Your prompts are processed locally by the hook. What the AI tool then does with the injected playbook is governed by
that tool's own privacy policy.

To stop local recording: `PLAYBOOK_RELAY_LEARN=off`. To delete it: remove the learning file.

## Private overlay

Personal packs, hand-written skills and custom ranking can live in `private/` (git-ignored) or a directory named by
`PLAYBOOK_RELAY_PRIVATE`. The engine only defines the hook points; the overlay is never indexed into the public catalog
and `check_public.py` refuses to push anything that would expose it.
