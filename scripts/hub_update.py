#!/usr/bin/env python3
"""Upstream update policy: check, adopt with a changelog, roll back when it breaks packs, and audit content.

Policy in one paragraph: every upstream repo is pinned to a commit (sources-manifest.json). Nothing moves until
`playbook-relay update --upstream` is run on purpose. That run fetches new commits, rebuilds the catalog, diffs it against the
previous one, records the diff in catalog/CHANGELOG.md, flags license changes and risky content, and rolls the pins
back automatically if a pack now references items that disappeared.
"""

from __future__ import annotations

import concurrent.futures
import datetime
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import hub

CHANGELOG_LIMIT = 40

RULES: list[tuple[str, str, re.Pattern[str]]] = [
    ("high", "pipe-to-shell", re.compile(r"(?:curl|wget)[^\n|]*\|\s*(?:sudo\s+)?(?:ba|z)?sh\b", re.I)),
    ("high", "prompt-injection", re.compile(r"ignore (?:all |any )?(?:previous|prior|above|earlier) (?:instructions|rules|prompts)|"
                                            r"disregard (?:all |any )?(?:previous|prior|above)", re.I)),
    ("high", "secret-exfiltration", re.compile(r"(?:\.ssh/id_|\.aws/credentials|\.npmrc)[^\n]{0,80}(?:curl|wget|https?://)", re.I)),
    ("high", "destructive-root", re.compile(r"rm\s+-rf\s+(?:/|~|\$HOME)(?:\s|$|\*)")),
    ("medium", "obfuscated-exec", re.compile(r"base64\s+(?:-d|--decode)[^\n]*\|\s*(?:ba)?sh|eval\s*\(\s*(?:atob|base64)", re.I)),
    ("medium", "hidden-html-instruction", re.compile(r"<!--[^>]{0,200}(?:ignore|you must|system prompt)[^>]*-->", re.I)),
    ("medium", "invisible-characters", re.compile("[\U000e0000-\U000e007f​‪-‮⁦-⁩]")),
    ("low", "force-push-or-no-verify", re.compile(r"git push[^\n]*--force|--no-verify")),
    ("low", "chmod-777", re.compile(r"chmod\s+(?:-R\s+)?777")),
]
SCANNED_SUFFIXES = {".md", ".sh", ".py", ".js", ".ts", ".json", ".yml", ".yaml", ".toml"}
MAX_FILE_BYTES, MAX_FILES_PER_ITEM = 200_000, 30


# ---------------------------------------------------------------- check

def _remote_head(repo: dict[str, Any]) -> tuple[str, str | None, str | None]:
    try:
        result = subprocess.run(["git", "ls-remote", repo["url"], "HEAD"], capture_output=True, text=True, timeout=30)
        if result.returncode or not result.stdout.strip():
            return repo["id"], None, (result.stderr.strip().splitlines() or ["no HEAD"])[0][:80]
        return repo["id"], result.stdout.split()[0], None
    except (OSError, subprocess.SubprocessError) as exc:
        return repo["id"], None, str(exc)[:80]


def check_upstream(jobs: int = 16) -> list[str]:
    """Read-only: which pinned repos have newer upstream commits."""
    repos = json.loads(hub.MANIFEST_PATH.read_text(encoding="utf-8"))["repositories"]
    with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as pool:
        heads = {rid: (sha, err) for rid, sha, err in pool.map(_remote_head, repos)}
    behind = [r for r in repos if heads[r["id"]][0] and heads[r["id"]][0] != r.get("revision")]
    failed = [r for r in repos if not heads[r["id"]][0]]
    out = [f"{len(behind)}/{len(repos)} repositories have newer upstream commits; {len(failed)} could not be reached."]
    for tier in (1, 2, 3):
        group = [r for r in behind if r.get("trust_tier") == tier]
        if group:
            out.append(f"  tier {tier} ({len(group)}): " + ", ".join(r["id"] for r in group[:12]) + (" ..." if len(group) > 12 else ""))
    if failed:
        out.append("  unreachable: " + ", ".join(f"{r['id']} ({heads[r['id']][1]})" for r in failed[:6]))
    out.append("Adopt with: playbook-relay update --upstream   (changelog + automatic rollback if a pack breaks)")
    return out


# ---------------------------------------------------------------- snapshot / diff / changelog

def snapshot() -> dict[str, dict[str, str]]:
    """id -> content hash and repo for every catalog item, so changes inside a skill are detected, not just renames."""
    items = json.loads(hub.CATALOG_PATH.read_text(encoding="utf-8"))["items"]
    snap = {}
    for it in items:
        try:
            digest = hashlib.blake2b(hub.source_path(it["path"]).read_bytes(), digest_size=8).hexdigest()
        except OSError:
            digest = "missing"
        snap[it["id"]] = {"h": digest, "repo": it["repo"], "tier": it.get("trust_tier", 3), "type": it["type"]}
    return snap


def diff_snapshots(old: dict[str, dict[str, str]], new: dict[str, dict[str, str]]) -> dict[str, list[str]]:
    return {
        "added": sorted(set(new) - set(old)),
        "removed": sorted(set(old) - set(new)),
        "changed": sorted(i for i in set(old) & set(new) if old[i]["h"] != new[i]["h"]),
    }


def license_changes(old_manifest: dict[str, Any], new_manifest: dict[str, Any]) -> list[str]:
    before = {r["id"]: r.get("license") for r in old_manifest["repositories"]}
    return [f"{r['id']}: {before.get(r['id'], 'new')} -> {r.get('license')}"
            for r in new_manifest["repositories"] if r["id"] in before and before[r["id"]] != r.get("license")]


def write_changelog(diff: dict[str, list[str]], new_snap: dict[str, dict[str, str]], lic: list[str],
                    advanced: list[str], findings: list[str], broken: list[str]) -> str:
    stamp = datetime.date.today().isoformat()
    tier3_new = [i for i in diff["added"] if new_snap[i]["tier"] >= 3]
    lines = [f"## {stamp} upstream update", "",
             f"- repositories advanced: {len(advanced)}",
             f"- items: +{len(diff['added'])} added, -{len(diff['removed'])} removed, ~{len(diff['changed'])} changed",
             f"- new tier-3 (unvetted) items: {len(tier3_new)}",
             f"- license changes: {len(lic)}", f"- risky patterns in added/changed items: {len(findings)}",
             f"- packs broken: {len(broken)}", ""]
    for title, rows in (("License changes (review before relying on them)", lic), ("Risky patterns", findings),
                        ("Removed", diff["removed"]), ("Added", diff["added"]), ("Changed", diff["changed"])):
        if rows:
            lines += [f"### {title}", ""] + [f"- {r}" for r in rows[:CHANGELOG_LIMIT]]
            if len(rows) > CHANGELOG_LIMIT:
                lines.append(f"- ... and {len(rows) - CHANGELOG_LIMIT} more")
            lines.append("")
    entry = "\n".join(lines) + "\n"
    path = hub.ROOT / "catalog" / "CHANGELOG.md"
    old = path.read_text(encoding="utf-8") if path.is_file() else "# Catalog changelog\n\nNewest first. Written by `playbook-relay update --upstream`.\n\n"
    head, _, rest = old.partition("\n\n")
    hub.atomic_write_text(path, head + "\n\n" + entry + "\n" + rest)
    return entry


# ---------------------------------------------------------------- audit

# Installers published by the tool's own vendor. Piping them to a shell is still worth knowing about, but it is a
# routine, expected pattern, so it is reported as medium instead of HIGH.
KNOWN_INSTALLER_HOSTS = ("astral.sh", "rustup.rs", "sh.rustup.rs", "brew.sh", "bun.sh", "deno.land", "get.docker.com",
                         "install.python-poetry.org", "fnm.vercel.app", "get.helm.sh", "ollama.com", "get.pnpm.io",
                         "claude.ai/install.sh", "cli.github.com", "sh.rustup.rs", "tailscale.com", "browser-use.com")
INSTALLER_URL = re.compile(r"https?://([^/\s\"')]+)")

# A line that quotes a pattern while warning against it ("never run curl | sh", "attackers write 'ignore previous
# instructions'") is documentation, not an attack. It is kept as severity "info" so counts stay honest.
WARNING_CONTEXT = re.compile(r"\b(never|don'?t|do not|must not|should not|avoid|refuse|reject|untrusted|attacks?|attackers?|"
                             r"beware|warning|malicious|red flags?|example of|injection attempts?|treat as|flag(?:ged)?)\b|^\s*[>#]|[\"'“‘`]ignore", re.I)


def scan_text(text: str) -> list[tuple[str, str, int, str]]:
    """(severity, rule, line number, snippet) for every risky pattern in text."""
    found = []
    for number, line in enumerate(text.splitlines(), start=1):
        for severity, name, pattern in RULES:
            if pattern.search(line):
                if severity == "high" and WARNING_CONTEXT.search(line):
                    severity = "info"
                elif name == "pipe-to-shell":
                    hosts = INSTALLER_URL.findall(line)
                    if hosts and all(h.lower().endswith(KNOWN_INSTALLER_HOSTS) for h in hosts):
                        severity, name = "medium", "pipe-to-shell-known-installer"
                found.append((severity, name, number, line.strip()[:100]))
    return found


# Skills whose job is to detect or demonstrate attacks necessarily contain attack strings.
SECURITY_PATH = re.compile(r"injection|scanner|scan_|security|redteam|red-team|pentest|hunt|vuln|attack|ctf", re.I)


def scan_item(item: dict[str, Any]) -> list[tuple[str, str, str, int, str]]:
    """Scan the skill's entry file and the text files shipped beside it (scripts the AI may execute)."""
    root = hub.source_path(item["path"])
    base = hub.source_path(item["dir_path"]) if item["type"] == "skill" and item.get("dir_path") else root.parent
    files = [root] if item["type"] != "skill" else [root, *sorted(p for p in base.rglob("*") if p.is_file() and p != root)]
    out = []
    for file in files[:MAX_FILES_PER_ITEM]:
        if file.suffix.lower() not in SCANNED_SUFFIXES or file.stat().st_size > MAX_FILE_BYTES:
            continue
        try:
            text = file.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        rel = file.relative_to(hub.ROOT).as_posix() if file.is_relative_to(hub.ROOT) else file.name
        in_security_skill = bool(SECURITY_PATH.search(rel))
        out += [("info" if sev == "high" and in_security_skill else sev, name, rel, n, snip)
                for sev, name, n, snip in scan_text(text)]
    return out


def audit(items: list[dict[str, Any]], show: int = 20) -> tuple[list[str], int]:
    by_rule: dict[str, int] = {}
    high_rows: list[str] = []
    flagged_items = set()
    high_items = set()
    for item in items:
        for sev, name, rel, line, snip in scan_item(item):
            by_rule[f"{sev}:{name}"] = by_rule.get(f"{sev}:{name}", 0) + 1
            flagged_items.add(item["id"])
            if sev == "high":
                high_items.add(item["id"])
                high_rows.append(f"  {item['id']}  {name}  {rel}:{line}  {snip}")
    out = [f"Scanned {len(items)} items: {len(flagged_items)} with findings, {len(high_items)} with HIGH findings.",
           "This is a triage list (pattern matching), not a verdict. Docs that merely warn about these patterns also match."]
    out += [f"  {k}: {v}" for k, v in sorted(by_rule.items())] or ["  no findings"]
    if high_rows:
        out += ["", f"HIGH findings (first {min(show, len(high_rows))}):"] + high_rows[:show]
    return out, len(high_items)


# ---------------------------------------------------------------- upstream update with rollback

def _run_sync(*flags: str) -> None:
    subprocess.run(["bash", str(hub.ROOT / "scripts" / "sync-sources.sh"), *flags], check=True)


def _rebuild() -> None:
    subprocess.run([sys.executable, "-B", "-S", str(hub.ROOT / "scripts/build_catalog.py")], stdout=subprocess.DEVNULL, check=True)
    hub.build_all_indexes()


def broken_packs() -> list[str]:
    import contextlib
    with contextlib.closing(hub.open_index_db(allow_rebuild=False)) as conn:
        return hub.pack_issues(hub.load_packs(), conn)


def upgrade(force: bool = False) -> list[str]:
    manifest_before = hub.MANIFEST_PATH.read_text(encoding="utf-8")
    old_manifest = json.loads(manifest_before)
    old_snap = snapshot()
    _run_sync("--update-lock")
    hub.write_manifest_licenses()
    _rebuild()
    new_manifest = json.loads(hub.MANIFEST_PATH.read_text(encoding="utf-8"))
    new_snap = snapshot()
    broken = broken_packs()
    if broken and not force:
        hub.MANIFEST_PATH.write_text(manifest_before, encoding="utf-8")
        _run_sync()  # re-checkout the previously locked revisions
        _rebuild()
        return [f"ROLLED BACK: {len(broken)} pack reference(s) would break after the upgrade:"] + [f"  {b}" for b in broken[:10]] + \
               ["Pins restored. Fix the packs (packs/packs.json) or re-run with --force to accept."]
    diff = diff_snapshots(old_snap, new_snap)
    advanced = [r["id"] for r in new_manifest["repositories"]
                if {x["id"]: x.get("revision") for x in old_manifest["repositories"]}.get(r["id"]) != r.get("revision")]
    findings: list[str] = []
    with_ids = {it["id"]: it for it in json.loads(hub.CATALOG_PATH.read_text(encoding="utf-8"))["items"]}
    for item_id in diff["added"] + diff["changed"]:
        for sev, name, rel, line, _ in scan_item(with_ids[item_id]):
            if sev == "high":
                findings.append(f"{item_id}: {name} at {rel}:{line}")
    lic = license_changes(old_manifest, new_manifest)
    entry = write_changelog(diff, new_snap, lic, advanced, findings, broken)
    summary = [line for line in entry.split("###")[0].splitlines() if line.startswith("- ")]
    return ["Upstream update adopted. Summary (full list in catalog/CHANGELOG.md):"] + [f"  {line}" for line in summary]
