#!/usr/bin/env python3
"""Optional private overlay for PlaybookRelay (the open-core boundary).

The public repository ships the engine. Everything that encodes a maintainer's own curation lives in a separate
private directory, by default `<repo>/private/` (git-ignored here), or any path in PLAYBOOK_RELAY_PRIVATE.
Set PLAYBOOK_RELAY_PRIVATE=off to ignore it (public builds, tests).

Overlay layout (every file is optional):
  ranking.py            optional plugin: hooks factor(), on_catalog_build(), learn_adjust() (see the functions below)
  tuning.json           free-form data for your plugin; "synonyms" ({phrase: [words]}) is read here
  packs.json            extra or replacement curated packs, same schema as packs/packs.json
  golden_queries.json   full retrieval evaluation set used by `playbook-relay eval`
  skills/<name>/SKILL.md  additional hand-written skills, indexed locally only (never written to catalog.json)
"""

from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent

def env(name: str, legacy: str | None = None) -> str | None:
    """Environment variable lookup that still honours the pre-rename HUB_* spelling."""
    return os.environ.get(name) or (os.environ.get(legacy) if legacy else None)


def private_dir() -> Path | None:
    raw = os.environ.get("PLAYBOOK_RELAY_PRIVATE")
    if raw and raw.lower() in ("off", "0", "false", "none"):
        return None
    path = Path(raw).expanduser() if raw else ROOT / "private"
    return path if path.is_dir() else None


def read_json(name: str) -> Any:
    base = private_dir()
    if base is None or not (base / name).is_file():
        return None
    try:
        return json.loads((base / name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def ranking_plugin() -> Any:
    """The optional private ranking module (private/ranking.py), or None. Reloaded when the file changes."""
    base = private_dir()
    path = base / "ranking.py" if base else None
    if path is None or not path.is_file():
        return None
    key = (str(path), path.stat().st_mtime_ns)
    if _plugin_cache.get("key") != key:
        module = None
        try:
            spec = importlib.util.spec_from_file_location("playbook_relay_private_ranking", path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)  # type: ignore[union-attr]
        except Exception:  # a broken private plugin must never break public search
            module = None
        _plugin_cache.update(key=key, module=module)
    return _plugin_cache["module"]


_plugin_cache: dict[str, Any] = {}


def rank_factor(item: dict[str, Any], tokens: list[str], raw_query: str) -> float:
    plugin = ranking_plugin()
    if plugin is None or not hasattr(plugin, "factor"):
        return 1.0
    try:
        return float(plugin.factor(item, tokens, raw_query))
    except Exception:
        return 1.0


def rerank_with_feedback(scored: list[Any], raw_query: str, events: list[dict[str, Any]]) -> list[Any] | None:
    """Private feedback-aware re-ranking, or None to let the public default run."""
    plugin = ranking_plugin()
    if plugin is None or not hasattr(plugin, "learn_adjust"):
        return None
    try:
        return plugin.learn_adjust(scored, raw_query, events)
    except Exception:
        return None


def on_catalog_build(items: list[dict[str, Any]], root: Path) -> None:
    plugin = ranking_plugin()
    if plugin is not None and hasattr(plugin, "on_catalog_build"):
        try:
            plugin.on_catalog_build(items, root)
        except Exception:
            pass


def reset() -> None:
    _plugin_cache.clear()


def synonyms() -> dict[str, list[str]]:
    """Extra query synonyms from tuning.json under "synonyms": {"phrase": ["word", ...]}. Appended to the public table."""
    from_file = (read_json("tuning.json") or {}).get("synonyms", {})
    return {k: list(v) for k, v in from_file.items() if isinstance(k, str) and isinstance(v, list)} if isinstance(from_file, dict) else {}


def extra_packs() -> dict[str, Any]:
    data = read_json("packs.json")
    return data.get("packs", {}) if isinstance(data, dict) else {}


def skills_dir() -> Path | None:
    """Private skills are indexed only when the overlay lives inside the repository (paths must stay repo-relative)."""
    base = private_dir()
    if base is None or not (base / "skills").is_dir() or not base.resolve().is_relative_to(ROOT.resolve()):
        return None
    return base / "skills"


def inputs_newer_than(reference_mtime_ns: int) -> bool:
    """True when a private skill or the tuning file changed after the index was built."""
    base = private_dir()
    if base is None:
        return False
    paths = [*base.glob("skills/*/SKILL.md"), base / "packs.json", base / "tuning.json"]
    return any(p.is_file() and p.stat().st_mtime_ns > reference_mtime_ns for p in paths)
