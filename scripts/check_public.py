#!/usr/bin/env python3
"""Leak scan for the public repository. Exit code 1 on any hit.

Usage:
  python3 scripts/check_public.py              scan everything git would publish from the working tree
  python3 scripts/check_public.py --rev SHA    scan the tree of one commit (used by the pre-push hook)

Compared against the private overlay (private/ or PLAYBOOK_RELAY_PRIVATE):
  - paths under private/ must never be tracked,
  - names of private skills,
  - distinctive identifiers and numbers defined in the private plugin (private/ranking.py, private/tuning.json),
  - the overlay's own code files must not appear anywhere.
Pack names are generic words and are not treated as secret; pack contents live in private/packs.json.
"""

from __future__ import annotations

import ast
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Callable, Iterable

ROOT = Path(__file__).resolve().parent.parent
SKIP_SUFFIXES = {".db"}
SKIP_FILES = {"catalog/catalog.json"}  # scanned by id below; too large and noisy for word matching
HOOK_NAMES = {"factor", "on_catalog_build", "learn_adjust"}
TUNING_WORDS = re.compile(r"penalt|boost|demot|multipl|hạ điểm|cộng|×", re.I)
# An email address in a published file is almost always an accident (a model echoing the user's address into a saved
# answer, a log line). Only the maintainer's published contact and reserved example domains are allowed.
EMAIL = re.compile(r"(?<![\\\w.%+-])[A-Za-z0-9][A-Za-z0-9._%+-]*@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,})\b")
ALLOWED_EMAILS = {"nguyenvan.tbqn@gmail.com"}
ALLOWED_EMAIL_DOMAINS = {"example.com", "example.org", "example.net", "example.invalid", "users.noreply.github.com", "anthropic.com"}


def git(*args: str) -> str:
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True, check=True).stdout


def working_tree_files() -> tuple[list[str], Callable[[str], str]]:
    names = [f for f in git("ls-files", "--cached", "--others", "--exclude-standard").splitlines() if (ROOT / f).is_file()]
    return names, lambda rel: (ROOT / rel).read_text(encoding="utf-8")


def commit_files(rev: str) -> tuple[list[str], Callable[[str], str]]:
    return git("ls-tree", "-r", "--name-only", rev).splitlines(), lambda rel: git("show", f"{rev}:{rel}")


def distinctive(name: str) -> bool:
    """Constant-like or snake_case names are specific enough to search for; plain words ('assess') are not."""
    return len(name) >= 8 and ("_" in name or name.isupper())


def private_terms() -> tuple[set[str], set[str], set[str]]:
    """(private skill names, private identifiers, tuned numbers)"""
    private = ROOT / "private"
    names: set[str] = set()
    identifiers: set[str] = set()
    numbers: set[str] = set()
    if (private / "skills").is_dir():
        names |= {p.name for p in (private / "skills").iterdir() if p.is_dir()}
    plugin = private / "ranking.py"
    if plugin.is_file():
        for node in ast.parse(plugin.read_text(encoding="utf-8")).body:
            found: list[str] = []
            if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                found = [node.name]
            elif isinstance(node, ast.Assign):
                found = [t.id for t in node.targets if isinstance(t, ast.Name)]
            identifiers |= {n for n in found if n not in HOOK_NAMES and distinctive(n)}
    if (private / "tuning.json").is_file():
        def walk(value):
            if isinstance(value, dict):
                for v in value.values():
                    yield from walk(v)
            elif isinstance(value, (int, float)) and not isinstance(value, bool) and float(value) not in (0.0, 1.0):
                yield str(value)
        tuning = json.loads((private / "tuning.json").read_text(encoding="utf-8"))
        numbers |= set(walk({k: v for k, v in tuning.items() if k != "synonyms"}))
        # key names of the tuning file are also private (they describe the method)
        identifiers |= {k for k in tuning if k != "synonyms" and distinctive(k)}
        identifiers |= {k for key, v in tuning.items() if key != "synonyms" and isinstance(v, dict) for k in v if distinctive(k)}
    return names, identifiers, numbers


def scan(files: Iterable[str], read: Callable[[str], str]) -> list[str]:
    names, identifiers, numbers = private_terms()
    hits: list[str] = []
    all_files = list(files)
    for rel in all_files:
        if rel.startswith("private/") or rel == "private":
            hits.append(f"{rel}: private overlay file is tracked")
    for rel in all_files:
        if Path(rel).suffix in SKIP_SUFFIXES or rel in SKIP_FILES or rel.startswith("private/"):
            continue
        try:
            text = read(rel)
        except (UnicodeDecodeError, OSError, subprocess.CalledProcessError):
            continue
        for name in names:
            if re.search(r"(?<![\w-])" + re.escape(name) + r"(?![\w-])", text):
                hits.append(f"{rel}: private skill name '{name}'")
        for ident in identifiers:
            if re.search(r"(?<!\w)" + re.escape(ident) + r"(?!\w)", text):
                hits.append(f"{rel}: private identifier '{ident}'")
        for match in EMAIL.finditer(text):
            domain = match.group(1).lower()
            if match.group(0).lower() not in ALLOWED_EMAILS and not any(domain == d or domain.endswith("." + d) for d in ALLOWED_EMAIL_DOMAINS):
                hits.append(f"{rel}: email address '{match.group(0)}'")
        for line in text.splitlines():
            if TUNING_WORDS.search(line) and "hybrid_boost" not in line:  # hybrid_boost = original BM25 blend
                for number in numbers:
                    if re.search(r"(?<![\d.])" + re.escape(number) + r"(?![\d])", line):
                        hits.append(f"{rel}: tuned value {number} on a ranking line")
    if "catalog/catalog.json" in all_files and names:
        try:
            blob = read("catalog/catalog.json")
            hits += [f"catalog/catalog.json: private id for '{n}'" for n in names if f"hub/token-suite/{n}" in blob]
        except (OSError, subprocess.CalledProcessError):
            pass
    return sorted(set(hits))


def main(argv: list[str]) -> int:
    names, identifiers, numbers = private_terms()
    if not (ROOT / "private").is_dir():
        print("No private overlay found; only path checks apply.")
    if len(argv) >= 3 and argv[1] == "--rev":
        files, read = commit_files(argv[2])
        label = f"commit {argv[2][:10]}"
    else:
        files, read = working_tree_files()
        label = "working tree"
    hits = scan(files, read)
    if hits:
        print(f"LEAK CHECK FAILED ({label}):")
        print("\n".join(f"  {h}" for h in hits))
        return 1
    print(f"Leak check passed ({label}: {len(names)} private names, {len(identifiers)} identifiers, {len(numbers)} values compared).")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
