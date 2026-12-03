#!/usr/bin/env python3
"""User-level (global) installation of the PlaybookRelay into AI tools.

The hub is a shared library that AI assistants consult while working on *their own* projects. Nothing here touches a
project: skills are symlinked from the hub into each tool's user directory (so hub updates are visible immediately),
the MCP server is registered once per tool, and a managed instruction block tells the assistant how to query the hub.

Ownership records live inside the hub (.hub-global-state.json), never in $HOME.
"""

from __future__ import annotations

import contextlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import hub
import relay_private
from build_index import atomic_write_text, build_all_indexes

MCP_NAME = "playbook-relay"
LEGACY_MCP_NAMES = ("unified-skills-hub",)  # earlier name of this server; removed on install/update/uninstall
BEGIN, END = "<!-- playbook-relay:begin -->", "<!-- playbook-relay:end -->"
TOML_BEGIN, TOML_END = "# playbook-relay:begin", "# playbook-relay:end"
LEGACY_MARKERS = {BEGIN: ("<!-- skills-hub:begin -->", "<!-- skills-hub:end -->"),
                  TOML_BEGIN: ("# skills-hub:begin", "# skills-hub:end")}  # written by versions before the rename
DEFAULT_PACKS = "core-lean"

# Per-tool user-level layout (paths relative to $HOME), following each tool's user directories. `playbook-relay doctor`
# reports anything that does not resolve. roo has no stable user-level skill directory, so it is reached through MCP
# only (`playbook-relay mcp-config`). A spec value of None removes that key from the tool's project-level layout.
GLOBAL_TOOLS: dict[str, dict[str, Any]] = {
    "claude": {"spec": {"dot": ".claude"}, "binary": "claude",
               "doc": ".claude/CLAUDE.md", "mcp": ("claude-cli", None)},
    "codex": {"spec": {"dot": ".codex"}, "binary": "codex",
              "doc": ".codex/AGENTS.md", "mcp": ("toml", ".codex/config.toml")},
    # Gemini CLI also reads ~/.agents/skills; installing in both places makes it print "Skill conflict detected" at every start
    "gemini": {"spec": {"dot": ".gemini", "skill_dot": ".agents"}, "binary": "gemini",
               "doc": ".gemini/GEMINI.md", "mcp": ("json", ".gemini/settings.json")},
    "cursor": {"spec": {"dot": ".cursor"}, "binary": "cursor",
               "doc": None, "mcp": ("json", ".cursor/mcp.json")},
    "windsurf": {"spec": {"dot": ".codeium/windsurf"}, "binary": "windsurf",
                 "doc": ".codeium/windsurf/memories/global_rules.md",
                 "mcp": ("json", ".codeium/windsurf/mcp_config.json")},
    "copilot": {"spec": {"dot": ".copilot"}, "binary": "copilot",
                "doc": ".copilot/copilot-instructions.md", "mcp": (None, None)},
    # Antigravity (IDE and CLI), per its docs: global skills in ~/.gemini/config/skills, MCP in ~/.gemini/config/mcp_config.json.
    # It has no user-level hooks and no instruction file of its own, and its agents are plugins, so only skills + MCP.
    "antigravity": {"spec": {"dot": ".gemini/config", "agent_mode": None, "rule_dir": None, "doc": None}, "binary": "agy",
                    "doc": None, "mcp": ("json", ".gemini/config/mcp_config.json")},
    "opencode": {"spec": {"dot": ".config/opencode"}, "binary": "opencode",
                 "doc": ".config/opencode/AGENTS.md", "mcp": ("opencode-json", ".config/opencode/opencode.json")},
}


def home() -> Path:
    """$HOME, overridable with PLAYBOOK_RELAY_HOME (legacy: HUB_HOME) so installs can be rehearsed in a scratch directory."""
    return Path(relay_private.env("PLAYBOOK_RELAY_HOME", "HUB_HOME") or Path.home()).resolve()


def state_file() -> Path:
    new, old = hub.ROOT / ".playbook-relay-global.json", hub.ROOT / ".hub-global-state.json"
    if not new.exists() and old.exists():
        old.rename(new)  # migrate the ownership record written before the rename
    return new


def lock_file() -> Path:
    return hub.ROOT / ".playbook-relay-global.lock"


def hub_bin() -> str:
    return str(hub.ROOT / "playbook-relay")


@contextlib.contextmanager
def global_targets():
    """Temporarily point hub.AI_TARGETS at user-level directories."""
    saved = hub.AI_TARGETS
    hub.AI_TARGETS = {name: {k: v for k, v in {**saved[name], **cfg["spec"]}.items() if v is not None}
                      for name, cfg in GLOBAL_TOOLS.items()}
    try:
        yield
    finally:
        hub.AI_TARGETS = saved


def detect_tools() -> list[str]:
    base = home()
    found = []
    for name, cfg in GLOBAL_TOOLS.items():
        if shutil.which(cfg["binary"]) or (base / cfg["spec"]["dot"]).is_dir():
            found.append(name)
    return found


def parse_tools(raw: str) -> list[str]:
    if raw in ("", "auto"):
        return detect_tools()
    if raw == "all":
        return list(GLOBAL_TOOLS)
    names = [n.strip().lower() for n in raw.split(",") if n.strip()]
    unknown = [n for n in names if n not in GLOBAL_TOOLS]
    if unknown:
        raise ValueError(f"Unknown tool(s): {', '.join(unknown)}. Choose from: {', '.join(GLOBAL_TOOLS)}, auto, all")
    return names


def _state_tools(state: dict[str, Any]) -> list[str]:
    recorded = state.get("tools")  # the tools asked for; "target" only lists those that received skills
    names = recorded if isinstance(recorded, list) else str(state.get("target", "")).split(",")
    return [t for t in names if t in GLOBAL_TOOLS]


def _symlinked_roots(tools: list[str]) -> dict[str, str]:
    """Tools whose top-level folder under $HOME is a symlink (a dotfiles setup). Skill installation refuses symlinked
    ancestors on purpose, so those tools get instructions and MCP only, instead of the whole install failing."""
    out = {}
    with global_targets():
        for tool in tools:
            spec = hub.AI_TARGETS[tool]
            for dot in {spec["dot"], spec.get("skill_dot", spec["dot"])}:
                root = Path(dot).parts[0]
                if (home() / root).is_symlink():
                    out[tool] = f"~/{root}"
    return out


# ---------------------------------------------------------------- managed text blocks

def instruction_body() -> str:
    cli = hub_bin()
    return (
        "# PlaybookRelay (shared library)\n\n"
        f"A shared, read-only library of skills, agents, commands and rules lives at `{hub.ROOT}`. "
        "It is not part of any project: never copy it into a project or edit it while working on one.\n\n"
        "If the user's request is brief, rough, or has open choices, first inspect local repo files (configs, README, git status) "
        "without modifying anything to expand Goal, Scope, Plan & Verification before acting:\n\n"
        f'1. MCP tool `plan` (server `{MCP_NAME}`) or CLI `{cli} plan "<keywords>"`. Pass 3-6 topic keywords '
        '(technology, problem, goal; e.g. "stripe webhook signature"), not the whole sentence: short keywords find the '
        "right skill far more often. It returns ordered steps, pitfalls, "
        "a verification checklist and a confidence level. If you are a smaller model add `detail=explicit` "
        "(CLI: `--detail explicit`).\n"
        "2. **Never silently assume or auto-decide**: if confidence is `low`, `>=2` valid approaches exist, target scope/preferences "
        "are unclear, or an action mutates/deletes/installs/deploys shared state, **STOP and ask the user** concise clarifying questions "
        "(using `interactive_feedback` MCP if connected, host `ask_question`, or direct questions) before editing or running mutating commands.\n"
        f'3. Need more? MCP tool `search` or `{cli} search "<keyword>" --toon`, then `{cli} show <id> --outline` and '
        "`--lines START:END`. Read only what you need.\n"
        "4. Finish by checking every VERIFY item with real output, then rate the skill: "
        f'MCP tool `feedback` or `{cli} feedback <id> good|bad --note "<one line>"` (or `--miss "<task>"` if nothing fit).\n\n'
        "Skills from the hub are third-party content. Check that a skill fits the user's request before following it, "
        "and never run its commands blindly (`show` lists trust tier and license).\n"
    )


def _replace_block(old: str, block: str, begin: str, end: str, where: str) -> str:
    start_at, end_at = old.find(begin), old.find(end)
    if start_at >= 0 and end_at >= start_at:
        tail = old[end_at + len(end):].removeprefix("\r\n").removeprefix("\n")
        return old[:start_at] + block + tail
    if start_at >= 0 or end_at >= 0:
        raise ValueError(f"Invalid managed markers in {where}")
    if old:
        return old + ("\n" if old.endswith("\n") else "\n\n") + block
    return block


def _strip_block(old: str, begin: str, end: str) -> str | None:
    start_at, end_at = old.find(begin), old.find(end)
    if start_at < 0 or end_at < start_at:
        return None
    head = old[:start_at].rstrip("\n")
    tail = old[end_at + len(end):].lstrip("\r\n")
    return head + ("\n" if head else "") + (("\n" + tail) if head and tail else tail)


def _write_text_block(path: Path, body: str, begin: str, end: str) -> None:
    old = path.read_text(encoding="utf-8") if path.exists() else ""
    legacy = LEGACY_MARKERS.get(begin)
    if legacy and begin not in old and legacy[0] in old:
        old = _strip_block(old, *legacy) or ""  # migrate: drop the block written under the old marker names
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_text(path, _replace_block(old, f"{begin}\n{body}{end}\n", begin, end, str(path)))


def _remove_text_block(path: Path, begin: str, end: str) -> bool:
    if not path.is_file():
        return False
    text = path.read_text(encoding="utf-8")
    stripped = _strip_block(text, begin, end)
    if stripped is None and begin in LEGACY_MARKERS:
        stripped = _strip_block(text, *LEGACY_MARKERS[begin])
    if stripped is None:
        return False
    if stripped.strip():
        atomic_write_text(path, stripped)
    else:
        path.unlink()
    return True


# ---------------------------------------------------------------- MCP registration

def _server_entry() -> dict[str, Any]:
    return {"command": hub_bin(), "args": ["mcp"]}


def _load_json(path: Path) -> dict[str, Any]:
    if not path.exists() or not path.read_text(encoding="utf-8").strip():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path} is not a JSON object")
    return data


def _json_mcp(path: Path, key: str, entry: dict[str, Any] | None) -> bool:
    """Write or remove our entry. Returns False when a removal found nothing to remove."""
    data = _load_json(path)  # raises on invalid JSON: never overwrite a config we cannot parse
    servers = data.get(key, {})
    if not isinstance(servers, dict):
        raise ValueError(f"{path}: '{key}' is not an object")
    legacy = [name for name in LEGACY_MCP_NAMES if name in servers]
    if entry is None:
        if MCP_NAME not in servers and not legacy:
            return False
        servers.pop(MCP_NAME, None)
    else:
        servers[MCP_NAME] = entry
    for name in legacy:
        servers.pop(name)
    data[key] = servers
    if path.exists():
        backup = path.with_name(path.name + ".skills-hub.bak")
        if not backup.exists():
            shutil.copy2(path, backup)
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_text(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    return True


def _claude_cli(remove: bool) -> str:
    exe = shutil.which("claude")
    manual = f"claude mcp add --scope user {MCP_NAME} -- {hub_bin()} mcp"
    if not exe:
        return f"skipped: claude CLI not found (run: {manual})"
    env = {**os.environ, "HOME": str(home())}
    for name in (MCP_NAME, *LEGACY_MCP_NAMES):
        subprocess.run([exe, "mcp", "remove", "--scope", "user", name],
                       capture_output=True, text=True, timeout=60, env=env)
    if remove:
        return "removed"
    result = subprocess.run([exe, "mcp", "add", "--scope", "user", MCP_NAME, "--", hub_bin(), "mcp"],
                            capture_output=True, text=True, timeout=60, env=env)
    if result.returncode:
        return f"failed: {(result.stderr or result.stdout).strip()[:200]} (run: {manual})"
    return "registered"


def register_mcp(tool: str, remove: bool = False) -> str:
    kind, rel = GLOBAL_TOOLS[tool]["mcp"]
    if kind is None:
        return "not applicable (skills + CLI only)"
    if kind == "claude-cli":
        return _claude_cli(remove)
    path = home() / rel
    if kind == "json":
        changed = _json_mcp(path, "mcpServers", None if remove else _server_entry())
        if remove and not changed:
            return "not installed"
    elif kind == "opencode-json":
        changed = _json_mcp(path, "mcp", None if remove else {"type": "local", "command": [hub_bin(), "mcp"], "enabled": True})
        if remove and not changed:
            return "not installed"
    elif kind == "toml":
        existing = path.read_text(encoding="utf-8") if path.exists() else ""
        if remove:
            if not _remove_text_block(path, TOML_BEGIN, TOML_END):
                return "not installed"
        elif "[mcp_servers.playbook_relay]" in existing and TOML_BEGIN not in existing and LEGACY_MARKERS[TOML_BEGIN][0] not in existing:
            return "skipped: an unmanaged [mcp_servers.playbook_relay] entry already exists"
        else:
            body = f'[mcp_servers.playbook_relay]\ncommand = {json.dumps(hub_bin())}\nargs = ["mcp"]\n'
            _write_text_block(path, body, TOML_BEGIN, TOML_END)
    return "removed" if remove else "registered"


# ---------------------------------------------------------------- install / uninstall / update

def _read_state() -> dict[str, Any]:
    path = state_file()
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def migrate_gemini_skills() -> int:
    """Versions before the shared-folder change linked Gemini's skills into ~/.gemini/skills. Remove those links (only
    our own symlinks) and forget them, so Gemini no longer sees every skill twice."""
    state = _read_state()
    files = state.get("files", {})
    old = [key for key in files if key.startswith(".gemini/skills/")]
    for key in old:
        dest = home() / key
        if dest.is_symlink() and Path(os.readlink(dest)).is_relative_to(hub.ROOT):
            dest.unlink()
        files.pop(key)
    if old:
        atomic_write_text(state_file(), json.dumps(state, indent=2) + "\n")
        with contextlib.suppress(OSError):
            (home() / ".gemini" / "skills").rmdir()  # only succeeds when empty
    return len(old)


def license_notes(packs: list[str], skipped: bool = False) -> list[str]:
    """Which pack items come from repos whose license is copyleft/custom or missing (informational)."""
    import contextlib
    import licenses
    flagged: dict[str, list[str]] = {}
    with contextlib.closing(hub.open_index_db()) as conn:
        for name in packs:
            for item_id in hub.load_packs().get(name, {}).get("items", []):
                item = hub.resolve_item_sqlite(conn, item_id)
                if item:
                    lic = hub.repo_license(item["repo"])
                    if lic != "hub-local" and licenses.risk(lic) != "ok":
                        flagged.setdefault(f"{item['repo']} ({lic})", []).append(item["slug"])
    if not flagged:
        return []
    out = ["License notes (symlinks stay on your machine; review before redistributing or using commercially):"] if not skipped else \
        ["Skipped: these repositories use copyleft, custom or missing licenses:"]
    out += [f"  {repo}: {', '.join(slugs)}" for repo, slugs in flagged.items()]
    out.append("  They are skipped unless you pass --all-licenses." if skipped else "  Skip them with --permissive-only.")
    return out


def _fetch_pack_sources(packs: list[str]) -> list[str]:
    """A fresh clone has no upstream checkouts: fetch only the repositories the chosen packs need."""
    import contextlib
    repos: set[str] = set()
    with contextlib.closing(hub.open_index_db()) as conn:
        for name in packs:
            for item_id in hub.load_packs().get(name, {}).get("items", []):
                item = hub.resolve_item_sqlite(conn, item_id)
                if item and item["path"].startswith("sources/"):
                    repos.add(item["repo"])
    return hub.ensure_repos(repos)


def install_global(packs: list[str], tools: list[str], *, mcp: bool = True, instructions: bool = True,
                   copy: bool = False, dry_run: bool = False, permissive_only: bool = False, hooks: bool = False) -> list[str]:
    if not tools:
        raise ValueError("No supported AI tool detected. Pass --tools claude,codex,gemini,... explicitly.")
    out = [f"Hub   : {hub.ROOT}", f"Home  : {home()}", f"Tools : {', '.join(tools)}",
           f"Packs : {', '.join(packs)}", f"Mode  : {'copy' if copy else 'symlink (live updates)'}"]
    notes = license_notes(packs, skipped=permissive_only)
    if dry_run:
        out += notes
        out.append("Dry run: no files changed.")
        return out
    import licenses

    def allowed(item: dict[str, Any]) -> bool:
        if not hub.source_path(item["path"]).is_file():
            return False  # upstream could not be fetched; never abort the whole install over it
        if not permissive_only:
            return True
        lic = hub.repo_license(item["repo"])
        return lic == "hub-local" or licenses.risk(lic) == "ok"

    migrate_gemini_skills()
    unreachable = _fetch_pack_sources(packs)
    out += [f"  could not fetch upstream repository: {rid} (its items are skipped)" for rid in unreachable]
    report: dict[str, Any] = {}
    blocked = _symlinked_roots(tools)
    out += [f"  [{tool}] {where} is a symlink: skills not linked there (instructions and MCP are still set up)" for tool, where in blocked.items()]
    skill_tools = [t for t in tools if t not in blocked]
    counts: dict[str, int] = {}
    if skill_tools:
        with global_targets():
            _, counts, _ = hub.activate_packs(
                packs, ",".join(skill_tools), home(), copy_mode=copy, clean=True, deploy_router=True,
                state_file=state_file(), lock_file=lock_file(), skip_conflicts=True, report=report, item_filter=allowed,
            )
    state = _read_state()
    state["tools"] = tools
    state["permissive_only"] = permissive_only  # `playbook-relay update` replays the same choice
    atomic_write_text(state_file(), json.dumps(state, indent=2) + "\n")
    out.append(f"Installed: {counts}")
    out += notes + (["Only permissively licensed items were installed. Add --all-licenses to include the rest."] if permissive_only else [])
    out += [f"  kept your existing ~/{s}" for s in report.get("skipped", [])]
    if instructions:
        for tool in tools:
            doc = GLOBAL_TOOLS[tool]["doc"]
            if not doc:
                continue
            try:
                _write_text_block(home() / doc, instruction_body(), BEGIN, END)
                out.append(f"  [{tool}] instructions -> ~/{doc}")
            except (OSError, ValueError) as exc:
                out.append(f"  [{tool}] instructions skipped: {exc}")
    if hooks:
        import hub_hooks
        for tool in tools:
            if tool in hub_hooks.ADAPTERS:
                try:
                    out += hub_hooks.install_one(hub_hooks.ADAPTERS[tool])
                except (OSError, ValueError) as exc:
                    out.append(f"  [{tool}] hook skipped: {exc}")
    if mcp:
        for tool in tools:
            try:
                out.append(f"  [{tool}] MCP {register_mcp(tool)}")
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                out.append(f"  [{tool}] MCP skipped: {exc}")
    return out


def uninstall_global() -> list[str]:
    state = _read_state()
    if not state:
        # Blocks and entries are matched by name, not by checkout: with no record here this could remove another checkout's install.
        return ["Nothing is recorded for this checkout (no state file), so nothing was removed. "
                "If an install is left over, run `install-global` once from this checkout and then `uninstall-global`."]
    migrate_gemini_skills()
    state = _read_state()
    tools = _state_tools(state) or list(GLOBAL_TOOLS)
    out = []
    if state:
        recorded = list(state.get("files", {}))
        linked = [t for t in tools if t not in _symlinked_roots(tools)]  # skills were never linked into a symlinked folder
        if linked:
            with global_targets():
                hub.install_items([], ",".join(linked), home(), False, True,
                                  state_file=state_file(), lock_file=lock_file(), skip_conflicts=True)
        # `clean` deliberately keeps the router; on uninstall remove it too, but only if it is still our symlink.
        for rel in recorded:
            dest = home() / rel
            if dest.is_symlink() and Path(os.readlink(dest)).is_relative_to(hub.ROOT):
                dest.unlink()
        for tool in linked:
            dot = Path(GLOBAL_TOOLS[tool]["spec"]["dot"])
            for sub in ("skills", "agents"):
                with contextlib.suppress(OSError):
                    (home() / dot / sub).rmdir()  # only succeeds when empty
        out.append("Removed hub-managed skills and agents (your own files were left alone).")
    for tool in GLOBAL_TOOLS:  # every tool, not only the last install's: earlier installs may have configured others
        doc = GLOBAL_TOOLS[tool]["doc"]
        if doc and _remove_text_block(home() / doc, BEGIN, END):
            out.append(f"  [{tool}] instructions removed from ~/{doc}")
        try:
            result = register_mcp(tool, remove=True)
            if not result.startswith(("not installed", "not applicable")):
                out.append(f"  [{tool}] MCP {result}")
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            out.append(f"  [{tool}] MCP removal skipped: {exc}")
    import hub_hooks
    for adapter in hub_hooks.ADAPTERS.values():
        try:
            line = hub_hooks.remove_one(adapter)[0]
            if "removed" in line:
                out.append(line)
        except (OSError, ValueError):
            pass
    state_file().unlink(missing_ok=True)
    lock_file().unlink(missing_ok=True)
    return out or ["Nothing was installed."]


def refresh_catalog(upstream: bool, force: bool = False) -> list[str]:
    out = []
    if upstream:
        import hub_update
        out += hub_update.upgrade(force=force)
        if out and out[0].startswith("ROLLED BACK"):
            return out
    manifest = json.loads(hub.MANIFEST_PATH.read_text(encoding="utf-8"))["repositories"]
    absent = [r["id"] for r in manifest if not (hub.ROOT / r["local_path"] / ".git").exists()]
    if absent:
        out.append(f"Catalog not rebuilt: {len(absent)}/{len(manifest)} upstream repositories are fetched on demand and not on disk. "
                   "`playbook-relay sync --new-only` downloads them all (large); the shipped catalog stays valid.")
    else:
        subprocess.run([sys.executable, "-B", "-S", str(hub.ROOT / "scripts/build_catalog.py")],
                       stdout=subprocess.DEVNULL, check=True)
    build_all_indexes()
    out.append("Search index rebuilt.")
    return out


def global_status() -> tuple[list[str], list[str]]:
    """(report lines, issues) for `playbook-relay doctor`."""
    state = _read_state()
    if not state:
        return ["  [WARN] Global install not set up (run `playbook-relay install-global`)"], []
    lines, issues = [], []
    tools = _state_tools(state)
    files = state.get("files", {})
    dangling = [rel for rel in files if (home() / rel).is_symlink() and not (home() / rel).exists()]
    lines.append(f"  [OK] Global install: {len(files)} managed items for {', '.join(tools)}"
                 f" (packs: {', '.join(state.get('active_packs', []))})")
    if dangling:
        issues.append(f"{len(dangling)} global links are dangling (run `playbook-relay update`)")
        lines.append(f"  [FAIL] {issues[-1]}: {dangling[:3]}")
    for tool in tools:
        doc = GLOBAL_TOOLS[tool]["doc"]
        if not doc:
            continue
        path = home() / doc
        if BEGIN not in (path.read_text(encoding="utf-8") if path.is_file() else ""):
            issues.append(f"{tool}: hub instructions missing in ~/{doc} (run `playbook-relay update`)")
            lines.append(f"  [FAIL] {issues[-1]}")
    return lines, issues


# ---------------------------------------------------------------- CLI entry points

def cmd_install_global(args) -> None:
    try:
        packs = [p.strip() for p in args.packs.split(",") if p.strip()]
        for line in install_global(packs, parse_tools(args.tools), mcp=not args.no_mcp,
                                   instructions=not args.no_instructions, copy=args.copy, dry_run=args.dry_run,
                                   permissive_only=not args.all_licenses, hooks=args.with_hooks):
            print(line)
    except (ValueError, OSError) as exc:
        print(f"hub: {exc}", file=sys.stderr)
        sys.exit(1)
    if not args.dry_run:
        print("Done. Restart each AI tool so it reloads skills and MCP servers. Later, `playbook-relay update` refreshes everything.")


def cmd_uninstall_global(_args) -> None:
    for line in uninstall_global():
        print(line)


def cmd_update(args) -> None:
    if args.check:
        import hub_update
        lines = hub_update.check_upstream()
        print("\n".join(lines))
        import hub_schedule
        with contextlib.suppress(OSError):  # lets `doctor` show when the last check ran, scheduled or by hand
            hub_schedule.report_path().write_text("\n".join(lines) + "\n", encoding="utf-8")
        return
    for line in refresh_catalog(args.upstream, args.force):
        print(line)
    for line in hub.render_docs_stats():
        print(line)
    state = _read_state()
    if state and not args.no_global:
        for line in install_global(state.get("active_packs") or [DEFAULT_PACKS], _state_tools(state), copy=False,
                                   permissive_only=bool(state.get("permissive_only"))):
            print(line)
    elif not state:
        print("Global install not set up; run `playbook-relay install-global` once.")
