# Command, tool and environment reference

Run `playbook-relay <command> --help` for every flag. `pbr` is a short alias.

## Everyday

| Command | Purpose |
| :--- | :--- |
| `plan "<task>"` | One call: best skill as a playbook (steps, pitfalls, verification, confidence). `--detail brief\|standard\|explicit` (explicit for small models), `--max-tokens N`, `--json`, `--no-log` |
| `search "<query>"` | Hybrid full-text and vector search over every skill, agent, command and rule. `--toon` for compact output |
| `recommend "<problem>"` | Ranked skills, agents and packs for a problem |
| `show <id>` | Read an item in slices: `--outline`, `--lines START:END`, `--full` |
| `feedback <id> good\|bad` | Rate a skill: `--note "<one line>"`, `--query "<task>"`. `--miss "<task>"` when nothing fit |
| `packs` | List curated packs |

## Install and maintenance

| Command | Purpose |
| :--- | :--- |
| `install-global` / `uninstall-global` | User-level install for every AI tool, and its removal (see [Install](INSTALL.md)) |
| `hooks install\|remove\|status` | Automatic playbook on every prompt. `--tools`, `--dry-run` |
| `update` | Rebuild catalog and docs, refresh the install. `--check` (read-only), `--upstream` (adopt upstream), `--force`, `--no-global` |
| `sync` | Fetch locked upstream revisions: `--new-only`, `--update-lock`, `--only <repo-id>`, `--jobs N`, `--no-rebuild` |
| `index` | Rebuild the search index (`catalog/INDEX_MAP.md` and the local SQLite database) |
| `schedule install\|remove\|status` | Weekly read-only upstream check (`--day`, `--hour`) |
| `doctor [--fix]` | Health check: Python and SQLite, index, packs, PATH, global install |
| `verify-packs` | Check that every pack reference exists in the catalog |

## Quality, safety, learning

| Command | Purpose |
| :--- | :--- |
| `licenses [--write]` | Upstream licenses; flags copyleft, custom and missing ones |
| `audit [--all] [--packs a,b] [--strict]` | Scan skills and their scripts for risky patterns (pipe-to-shell, prompt injection, ...) |
| `eval [--min-hit5 X]` | Retrieval quality on the golden query set (`tests/golden_queries.json`) |
| `learn-report` | Best and worst rated skills, never-rated skills, gaps |
| `scaffold-skill --from-gap N` | Create a draft skill for a task nothing covered |

## Other integrations

| Command | Purpose |
| :--- | :--- |
| `mcp` | Run the MCP server over stdio (what AI tools launch) |
| `mcp-config` | Print copy-ready MCP config for tools `install-global` does not cover |
| `serve` | Local HTTP API and web explorer on `127.0.0.1:8765` (`--host`, `--port`) |
| `prompt "<rough ask>" [--project DIR] [--compact]` | Compile a refined execution brief: detected workspace stack and guide files, the matching playbook (only when confident), a verification gate, and the best skill text. Paste it into any AI |
| `bundle` | Export packs or items as one knowledge file for web AIs (Custom GPTs, Claude Projects, Gems) |
| `activate`, `install`, `setup-ai`, `budget`, `stats` | Project-level activation (rarely needed: the global install already covers it), single-item install, one-shot setup, token-footprint audit, inventory statistics |

## MCP server `playbook-relay`

| Tool | Arguments | Returns |
| :--- | :--- | :--- |
| `plan` | `problem`, `detail`, `max_tokens` | The playbook. Call this first for any non-trivial task |
| `search` | `query`, `limit`, ... | Ranked items |
| `show` | `target`, `mode` (`outline`, `lines`, `full`), `lines` | Slices of one item |
| `recommend` | `problem`, `limit` | Ranked skills, agents, packs |
| `feedback` | `id`, `verdict`, `query`, `note`, `miss` | Records a rating or a gap |
| `packs` | none | Curated packs |
| `budget` | `target` | Token footprint of what is installed |
| `refine_prompt` | `problem`, `limit`, `compact`, `project` | Same refined brief as the `prompt` command; `project` must stay inside the server workspace |
| `activate` | `packs`, `target`, `project` | Copies packs into a project. Rarely needed |

Resources: `relay://index-map` (compact index) and `relay://packs`.

## Environment variables

| Variable | Effect |
| :--- | :--- |
| `PLAYBOOK_RELAY_HOME` | Treat this directory as `$HOME` (rehearse an install in a scratch directory) |
| `PLAYBOOK_RELAY_NO_FETCH=1` | Never run `git clone`/`fetch`; skills whose source is missing are skipped |
| `PLAYBOOK_RELAY_ALLOW_PARTIAL=1` | Allow a catalog rebuild while some upstream repos are missing (normally refused, it would drop their items) |
| `PLAYBOOK_RELAY_HOOK=off` | Disable the prompt hook for this run |
| `PLAYBOOK_RELAY_HOOK_MIN=medium` | Lowest confidence at which the hook injects a playbook. Default `high`: at medium, more than half of the chosen skills did not fit in `bench/retrieval.py` |
| `PLAYBOOK_RELAY_LEARN=off` | Stop recording feedback and served plans |
| `PLAYBOOK_RELAY_LEARN_FILE` | Use another learning file |
| `PLAYBOOK_RELAY_PRIVATE` | Path of a private overlay, or `off` to ignore it (see the README) |
