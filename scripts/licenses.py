#!/usr/bin/env python3
"""Best-effort license detection for the upstream checkouts listed in sources-manifest.json.

Detection is keyword based, so treat the result as a pointer to the real LICENSE file, not legal advice.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

LICENSE_FILES = ("LICENSE", "LICENSE.md", "LICENSE.txt", "LICENCE", "LICENCE.md", "COPYING", "COPYING.md", "UNLICENSE")
PERMISSIVE = {"MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "ISC", "Unlicense", "CC0-1.0", "0BSD"}
COPYLEFT = {"GPL-2.0", "GPL-3.0", "AGPL-3.0", "LGPL-2.1", "LGPL-3.0", "MPL-2.0", "CC-BY-SA", "CC-BY-NC"}


def classify(text: str) -> str:
    t = " ".join(text[:6000].lower().split())
    if "gnu affero general public license" in t:
        return "AGPL-3.0"
    if "gnu lesser general public license" in t:
        return "LGPL-3.0" if "version 3" in t else "LGPL-2.1"
    if "gnu general public license" in t:
        return "GPL-2.0" if "version 2" in t and "version 3" not in t else "GPL-3.0"
    if "mozilla public license" in t:
        return "MPL-2.0"
    if "apache license" in t and "version 2.0" in t:
        return "Apache-2.0"
    if "creative commons" in t:
        if "cc0" in t or "public domain dedication" in t:
            return "CC0-1.0"
        if "noncommercial" in t:
            return "CC-BY-NC"
        return "CC-BY-SA" if "sharealike" in t else "CC-BY"
    if "this is free and unencumbered software" in t:
        return "Unlicense"
    if "redistribution and use in source and binary forms" in t:
        return "BSD-3-Clause" if "neither the name" in t or "may be used to endorse" in t else "BSD-2-Clause"
    if "permission is hereby granted, free of charge" in t:
        return "MIT"
    if "permission to use, copy, modify, and/or distribute" in t:
        return "ISC"
    return "custom"


def _license_from_git(repo_dir: Path) -> str | None:
    """Sparse checkouts omit root files; read the license blob straight from the locked commit."""
    try:
        listing = subprocess.run(["git", "-C", str(repo_dir), "ls-tree", "--name-only", "HEAD"],
                                 capture_output=True, text=True, timeout=20)
        names = [n for n in listing.stdout.splitlines() if n in LICENSE_FILES]
        if not names:
            return None
        blob = subprocess.run(["git", "-C", str(repo_dir), "show", f"HEAD:{names[0]}"],
                              capture_output=True, text=True, timeout=60)
        return classify(blob.stdout) if blob.returncode == 0 and blob.stdout else None
    except (OSError, subprocess.SubprocessError):
        return None


def detect_license(repo_dir: Path) -> str:
    for name in LICENSE_FILES:
        path = repo_dir / name
        if path.is_file():
            return classify(path.read_text(encoding="utf-8", errors="ignore"))
    from_git = _license_from_git(repo_dir)
    if from_git:
        return from_git
    package = repo_dir / "package.json"
    if package.is_file():
        try:
            value = json.loads(package.read_text(encoding="utf-8")).get("license")
        except (ValueError, OSError):
            value = None
        if isinstance(value, str) and value.strip():
            return value.strip()
    return "none"  # no license file at the repository root (may still have per-skill licenses)


def detect_all(manifest: dict[str, Any], root: Path) -> dict[str, str]:
    result = {}
    for repo in manifest["repositories"]:
        directory = root / repo["local_path"]
        result[repo["id"]] = detect_license(directory) if directory.is_dir() else "unknown"
    return result


def risk(license_id: str) -> str:
    """ok = permissive, review = copyleft/custom/CC, missing = no license found (all rights reserved by default)."""
    if license_id in PERMISSIVE:
        return "ok"
    if license_id in ("none", "unknown"):
        return "missing"
    return "review"
