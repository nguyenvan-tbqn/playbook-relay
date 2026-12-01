# Install and uninstall

## Requirements

- Python 3.9 or newer and git. No third-party Python packages.
- macOS or Linux. Windows is not tested yet (see [Support](#support)).

## Install once, for every AI tool

```bash
git clone https://github.com/nguyenvan-tbqn/playbook-relay.git && cd playbook-relay
./playbook-relay install-global --dry-run   # list every change first
./playbook-relay install-global             # apply
```

`install-global` works at user level only. It never writes into your projects.

| What it adds | Where (per detected tool) |
| :--- | :--- |
| Skills (symlinks to one source) | `~/.claude/skills`, `~/.agents/skills` (Codex and Gemini CLI share it), `~/.cursor/skills`, `~/.copilot/skills`, ... |
| MCP server `playbook-relay` | Claude Code (`claude mcp add --scope user`), `~/.codex/config.toml`, `~/.gemini/settings.json`, `~/.cursor/mcp.json`, Windsurf and OpenCode configs |
| A short instruction block | `~/.claude/CLAUDE.md`, `~/.codex/AGENTS.md`, `~/.gemini/GEMINI.md`, `~/.copilot/copilot-instructions.md`, ... between `<!-- playbook-relay:begin -->` and `<!-- playbook-relay:end -->` |
| Commands on your PATH | `playbook-relay` and `pbr` |

Everything it created is recorded in `.playbook-relay-global.json` inside the clone, so removal only touches what it
added. Your own files and settings are left alone.

Options: `--tools claude,codex` (default: every detected tool), `--packs <a,b>` (default `core-lean`),
`--copy` (copy instead of symlink; symlinks give live updates), `--no-mcp`, `--no-instructions`, `--no-cli`,
`--all-licenses` (also install items from upstream repos with copyleft, custom or missing licenses; by default these are skipped), `--with-hooks`.

Upstream repositories are cloned lazily: only the repositories your packs need, once. Restart your AI tools afterwards.

## What you must do, and what is optional

Required: clone, `install-global` (run `--dry-run` first if you want to see the changes), restart your AI tools. After
that the skills, the MCP tools and the instruction block work in every detected tool. The first search builds the local
search index (a few seconds). The default pack downloads 8 upstream repositories, about 230 MB.

Optional, and only for the tools that support them:

| Step | Applies to | One-time action |
| :--- | :--- | :--- |
| `hooks install` | Claude Code | none (works after a restart) |
| | Codex CLI | trust the hook: run `codex` in a terminal and type `/hooks` |
| | Gemini CLI | sign in with an API key or Vertex AI (personal Google sign-in is no longer accepted) and trust the folder |
| | Cursor, Copilot, Windsurf, Antigravity | not available: their hooks cannot add context |
| `schedule install` | macOS (launchd) or Linux (cron) | none |
| `update`, `update --upstream` | everyone | run when you want newer skills |

## Automatic playbooks

```bash
playbook-relay hooks install --dry-run
playbook-relay hooks install      # or: install-global --with-hooks
playbook-relay hooks status --tools all
```

See the table in the [README](../README.md#automatic-playbooks-prompt-hooks). Codex asks you to trust the hook once
by running `codex` in a terminal and typing `/hooks` (the Codex desktop app has no `/hooks` command, and `codex exec` skips hooks that are not trusted). Gemini CLI needs version 0.26 or newer.

## Keep it current

```bash
playbook-relay update             # rebuild catalog and docs, refresh the install
playbook-relay update --check     # read-only: which upstream repos have new commits
playbook-relay update --upstream  # adopt upstream changes (changelog, license diff, rollback)
playbook-relay schedule install   # weekly read-only check
```

Because skills are symlinks, a `git pull` or `update` is picked up by every AI tool immediately. See
[Update policy](UPDATE_POLICY.md).

## Uninstall

```bash
playbook-relay hooks remove
playbook-relay uninstall-global
```

Then delete the clone. Nothing else on your machine refers to it.

## Support

| Tool | Skills | MCP | Instructions | Prompt hook | Status |
| :--- | :---: | :---: | :---: | :---: | :--- |
| Claude Code | yes | yes | yes | yes | tested on macOS, hook verified in a live session |
| Codex CLI | yes | yes | yes | yes | hook verified with Codex CLI 0.167.2 (after trusting it with `/hooks`); the desktop app has no `/hooks` |
| Gemini CLI | yes | yes | yes | yes (0.26+) | configuration tested; hook output format checked, not yet seen in a live session (Gemini CLI 0.37 no longer accepts personal Google sign-in; an API key or Vertex AI is needed) |
| Antigravity (IDE and CLI) | yes | yes | no | no (hooks only per workspace or plugin) | skills in `~/.gemini/config/skills` and MCP in `~/.gemini/config/mcp_config.json`, per its docs; unverified in the app |
| Cursor | yes | yes | no global file | no | paths per its docs; unverified |
| GitHub Copilot | yes | no | yes | no | paths per its docs; unverified |
| Windsurf | yes | yes | yes | no | paths per its docs; unverified |
| OpenCode | yes | yes | yes | not yet | paths per its docs; unverified |

"Unverified" means the files are written where the tool documents them, but nobody has confirmed the tool reads them.
Reports are welcome (see [CONTRIBUTING](../CONTRIBUTING.md)).
