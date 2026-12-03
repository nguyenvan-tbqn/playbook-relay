# FAQ and troubleshooting

Run `playbook-relay doctor` first. It checks Python and SQLite, the index, packs, PATH and the global install, and
`doctor --fix` repairs a missing index or CLI link.

## Install

**`install-global` found no AI tool.** Detection looks for the tool's binary on PATH or its config folder in `$HOME`.
Name the tools explicitly: `install-global --tools claude,codex`.

**My AI tool does not see the skills or the MCP server.** Restart it. Then check the config it should have received
(`install-global --dry-run` lists every path). For tools not covered, `playbook-relay mcp-config` prints copy-ready config.

**It says an upstream repository is missing.** Repositories are cloned lazily. Fetch them with
`playbook-relay sync --new-only` (or `--only <repo-id>`). With `PLAYBOOK_RELAY_NO_FETCH=1` nothing is fetched and those
skills are skipped.

**`Refusing to rebuild catalog.json: N upstream repositories are not on disk`.** Intentional: a partial rebuild would
drop those items. Run `playbook-relay sync --new-only`, or set `PLAYBOOK_RELAY_ALLOW_PARTIAL=1` if you accept a smaller catalog.

**How do I try the install without touching my real config?** `PLAYBOOK_RELAY_HOME=/tmp/scratch ./playbook-relay install-global`.

**How do I remove everything?** `playbook-relay hooks remove && playbook-relay uninstall-global`, then delete the clone.

## Hooks

**The hook does nothing.** It stays silent for slash commands, very short prompts, questions and discussion, low
confidence matches (only `high` is injected; set `PLAYBOOK_RELAY_HOOK_MIN=medium` to include medium), unvetted skills, and a skill already injected in the same session. Try a clear task such as
"fix the failing test in the payments module". Check `playbook-relay hooks status --tools all`.

**Codex does not run it.** Codex ignores a hook until you trust it. Run `codex` in a terminal (the CLI, not the desktop app), type `/hooks`, and trust the `playbook-relay hook-context --tool codex` entry. `codex exec` skips untrusted hooks, so it will not trigger it. Check with `codex features list` that `hooks` is enabled. Confirm it ran with `grep '"source": "hook:codex"' .playbook-relay-learning.jsonl`.

**Gemini CLI does not run it.** Needs Gemini CLI 0.26 or newer.

**Cursor, Copilot, Windsurf.** Their hooks cannot add context, so there is no automatic playbook. Skills, global
instructions and MCP tools still work; the AI chooses to call `plan`.

**Turn it off for one run.** `PLAYBOOK_RELAY_HOOK=off <tool>`.

**Can a hook break my prompt?** No. It always exits 0, and any error prints nothing.

## Using it

**`plan` says confidence is low.** No skill matched well. Rephrase as 3-6 topic keywords (technology, problem, goal, e.g. `stripe webhook signature`); whole sentences match much worse. Or accept the
suggestion to ask a clarifying question. Record the gap with `playbook-relay feedback --miss "<task>"`; `learn-report`
lists gaps and `scaffold-skill --from-gap N` drafts a skill.

**`plan` shows an outline instead of steps.** The chosen skill has no workflow section. Read the pointed line ranges
with `show <id> --lines A:B`, or improve the skill (see [Authoring](AUTHORING.md)).

**Search finds nothing in my language.** English and Vietnamese are supported; other languages depend on the skill text.

**Does it send my prompts anywhere?** No. See [Architecture and privacy](ARCHITECTURE.md#privacy-what-is-stored-and-what-leaves-your-machine).

## Updating

**Will an update break my setup?** `update --upstream` records a changelog, compares licenses, scans changes, and
restores the previous pins if a pack would lose items. `update --check` is read-only.

**Updates for skills I symlinked?** Automatic: they point at the clone, so `git pull` or `update` is enough.

## Platforms

macOS is tested. Linux is tested in a clean container (install, hooks, cron, uninstall) and by CI. Native Windows is not
supported because symlinks and the shell launcher need adaptation; WSL2 should work like Linux but is untested. See
[Per operating system](INSTALL.md#per-operating-system) and the [roadmap](ROADMAP.md).
