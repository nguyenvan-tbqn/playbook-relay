# Changelog

All notable changes to PlaybookRelay itself (not to upstream skills; those are in `catalog/CHANGELOG.md` after
`update --upstream`). Format: [Keep a Changelog](https://keepachangelog.com/).

## Unreleased

### Added sources
- Five community repositories, all tier 3 (unvetted, in no pack, never auto-suggested by the hook): emilkowalski/skills (MIT), coreyhaines31/marketingskills (MIT), OthmanAdi/planning-with-files (MIT), alibaba/open-code-review (Apache-2.0), mukul975/Anthropic-Cybersecurity-Skills (Apache-2.0). Content scan: no hidden instructions; matches were defensive prompt-injection examples and vendor installer commands. Retrieval benchmark unchanged (9/25).

### Fixed
- Linux: `install-global` now creates `~/.local/bin` when it is missing and prints the `export PATH` line when it is not on PATH (it used to link nothing).
- `uninstall-global` removes the `playbook-relay`/`pbr` PATH links it created (only those pointing at this clone) and stops reporting MCP entries it never had.
- `hooks remove` deletes a config file that only held our hook instead of leaving `{}` and a backup behind.
- `schedule install` without `crontab` explains what to install instead of crashing.

### Docs
- Per-operating-system install guide (macOS, Linux, Windows via WSL2).

### Added
- `plan`: one call returns a ready playbook (steps, pitfalls, verification, confidence) for any task; `--detail explicit` for small models.
- User-level install for Claude Code, Codex, Gemini CLI, Cursor, Copilot, Windsurf and OpenCode: shared symlinks, MCP server, instruction block, PATH commands; fully reversible.
- Automatic prompt hooks for Claude Code, Codex and Gemini CLI. They skip questions and discussion, low-confidence matches and unvetted skills.
- Local learning loop: `feedback`, `learn-report`, `scaffold-skill`.
- Update policy: pinned revisions, `update --check`, `update --upstream` with changelog, license diff, content audit and automatic rollback; weekly read-only `schedule`.
- `audit`, `licenses`, `eval`, `doctor`.
- Optional private overlay (extra packs, synonyms, ranking plugin) and a pre-push leak guard.
- Documentation: install, command reference, architecture and privacy, skill authoring, FAQ, contributing, security.

- `bench/`: repeatable benchmark of answers with and without playbooks (first result: no measurable benefit for Haiku on common engineering questions).

- `prompt` and MCP `refine_prompt`: compile a refined execution brief from a rough request and the workspace (stack, guide files). New skills `auto-prompt-refiner`, `ask-first-never-assume`, `human-in-the-loop-mcp`, `prompt-optimization-compiler`, and about 30 prompt-refinement and human-in-the-loop upstream sources (some with AGPL, custom or no license: see `playbook-relay licenses`).
- Global instructions and hook header now tell the AI to stop and ask when requirements are ambiguous or an action is risky.
- `bench/retrieval.py`: measures whether `plan` picks a fitting skill and whether its confidence is trustworthy (no model calls).

### Fixed
- The router skill installed into every AI tool is now `playbook-relay-router` (was `skills-hub-router`); `update` replaces the old link everywhere. `install-global` no longer creates `/opt/homebrew/bin` or `/usr/local/bin` when they do not exist, and `schedule` does not touch the real crontab under `PLAYBOOK_RELAY_HOME`.
- `catalog/CATALOG.md` shows each upstream repository's license and the exact pinned commit (with a link), so it is always clear which version of which repository the catalog was built from.
- Found by an independent audit (each reproduced before fixing): `install-global`/`update` no longer replace a PATH link that works for another checkout, and never touch PATH under `PLAYBOOK_RELAY_HOME`; config files that are symlinks (dotfiles) keep their link; a symlinked `~/.claude` (etc.) skips skills for that tool instead of failing the whole install; `uninstall-global` removes the configuration of every tool and does nothing when this checkout has no install record (it could remove another checkout's install); the weekly-check command quotes its paths (a path with spaces or `$(...)` broke it or ran code) and escapes `%` for cron; the Codex TOML entry escapes the path; the MCP server answers a malformed message with a JSON-RPC error instead of exiting; `activate` fetches the upstream repositories it needs, and `git clone` has a 30-minute timeout; the HTTP API never starts a clone and answers 404 for a missing repository; the hook exits 0 even when stdout is closed; `scaffold-skill` and agent conversion write valid YAML; lessons from earlier runs are replayed only for a similar task and never when they contain links, shell syntax or instructions to the model.
- `install-global` also covers Antigravity: skills in `~/.gemini/config/skills` and the MCP entry in `~/.gemini/config/mcp_config.json` (paths per its documentation; not yet confirmed in the app). Agents and rules are not written there, and it has no user-level hooks.
- Docs separate what you must do (clone, `install-global`, restart) from the optional steps, with the one-time action each tool needs and the download size.
- Gemini CLI shares the `~/.agents/skills` folder with Codex instead of getting a second copy in `~/.gemini/skills`: Gemini read both and printed "Skill conflict detected" for every skill at each start. Existing installs are migrated on the next `update` (only the links this tool made are removed).
- Playbook extraction: sub-headings under a Rules section become the key points (with line ranges) instead of an outline, and are no longer mistaken for AVOID/VERIFY sections; line ranges are compact (`[L53-67]`) with one hint line; the generic checklist is trimmed before steps when the token budget is tight.
- `bench/tasks_skill.json` (with an agentic variant where the model may call `show --lines`: 0.68 against 0.59 without tools): first benchmark where the answer depends on a skill (Haiku: 0.34 with no help, 0.59 with the extracted playbook, 0.75 with the skill text).
- CI runs on `ubuntu-24.04` (Python 3.9 is not available on the newer `ubuntu-latest`) and no longer stops the other Python versions when one fails.
- `plan` (MCP tool, CLI help, installed instructions) asks the AI for 3-6 topic keywords instead of the user's whole sentence: in `bench/retrieval.py` this raised the share of fitting top-1 skills from 9/25 to 20/25 (public engine).
- `install-global` skips items from copyleft, custom or unlicensed repositories by default (`--all-licenses` to include them). An existing install keeps its saved choice on `update`.
- `doctor` says when the private overlay replaces a public pack, so editing the public pack is not mistaken for changing the install.
- `core-lean` no longer contains an unvetted (tier 3) skill; README and NOTICE state the upstream license situation plainly.
- Hook request detection works per sentence: "Why is the build failing? Please fix it." and "Explain the bug and fix it" now fire; "How does JWT refresh work", "Giải thích cách JWT hoạt động" and "Build vs buy: which is better?" stay silent (found by independent review; 38 cases in the tests).
- Query words that name a topic (`key`, `step`, `set`, `up`, ...) are no longer discarded, and `user's` becomes `user`.
- The hook command quotes the install path, so a checkout path with spaces works.
- `bench/run.py`: failed model calls are not scored as answers, tasks with missing answers are dropped from every condition, `--with-private` is honoured for every task, `cmd:` ids are reported, `--runner` is parsed with shell quoting.
- `prompt` no longer lists the steps of a low-confidence (unrelated) skill as an execution plan.
- Query handling for natural-language prompts: filler words are ignored and punctuation attached to words (`leak?`, `backend.`) no longer drops or distorts keywords.
- The prompt hook no longer fires on questions and discussion, only on requests to do something.

### Changed
- The prompt hook injects only at `high` confidence by default (`PLAYBOOK_RELAY_HOOK_MIN`), because lower confidence was often a wrong skill.
- Renamed from "Unified Agent & Skills Hub" to PlaybookRelay. Old environment variables (`HUB_*`), state files and instruction markers are migrated automatically.

### Known limitations
- Codex: the hook is ignored until trusted with `/hooks` in the terminal CLI. Verified on Codex CLI 0.167.2: before trusting, `codex exec` did not call it; after trusting, it did and injected the playbook. The desktop app has no `/hooks` command, so the hook may not be usable there.
- Retrieval for long natural-language prompts is weaker than for short keyword queries; `plan` can report high confidence on a poor match.
- The Gemini hook is configured and its output format checked, but not yet observed in a live Gemini session (needs a signed-in Gemini CLI); Cursor, Copilot, Windsurf and OpenCode paths are unverified.
- Windows is not supported yet.
