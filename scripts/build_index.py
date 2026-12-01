#!/usr/bin/env python3
"""Build fast AI-readable INDEX_MAP.md, index_map.json, and SQLite FTS5 + TF-IDF sparse vector index (hub_index.db)."""

from __future__ import annotations

import fcntl
import json
import os
import math
import re
import sqlite3
import tempfile
from collections import Counter, defaultdict
from contextlib import contextmanager, closing
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
CATALOG_PATH = ROOT / "catalog" / "catalog.json"
PACKS_PATH = ROOT / "packs" / "packs.json"
INDEX_DB_PATH = ROOT / "catalog" / "hub_index.db"
INDEX_MAP_MD_PATH = ROOT / "catalog" / "INDEX_MAP.md"
INDEX_MAP_JSON_PATH = ROOT / "catalog" / "index_map.json"


@contextmanager
def private_file_lock(path: Path):
    """Serialize cooperating writers without accepting a symlink as the lock."""
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def atomic_write_text(path: Path, data: str) -> None:
    path = Path(os.path.realpath(path))  # a symlinked file (dotfiles repo) keeps its link; the target is updated
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(data)
            stream.close()
            os.chmod(temporary, path.stat().st_mode & 0o777 if path.exists() else 0o644)
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def tokenize_vector_terms(text: str, include_char_ngrams: bool = True) -> list[str]:
    """Produce word and optional subword character-3gram terms for TF-IDF cosine vector matching."""
    low = text.lower()
    words = re.findall(r"[a-z0-9]{2,}", low)
    terms: list[str] = []
    for w in words:
        terms.append(f"w:{w}")
        if include_char_ngrams and len(w) >= 4:
            for i in range(len(w) - 2):
                terms.append(f"c:{w[i:i+3]}")
    return terms


def build_index_map(catalog: dict[str, Any], packs: dict[str, Any], directory: Path) -> None:
    """Create ultra-compact AI-friendly INDEX_MAP.md (~15 KB) and index_map.json."""
    stats = catalog["stats"]
    items = catalog["items"]
    domains = catalog["domains"]

    by_domain_top: dict[str, dict[str, list[dict[str, Any]]]] = defaultdict(lambda: {"skills": [], "agents": []})
    for it in items:
        if it["trust_tier"] > 2:
            continue
        dom = it["domain"]
        if it["type"] == "skill" and len(by_domain_top[dom]["skills"]) < 6:
            by_domain_top[dom]["skills"].append(it)
        elif it["type"] == "agent" and len(by_domain_top[dom]["agents"]) < 3:
            by_domain_top[dom]["agents"].append(it)

    lines = [
        "# AI Quick-Read Index Map — PlaybookRelay",
        "",
        f"> Read this compact map instead of the full 10 MB `catalog.json`. "
        f"Total indexed: **{stats['total_items']:,}** items (**{stats['skills']:,}** skills, "
        f"**{stats['agents']:,}** agents, **{stats['commands']:,}** commands, **{stats.get('rules', 0):,}** rules) "
        f"across **{stats['repositories']}** repos.",
        "",
        "## Fast Retrieval Commands (Backed by SQLite FTS5 + Vector Cosine Index)",
        "- `playbook-relay recommend \"<task in English or Vietnamese>\" --toon`  *(~55-65% fewer tokens than JSON)*",
        "- `playbook-relay recommend \"<task in English or Vietnamese>\" --json`",
        "- `playbook-relay search \"<keyword>\" [--type skill|agent|command|rule] [--domain <key>] --toon`",
        "- `playbook-relay show <id-or-slug> --outline`  *(headers + line ranges only, minimal tokens)*",
        "- `playbook-relay show <id-or-slug> --lines 1:120`  *(or `--full`)*",
        "- `playbook-relay budget`  *(audit startup & active skill token footprint)*",
        "",
        f"## {len(packs)} Problem-Solver Packs (`playbook-relay activate <pack1,pack2> --target all`)",
        "",
        "| Pack Key | Items | Purpose |",
        "| :--- | ---: | :--- |",
    ]
    for pk, pv in packs.items():
        lines.append(f"| `{pk}` | {len(pv['items'])} | {pv['name']} |")

    lines.extend(["", f"## {len(domains)} Domains & Flagship Skills/Agents", ""])
    map_json: dict[str, Any] = {
        "stats": stats,
        "packs": {pk: {"name": pv["name"], "count": len(pv["items"])} for pk, pv in packs.items()},
        "domains": {},
    }

    for dom_key, dom_label in domains.items():
        count = stats["by_domain"].get(dom_key, 0)
        top_s = by_domain_top[dom_key]["skills"]
        top_a = by_domain_top[dom_key]["agents"]
        lines.append(f"### `{dom_key}` — {dom_label} ({count} items)")
        if top_s:
            lines.append("- **Top Skills**: " + ", ".join(f"`{x['id']}` (`{x['path']}`)" for x in top_s))
        if top_a:
            lines.append("- **Top Agents**: " + ", ".join(f"`{x['id']}` (`{x['path']}`)" for x in top_a))
        lines.append("")

        map_json["domains"][dom_key] = {
            "label": dom_label,
            "count": count,
            "top_skills": [{"id": x["id"], "path": x["path"], "stars": x["stars"]} for x in top_s],
            "top_agents": [{"id": x["id"], "path": x["path"], "stars": x["stars"]} for x in top_a],
        }

    (directory / INDEX_MAP_MD_PATH.name).write_text("\n".join(lines), encoding="utf-8")
    (directory / INDEX_MAP_JSON_PATH.name).write_text(json.dumps(map_json, indent=2, ensure_ascii=False), encoding="utf-8")


def _populate_sqlite_index(conn: sqlite3.Connection, catalog: dict[str, Any]) -> None:
    items = catalog["items"]
    conn.execute("PRAGMA journal_mode=OFF")
    conn.execute("PRAGMA synchronous=OFF")
    conn.execute("PRAGMA temp_store=MEMORY")

    conn.executescript(
        """
        CREATE TABLE meta (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );

        CREATE TABLE items (
            rowid_id INTEGER PRIMARY KEY,
            id TEXT UNIQUE NOT NULL,
            type TEXT NOT NULL,
            name TEXT NOT NULL,
            slug TEXT NOT NULL,
            description TEXT NOT NULL,
            domain TEXT NOT NULL,
            repo TEXT NOT NULL,
            group_name TEXT NOT NULL,
            authority TEXT NOT NULL,
            trust_tier INTEGER NOT NULL,
            stars INTEGER NOT NULL,
            path TEXT NOT NULL,
            dir_path TEXT NOT NULL,
            tools_json TEXT NOT NULL
        );

        CREATE INDEX idx_items_slug ON items(slug);
        CREATE INDEX idx_items_type_domain ON items(type, domain);

        CREATE VIRTUAL TABLE items_fts USING fts5(
            slug,
            name,
            description,
            domain,
            repo,
            content='items',
            content_rowid='rowid_id',
            tokenize='porter unicode61'
        );

        CREATE TABLE term_idf (
            term TEXT PRIMARY KEY,
            idf REAL NOT NULL
        );

        CREATE TABLE vector_postings (
            term TEXT NOT NULL,
            item_rowid INTEGER NOT NULL,
            weight REAL NOT NULL,
            PRIMARY KEY (term, item_rowid)
        ) WITHOUT ROWID;

        CREATE TABLE dense_vectors (
            item_rowid INTEGER PRIMARY KEY,
            model TEXT NOT NULL,
            dims INTEGER NOT NULL,
            vector_blob BLOB NOT NULL
        );
        """
    )

    n_docs = len(items)
    doc_freq: Counter[str] = Counter()
    doc_term_counts: list[Counter[str]] = []

    item_rows = []
    for idx, it in enumerate(items, start=1):
        tools_json = json.dumps(it.get("tools", []), ensure_ascii=False)
        item_rows.append((
            idx,
            it["id"],
            it["type"],
            it["name"],
            it["slug"],
            it["description"],
            it["domain"],
            it["repo"],
            it.get("group", ""),
            it.get("authority", ""),
            int(it.get("trust_tier", 3)),
            int(it.get("stars", 0)),
            it["path"],
            it.get("dir_path", ""),
            tools_json,
        ))

        # Weight slug/name higher; index char 3-grams on identity/domain metadata + full words on description
        meta_text = f"{it['slug']} {it['slug']} {it['name']} {it['domain']} {it['repo']}"
        tf = Counter(tokenize_vector_terms(meta_text, include_char_ngrams=True))
        tf.update(tokenize_vector_terms(it["description"], include_char_ngrams=False))
        doc_term_counts.append(tf)
        for t in tf:
            doc_freq[t] += 1

    conn.executemany(
        "INSERT INTO items VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        item_rows,
    )
    conn.execute("INSERT INTO items_fts(items_fts) VALUES('rebuild')")

    # Compute smoothed IDF and L2-normalized sparse TF-IDF vectors
    idf_map: dict[str, float] = {}
    idf_rows = []
    for term, df in doc_freq.items():
        # Drop ultra-rare single-occurrence char 3-grams to keep DB super compact & fast
        if term.startswith("c:") and df < 2:
            continue
        idf = math.log((n_docs + 1.0) / (df + 1.0)) + 1.0
        idf_map[term] = idf
        idf_rows.append((term, idf))

    conn.executemany("INSERT INTO term_idf VALUES (?,?)", idf_rows)

    posting_rows: list[tuple[str, int, float]] = []
    for idx, tf in enumerate(doc_term_counts, start=1):
        weights: dict[str, float] = {}
        sq_sum = 0.0
        for term, cnt in tf.items():
            idf = idf_map.get(term)
            if idf is None:
                continue
            w = (1.0 + math.log(cnt)) * idf
            if term.startswith("c:"):
                w *= 0.45
            weights[term] = w
            sq_sum += w * w
        if sq_sum <= 0.0:
            continue
        norm = math.sqrt(sq_sum)
        for term, w in weights.items():
            posting_rows.append((term, idx, w / norm))

    conn.executemany("INSERT INTO vector_postings VALUES (?,?,?)", posting_rows)
    manifest_path = ROOT / "sources-manifest.json"
    repo_stars: dict[str, int] = {}
    if manifest_path.is_file():
        mdata = json.loads(manifest_path.read_text(encoding="utf-8"))
        repo_stars = {r["id"]: int(r.get("stars", 0)) for r in mdata.get("repositories", [])}
    conn.execute("INSERT INTO meta VALUES ('stats_json', ?)", (json.dumps(catalog["stats"]),))
    conn.execute("INSERT INTO meta VALUES ('domains_json', ?)", (json.dumps(catalog["domains"]),))
    conn.execute("INSERT INTO meta VALUES ('repo_stars_json', ?)", (json.dumps(repo_stars),))
    conn.execute("ANALYZE")
    conn.commit()


def _with_private_items(catalog: dict[str, Any]) -> dict[str, Any]:
    import relay_private
    from build_catalog import LOCAL_REPO, collect_local_skills

    directory = relay_private.skills_dir()
    extra = collect_local_skills(directory, {i["id"] for i in catalog["items"]}) if directory else []
    if not extra:
        return catalog
    stats = json.loads(json.dumps(catalog["stats"]))
    stats["total_items"] += len(extra)
    stats["skills"] += len(extra)
    for item in extra:
        stats["by_domain"][item["domain"]] = stats["by_domain"].get(item["domain"], 0) + 1
    repo = stats["by_repo"].setdefault(LOCAL_REPO, {"skills": 0, "agents": 0, "commands": 0, "rules": 0})
    repo["skills"] += len(extra)
    return {**catalog, "items": catalog["items"] + extra, "stats": stats}


def build_all_indexes(
    catalog: dict[str, Any] | None = None, manifest: dict[str, Any] | None = None,
) -> dict[str, Any]:
    directory = CATALOG_PATH.parent
    directory.mkdir(parents=True, exist_ok=True)
    with private_file_lock(directory / ".hub-index.lock"), tempfile.TemporaryDirectory(
        prefix=".hub-index-", dir=directory,
    ) as stage:
        staged = Path(stage)
        all_outputs = catalog is not None
        if not all_outputs:
            catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
        # Tracked outputs (INDEX_MAP, catalog docs) are built from public data only; the local search database
        # additionally includes the maintainer's private skills so they stay searchable without ever being published.
        packs = json.loads(PACKS_PATH.read_text(encoding="utf-8"))["packs"]
        build_index_map(catalog, packs, staged)
        database = staged / INDEX_DB_PATH.name
        with closing(sqlite3.connect(str(database))) as conn:
            _populate_sqlite_index(conn, _with_private_items(catalog))

        outputs = [INDEX_MAP_MD_PATH, INDEX_MAP_JSON_PATH]
        if all_outputs:
            from build_catalog import write_markdown_catalogs

            if manifest is None:
                manifest = json.loads((ROOT / "sources-manifest.json").read_text(encoding="utf-8"))
            write_markdown_catalogs(manifest, catalog, staged)
            (staged / CATALOG_PATH.name).write_text(json.dumps(catalog, indent=2, ensure_ascii=False), encoding="utf-8")
            outputs.extend([directory / "CATALOG.md", directory / "AGENTS.md", CATALOG_PATH])
        # Readers see the old database until the new catalog and maps are ready.
        database.touch()
        outputs.append(INDEX_DB_PATH)
        for path in outputs:
            (staged / path.name).replace(path)
        return {
            "index_map_md_bytes": INDEX_MAP_MD_PATH.stat().st_size,
            "index_map_json_bytes": INDEX_MAP_JSON_PATH.stat().st_size,
            "hub_index_db_bytes": INDEX_DB_PATH.stat().st_size,
        }


if __name__ == "__main__":
    info = build_all_indexes()
    print(json.dumps(info, indent=2))
