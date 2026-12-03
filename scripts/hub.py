#!/usr/bin/env python3
"""PlaybookRelay CLI: search, plan, sync and install skills & agents for Claude Code, Codex, Gemini, Cursor, Copilot and more."""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import math
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))
import relay_private
from build_index import INDEX_DB_PATH, atomic_write_text, build_all_indexes, private_file_lock, tokenize_vector_terms

ROOT = Path(__file__).resolve().parent.parent
CATALOG_PATH = ROOT / "catalog" / "catalog.json"
PACKS_PATH = ROOT / "packs" / "packs.json"
MANIFEST_PATH = ROOT / "sources-manifest.json"
ROUTER_ID = "skill:hub/token-suite/playbook-relay-router"

# Bilingual Vietnamese + English keyword expansion for `recommend`
VI_EN_SYNONYMS: dict[str, list[str]] = {
    "bảo mật": ["security", "audit", "vulnerability", "hardening", "owasp", "guard"],
    "lỗ hổng": ["vulnerability", "security", "audit", "cve"],
    "giao diện": ["frontend", "ui", "ux", "design", "react", "css", "tailwind"],
    "thiết kế": ["design", "frontend", "ui", "taste", "figma"],
    "di động": ["mobile", "expo", "react-native", "ios", "android"],
    "video": ["remotion", "video", "animation", "captions"],
    "triển khai": ["deploy", "cloud", "docker", "kubernetes", "cicd", "vercel"],
    "đám mây": ["cloud", "gcp", "gcloud", "aws", "cloud-run"],
    "cơ sở dữ liệu": ["database", "postgres", "supabase", "sql", "firestore"],
    "thanh toán": ["stripe", "payment", "billing", "checkout"],
    "kiểm thử": ["test", "tdd", "qa", "testing", "webapp-testing"],
    "gỡ lỗi": ["debug", "debugging", "error", "troubleshooting"],
    "lập kế hoạch": ["plan", "planning", "brainstorming", "spec", "architecture"],
    "tài liệu": ["pdf", "docx", "docs", "doc-coauthoring", "documentation"],
    "bảng tính": ["xlsx", "sheets", "spreadsheet", "gws-sheets"],
    "thuyết trình": ["pptx", "slides", "gws-slides"],
    "tiếp thị": ["marketing", "seo", "campaign", "growth", "copywriting"],
    "bán hàng": ["sales", "crm", "account", "deal"],
    "tài chính": ["finance", "accounting", "audit", "invoice"],
    "pháp lý": ["legal", "compliance", "contract"],
    "hỗ trợ": ["support", "customer", "triage"],
    "tối ưu": ["optimize", "performance", "benchmark", "caveman", "cache", "latency"],
    "tốc độ": ["performance", "speed", "optimize", "latency", "benchmark", "cache"],
    "tăng tốc": ["performance", "optimize", "cache", "speed", "latency"],
    "hiệu năng": ["performance", "optimize", "profiling", "benchmark", "memory"],
    "làm game": ["game", "unity", "godot", "unreal", "threejs", "phaser", "shader"],
    "trò chơi": ["game", "unity", "godot", "unreal", "phaser"],
    "ứng dụng": ["app", "mobile", "flutter", "expo", "react", "ios", "android"],
    "phần mềm": ["software", "architecture", "backend", "api", "docker", "database"],
    "lập trình": ["coding", "engineering", "typescript", "python", "rust", "golang"],
    "xác thực": ["auth", "better-auth", "oauth", "security"],
    "tìm kiếm": ["search", "firecrawl", "context7", "find-docs", "research", "crawl"],
    "tìm nguồn": ["research", "firecrawl", "context7", "find-docs", "scrape", "crawl", "source"],
    "cào dữ liệu": ["scrape", "crawl", "firecrawl", "browser-use"],
    "thu thập": ["scrape", "crawl", "firecrawl", "browser-use", "ingestion"],
    "nghiên cứu": ["research", "deep-research", "autoresearch", "synthesist", "literature"],
    "tìm công nghệ": ["context7", "find-docs", "architecture", "research", "trade-study"],
    "công nghệ": ["context7", "find-docs", "architecture", "tech", "framework"],
    "nâng cấp": ["upgrade", "migrate", "migration", "modernize", "deprecation", "uplift"],
    "chuyển đổi": ["migrate", "migration", "transform", "upgrade", "modernize"],
    "hiện đại hóa": ["modernize", "uplift", "migration", "refactor", "upgrade"],
    "phát triển hệ thống": ["system-design", "architecture", "distributed", "scalable", "temporal", "terraform"],
    "kiến trúc": ["architecture", "system-design", "domain-modeling", "architect"],
    "hệ thống": ["system-design", "architecture", "distributed", "infrastructure", "terraform", "temporal"],
    "mở rộng": ["scale", "scalable", "distributed", "durable", "load", "microservices"],
    "khoa học": ["scientific", "literature-review", "biopython", "statistical", "rdkit", "research"],
    "tài chính định lượng": ["quant", "quantitative", "backtest", "ml4t", "greeks", "alpha"],
    "giao dịch": ["trading", "backtest", "quant", "ml4t"],
    "nhúng": ["embedded", "stm32", "esp32", "rtos", "isr", "firmware", "gpio"],
    "vi điều khiển": ["stm32", "esp32", "embedded", "rtos", "firmware"],
    "phần cứng": ["embedded", "esp32", "stm32", "hardware", "gpio"],
    "giám sát": ["grafana", "prometheus", "loki", "observability", "monitoring", "alerting"],
    "chịu tải": ["k6", "load", "benchmark", "performance"],
    "tác nhân": ["agent", "subagent", "multi-agent", "orchestrator"],
    "tối ưu token": ["token", "compress", "caveman", "rtk", "context", "compact", "toon", "budget", "cache", "headroom"],
    "tiết kiệm token": ["token", "compress", "caveman", "rtk", "context", "compact", "toon", "token-saver", "headroom"],
    "token": ["token", "tiktoken", "toon", "llmlingua", "ccusage", "tokscale", "tokencost", "caveman", "rtk", "token-optimizer", "omniroute"],
    "ngữ cảnh": ["context", "memory", "compaction", "claude-mem", "context-mode", "qmd", "context-engineering"],
    "nén": ["compress", "compression", "llmlingua", "rtk", "repomix", "caveman", "compact", "sqz", "tokenfold"],
    "bộ nhớ": ["memory", "claude-mem", "context", "persist", "graphify", "qmd"],
    "chi phí": ["cost", "token", "ccusage", "tokscale", "tokencost", "budget", "omniroute"],
    "hạn mức": ["quota", "rate-limit", "omniroute", "token-optimizer", "budget"],
    "kiểm tra hệ thống": ["sre", "trivy", "checkov", "doctor", "monitoring", "audit", "health"],
    "kiểm tra chức năng": ["qa-functional-testing", "e2e", "playwright", "schemathesis", "api-testing", "smoke", "regression"],
    "chức năng": ["functional", "qa-functional-testing", "e2e", "api-testing", "playwright", "cypress"],
    "kiểm tra code": ["code-review", "sonarqube", "semgrep", "coderabbit", "review", "lint"],
    "review": ["code-review", "pr-review", "coderabbit", "sonarqube", "code-review-gate", "reviewer"],
    "rà soát": ["audit", "review", "code-review", "security-audit", "checkov", "trivy"],
    "quét bảo mật": ["trivy", "gitleaks", "semgrep", "checkov", "security-audit", "cve", "secret"],
    "kiểm tra": ["check", "verify", "audit", "review", "test", "qa", "doctor", "sonar", "semgrep"],
    "sự cố": ["incident", "postmortem", "sre", "debugging", "alerting", "troubleshooting"],
    "chỉnh lại prompt": ["auto-prompt-refiner", "prompt-improver", "enhance-prompt", "prompt-optimizer", "improve_prompt"],
    "chỉnh prompt": ["auto-prompt-refiner", "prompt-improver", "enhance-prompt", "prompt-optimizer", "improve_prompt"],
    "cải thiện prompt": ["auto-prompt-refiner", "prompt-improver", "enhance-prompt", "prompt-optimizer"],
    "mở rộng prompt": ["auto-prompt-refiner", "enhance-prompt", "specify", "clarify"],
    "phân tích prompt": ["auto-prompt-refiner", "prompt-improver", "prompt-optimizer", "clarify"],
    "prompt đơn giản": ["auto-prompt-refiner", "prompt-improver", "enhance-prompt", "specify", "clarify"],
    "sửa prompt": ["auto-prompt-refiner", "prompt-improver", "enhance-prompt", "prompt-optimizer", "clarify"],
    "viết lại prompt": ["auto-prompt-refiner", "prompt-improver", "enhance-prompt", "prompt-optimizer", "specify"],
    "tối ưu prompt": ["prompt-optimizer", "prompt-improver", "enhance-prompt", "dspy", "promptomatix", "prompt-ops"],
    "phân tích yêu cầu": ["clarify", "specify", "requirements-clarity", "bmad-agent-analyst", "openspec-propose", "auto-prompt-refiner"],
    "ý tưởng đơn giản": ["auto-prompt-refiner", "specify", "clarify", "openspec-propose", "enhance-prompt", "brainstorming"],
}

CLAUDE_TO_AGY_TOOLS = {
    "read": "read_file",
    "glob": "read_file",
    "grep": "read_file",
    "ls": "read_file",
    "notebookread": "read_file",
    "edit": "edit_file",
    "multiedit": "edit_file",
    "write": "write_file",
    "bash": "run_command",
    "killshell": "manage_task",
    "bashoutput": "manage_task",
    "websearch": "search_web",
    "webfetch": "search_web",
}

DEFAULT_AGY_TOOLS = [
    "read_file",
    "edit_file",
    "write_file",
    "run_command",
    "manage_task",
    "search_web",
]


def load_packs(include_private: bool = True) -> dict[str, Any]:
    """Public packs plus (unless disabled) the maintainer's private packs, which win on a name clash."""
    with open(PACKS_PATH, "r", encoding="utf-8") as f:
        packs = json.load(f)["packs"]
    if include_private:
        packs = {**packs, **relay_private.extra_packs()}
    return packs


# Words that carry no topic. A natural-language request ("Give me the steps to find and fix the cause of ...") is mostly
# these, and matching them against skill text drowns the few words that name the subject.
QUERY_STOPWORDS = frozenset("""
the and for with that this from into how use can all build make create help co va cho toi
a an of to in on at by as or it is are was were be been being am do does did done doing have has had having
i me my mine we us our you your yours he she they them their its his her
what which who whom whose when where why whether if then than so but not no nor yes any some each every both either
should would could may might must shall will just also very too more most much many few other another such own same
about above after again against before below between during over under until while off here there
got give gave tell say said want need needs please let lets
implement write add outline explain describe walk way ways thing things stuff
correct safe safely right proper properly good best better well easy simple
choice choices important basic approach idea work works working
""".split())


def expand_tokens(query: str) -> list[str]:
    cleaned = query.lower()
    expanded: list[str] = []
    # Match longest Vietnamese phrases first and consume them so narrow phrases (e.g. "toi uu token")
    # do not also trigger broader sub-phrases (e.g. "toi uu" -> latency/benchmark).
    synonyms = {**VI_EN_SYNONYMS, **relay_private.synonyms()}  # the private overlay may add or extend entries
    for vi_phrase, en_words in sorted(synonyms.items(), key=lambda kv: -len(kv[0])):
        if vi_phrase in cleaned:
            expanded.extend(en_words)
            cleaned = cleaned.replace(vi_phrase, " ")
    # Extract only pure ASCII technical terms (avoid splitting Vietnamese diacritic words into fragments)
    words = (re.sub(r"'s$", "", w.replace("\u2019", "'").strip("\"'`()[]{}<>,;:!?*.")) for w in cleaned.split())  # "leak?", "backend.", "user's"
    raw_tokens = [t for t in words if re.fullmatch(r"[a-z0-9._-]+", t)]
    # Also split dotted/dashed compound terms (e.g., next.js -> next, js, nextjs)
    split_tokens: list[str] = []
    for t in raw_tokens:
        split_tokens.append(t)
        collapsed = t.replace(".", "")
        if collapsed != t:
            split_tokens.append(collapsed)
        for sub in re.split(r"[._-]+", t):
            if sub and sub != t:
                split_tokens.append(sub)
    tokens: list[str] = []
    for t in split_tokens + expanded:
        if len(t) >= 2 and t not in QUERY_STOPWORDS and t not in tokens:
            tokens.append(t)
    return tokens or raw_tokens


def draft_factor(item: dict[str, Any]) -> float:
    """Unfinished drafts made by `scaffold-skill` carry a `hub:draft` marker and must not win queries."""
    if item.get("repo") != "hub/token-suite" and not str(item.get("path", "")).startswith(("skills/", "private/")):
        return 1.0
    try:
        with source_path(item["path"]).open("r", encoding="utf-8", errors="ignore") as stream:
            return 0.4 if "hub:draft" in stream.read(600) else 1.0
    except (OSError, ValueError):
        return 1.0


def score_item(item: dict[str, Any], tokens: list[str], raw_query: str) -> float:
    if not tokens:
        return 0.0
    slug = item["slug"].lower()
    name = item["name"].lower()
    desc = item["description"].lower()
    repo = item["repo"].lower()
    dom = item["domain"].lower()
    q_low = raw_query.lower().strip()

    text_hits = 0.0
    matched_tokens = 0
    for tok in tokens:
        hit = 0.0
        if tok == slug or tok == name:
            hit += 12.0
        elif tok in slug or tok in name:
            hit += 6.0
        if tok in dom:
            hit += 3.0
        if tok in repo:
            hit += 2.5
        if tok in desc:
            hit += 2.5
        if hit > 0:
            matched_tokens += 1
            text_hits += hit

    if matched_tokens == 0:
        return 0.0

    # Bonus for matching exact phrase or all tokens
    if q_low and (q_low in slug or q_low in name):
        text_hits += 14.0
    coverage = matched_tokens / len(tokens)
    text_hits *= (0.6 + 0.8 * coverage)

    # Authority & popularity multiplier (official Anthropic/Google/Tech & mega-starred frameworks rank highest)
    tier_bonus = {1: 1.45, 2: 1.25, 3: 0.90}.get(item.get("trust_tier", 3), 1.0)
    star_boost = 1.0 + min(0.4, math.log10(max(item.get("stars", 1), 1) + 1) / 14.0)

    # Slightly de-prioritize generic SaaS connector skills unless user specifically mentions them
    if dom == "saas-integrations" and not any(t in slug for t in tokens):
        text_hits *= 0.65

    return text_hits * tier_bonus * star_boost


def _rebuild_catalog(force: bool = False) -> None:
    with private_file_lock(ROOT / ".hub-sync.lock"):
        if force or not CATALOG_PATH.is_file():
            subprocess.run(
                [sys.executable, "-B", "-S", str(ROOT / "scripts/build_catalog.py")],
                stdout=subprocess.DEVNULL, check=True,
            )


def open_index_db(read_only: bool = True, *, allow_rebuild: bool = True) -> sqlite3.Connection:
    needs_build = not INDEX_DB_PATH.is_file()
    if not needs_build and CATALOG_PATH.is_file():
        needs_build = CATALOG_PATH.stat().st_mtime_ns > INDEX_DB_PATH.stat().st_mtime_ns
    if not needs_build and INDEX_DB_PATH.is_file():
        needs_build = relay_private.inputs_newer_than(INDEX_DB_PATH.stat().st_mtime_ns)

    if needs_build and allow_rebuild:
        if not CATALOG_PATH.is_file():
            print("Catalog not found. Building it now.", file=sys.stderr)
            _rebuild_catalog()
        else:
            build_all_indexes()
    mode = "ro" if read_only else "rw"
    conn = sqlite3.connect(f"{INDEX_DB_PATH.resolve().as_uri()}?mode={mode}", uri=True, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA mmap_size = 67108864")
    conn.execute("PRAGMA cache_size = -16000")
    conn.execute("PRAGMA temp_store = MEMORY")
    if read_only:
        conn.execute("PRAGMA query_only = ON")
    return conn


def row_to_item(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "type": row["type"],
        "name": row["name"],
        "slug": row["slug"],
        "description": row["description"],
        "domain": row["domain"],
        "repo": row["repo"],
        "group": row["group_name"],
        "authority": row["authority"],
        "trust_tier": int(row["trust_tier"]),
        "stars": int(row["stars"]),
        "path": row["path"],
        "dir_path": row["dir_path"],
        "tools": json.loads(row["tools_json"] or "[]"),
    }


def resolve_item_sqlite(conn: sqlite3.Connection, query_id: str) -> dict[str, Any] | None:
    q = query_id.strip().lower()
    row = conn.execute("SELECT * FROM items WHERE lower(id) = ? LIMIT 1", (q,)).fetchone()
    if row:
        return row_to_item(row)
    row = conn.execute(
        "SELECT * FROM items WHERE lower(slug) = ? OR lower(name) = ? ORDER BY trust_tier ASC, stars DESC LIMIT 1",
        (q, q),
    ).fetchone()
    if row:
        return row_to_item(row)
    escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    row = conn.execute(
        "SELECT * FROM items WHERE lower(id) LIKE ? ESCAPE '\\' ORDER BY trust_tier ASC, stars DESC LIMIT 1",
        (f"%/{escaped}",),
    ).fetchone()
    return row_to_item(row) if row else None


def hybrid_query_sqlite(
    conn: sqlite3.Connection,
    raw_query: str,
    tokens: list[str],
    item_type: str | None = None,
    domain: str | None = None,
    repo_sub: str | None = None,
    candidate_limit: int = 350,
) -> list[tuple[float, float, float, dict[str, Any]]]:
    """Hybrid SQLite FTS5 (BM25) + TF-IDF sparse cosine vector retrieval with authority reranking."""
    filters: list[str] = []
    filter_params: list[Any] = []
    if item_type:
        filters.append("i.type = ?")
        filter_params.append(item_type)
    if domain:
        filters.append("i.domain = ?")
        filter_params.append(domain)
    if repo_sub:
        escaped_repo = repo_sub.lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        filters.append("lower(i.repo) LIKE ? ESCAPE '\\'")
        filter_params.append(f"%{escaped_repo}%")
    where_extra = (" AND " + " AND ".join(filters)) if filters else ""

    items_by_rid: dict[int, dict[str, Any]] = {}
    bm25_scores: dict[int, float] = {}
    cos_scores: dict[int, float] = {}

    # 1. FTS5 BM25 retrieval (slug=8.0, name=6.0, description=2.0, domain=3.0, repo=2.5)
    fts_words: list[str] = []
    for tok in tokens:
        for w in re.findall(r"[a-z0-9]+", tok.lower()):
            if len(w) >= 2 and w not in fts_words:
                fts_words.append(w)
    if fts_words:
        fts_expr = " OR ".join(f'"{w}"*' for w in fts_words[:28])
        try:
            fts_sql = (
                "SELECT i.*, bm25(items_fts, 8.0, 6.0, 2.0, 3.0, 2.5) AS fts_bm25 "
                "FROM items_fts f "
                "JOIN items i ON i.rowid_id = f.rowid "
                f"WHERE items_fts MATCH ?{where_extra} "
                "ORDER BY fts_bm25 ASC LIMIT ?"
            )
            for row in conn.execute(fts_sql, [fts_expr, *filter_params, candidate_limit]).fetchall():
                rid = int(row["rowid_id"])
                items_by_rid[rid] = row_to_item(row)
                bm25_scores[rid] = max(0.0, -float(row["fts_bm25"]))
        except sqlite3.OperationalError:
            pass

    # 2. Sparse TF-IDF L2-normalized vector cosine similarity (char-3grams on raw query for typos + exact words on expanded tokens)
    from collections import Counter
    q_tf: Counter[str] = Counter()
    q_tf.update(tokenize_vector_terms(raw_query, include_char_ngrams=True))
    q_tf.update(tokenize_vector_terms(raw_query, include_char_ngrams=False))
    q_tf.update(tokenize_vector_terms(" ".join(tokens), include_char_ngrams=False))

    if q_tf:
        q_terms = list(q_tf.keys())[:96]
        placeholders = ",".join("?" for _ in q_terms)
        idf_rows = conn.execute(
            f"SELECT term, idf FROM term_idf WHERE term IN ({placeholders})",
            q_terms,
        ).fetchall()
        q_weights: dict[str, float] = {}
        sq_sum = 0.0
        for r in idf_rows:
            t = r["term"]
            w = (1.0 + math.log(q_tf[t])) * float(r["idf"])
            if t.startswith("c:"):
                w *= 0.45
            q_weights[t] = w
            sq_sum += w * w

        if sq_sum > 0.0:
            norm = math.sqrt(sq_sum)
            top_q = sorted(((t, w / norm) for t, w in q_weights.items()), key=lambda x: -x[1])[:48]
            values_sql = ",".join("(?,?)" for _ in top_q)
            vec_params: list[Any] = []
            for t, w in top_q:
                vec_params.extend([t, w])
            if where_extra:
                vec_sql = (
                    f"WITH q(term, qw) AS (VALUES {values_sql}) "
                    "SELECT vp.item_rowid AS rid, SUM(vp.weight * q.qw) AS cos_sim "
                    "FROM vector_postings vp "
                    "JOIN q ON vp.term = q.term "
                    f"JOIN items i ON i.rowid_id = vp.item_rowid WHERE 1=1{where_extra} "
                    "GROUP BY vp.item_rowid ORDER BY cos_sim DESC LIMIT ?"
                )
                vec_params.extend([*filter_params, candidate_limit])
            else:
                vec_sql = (
                    f"WITH q(term, qw) AS (VALUES {values_sql}) "
                    "SELECT vp.item_rowid AS rid, SUM(vp.weight * q.qw) AS cos_sim "
                    "FROM vector_postings vp "
                    "JOIN q ON vp.term = q.term "
                    "GROUP BY vp.item_rowid ORDER BY cos_sim DESC LIMIT ?"
                )
                vec_params.append(candidate_limit)

            missing_rids: list[int] = []
            for row in conn.execute(vec_sql, vec_params).fetchall():
                rid = int(row["rid"])
                cos_scores[rid] = float(row["cos_sim"])
                if rid not in items_by_rid:
                    missing_rids.append(rid)

            if missing_rids:
                ph = ",".join("?" for _ in missing_rids)
                for row in conn.execute(f"SELECT * FROM items WHERE rowid_id IN ({ph})", missing_rids).fetchall():
                    items_by_rid[int(row["rowid_id"])] = row_to_item(row)

    # 3. Hybrid Fusion + Authority & Popularity Rerank
    scored: list[tuple[float, float, float, dict[str, Any]]] = []
    for rid, it in items_by_rid.items():
        fts_val = bm25_scores.get(rid, 0.0)
        cos_val = cos_scores.get(rid, 0.0)
        lex_sc = score_item(it, tokens, raw_query)

        tier_bonus = {1: 1.45, 2: 1.25, 3: 0.90}.get(it.get("trust_tier", 3), 1.0)
        star_boost = 1.0 + min(0.4, math.log10(max(it.get("stars", 1), 1) + 1) / 14.0)
        hybrid_boost = (min(16.0, fts_val) * 0.75 + cos_val * 26.0) * tier_bonus * star_boost
        if it["domain"] == "saas-integrations" and not any(t in it["slug"].lower() for t in tokens):
            hybrid_boost *= 0.65

        total_sc = (lex_sc + hybrid_boost) * relay_private.rank_factor(it, tokens, raw_query) * draft_factor(it)
        if total_sc > 0.0:
            scored.append((total_sc, fts_val, cos_val, it))

    scored.sort(key=lambda x: (-x[0], x[3]["trust_tier"], -x[3]["stars"]))
    try:
        import hub_learn
        return hub_learn.adjust(scored, raw_query)
    except Exception:  # learning is an optional nudge; a corrupt file must never break search
        return scored


def cmd_stats(args: argparse.Namespace) -> None:
    conn = open_index_db()
    meta_rows = {r["key"]: r["value"] for r in conn.execute("SELECT key, value FROM meta").fetchall()}
    conn.close()
    s = json.loads(meta_rows["stats_json"])
    domains = json.loads(meta_rows["domains_json"])
    if "repo_stars_json" in meta_rows:
        repo_stars = json.loads(meta_rows["repo_stars_json"])
    else:
        with open(MANIFEST_PATH, "r", encoding="utf-8") as f:
            repo_stars = {r["id"]: int(r.get("stars", 0)) for r in json.load(f)["repositories"]}

    if getattr(args, "json", False):
        print(json.dumps({"stats": s, "domains": domains, "repo_stars": repo_stars}, indent=2, ensure_ascii=False))
        return

    print("PlaybookRelay — Inventory")
    print(f"  Repositories : {s['repositories']}")
    print(f"  Total items  : {s['total_items']} ({s['skills']} skills, {s['agents']} agents, {s['commands']} commands, {s.get('rules', 0)} rules)")
    print("\nDomains:")
    for dk, dl in domains.items():
        print(f"  {dk:<24} {s['by_domain'].get(dk, 0):>5}  {dl}")
    print("\nTop Repositories:")
    for rid, counts in sorted(s["by_repo"].items(), key=lambda kv: -repo_stars.get(kv[0], 0)):
        stars = repo_stars.get(rid, 0)
        total = counts["skills"] + counts["agents"] + counts["commands"] + counts.get("rules", 0)
        print(f"  {rid:<42} {stars:>7,}★  {total:>4} items ({counts['skills']}s/{counts['agents']}a/{counts['commands']}c/{counts.get('rules', 0)}r)")


def bucket_recommendations(
    all_scored: list[tuple[float, float, float, dict[str, Any]]],
    tokens: list[str],
    packs: dict[str, Any],
    limit: int,
) -> tuple[
    list[tuple[float, float, float, dict[str, Any]]],
    list[tuple[float, float, float, dict[str, Any]]],
    list[tuple[float, float, float, dict[str, Any]]],
    list[tuple[float, float, float, dict[str, Any]]],
    list[tuple[float, str, dict[str, Any]]],
]:
    skills: list[tuple[float, float, float, dict[str, Any]]] = []
    agents: list[tuple[float, float, float, dict[str, Any]]] = []
    cmds: list[tuple[float, float, float, dict[str, Any]]] = []
    rules: list[tuple[float, float, float, dict[str, Any]]] = []

    for sc, fts_sc, cos_sc, it in all_scored:
        if it["type"] == "skill":
            skills.append((sc, fts_sc, cos_sc, it))
        elif it["type"] == "agent":
            agents.append((sc, fts_sc, cos_sc, it))
        elif it["type"] == "rule":
            rules.append((sc, fts_sc, cos_sc, it))
        else:
            cmds.append((sc, fts_sc, cos_sc, it))

    def dedup_top(entries: list[tuple[float, float, float, dict[str, Any]]], limit_n: int) -> list[tuple[float, float, float, dict[str, Any]]]:
        out: list[tuple[float, float, float, dict[str, Any]]] = []
        seen_slugs: set[str] = set()
        for entry in entries:
            slug = entry[3]["slug"]
            if slug in seen_slugs:
                continue
            seen_slugs.add(slug)
            out.append(entry)
            if len(out) >= limit_n:
                break
        return out

    def _pack_words(text: str) -> set[str]:
        low = text.lower()
        words = set(re.findall(r"[a-z0-9]+", low))
        # Collapse dotted tech names (e.g. next.js -> nextjs, node.js -> nodejs)
        words.update(tok.replace(".", "") for tok in re.findall(r"[a-z0-9]+\.[a-z0-9]+", low))
        return words

    pack_scores: list[tuple[float, str, dict[str, Any]]] = []
    q_tokens = {t.lower().replace(".", "") for t in tokens} | {t.lower() for t in tokens}
    for pk, pv in packs.items():
        meta_words = _pack_words(f"{pk} {pv['name']} {pv['description']}")
        item_words = _pack_words(" ".join(pv.get("items", [])))
        score = sum(2.0 for t in q_tokens if t in meta_words)
        score += sum(0.6 for t in q_tokens if t in item_words)
        if score > 0:
            pack_scores.append((score, pk, pv))
    pack_scores.sort(key=lambda x: -x[0])

    return (
        dedup_top(skills, limit),
        dedup_top(agents, min(6, limit)),
        dedup_top(cmds, 4),
        dedup_top(rules, 4),
        pack_scores,
    )


def build_search_json(
    query: str,
    tokens: list[str],
    results: list[tuple[float, float, float, dict[str, Any]]],
    limit: int,
    elapsed_ms: float,
) -> dict[str, Any]:
    return {
        "query": query,
        "engine": "sqlite-fts5+tfidf-cosine",
        "elapsed_ms": round(elapsed_ms, 2),
        "matched_tokens": tokens,
        "total_candidates": len(results),
        "results": [
            {
                "id": it["id"],
                "type": it["type"],
                "name": it["name"],
                "slug": it["slug"],
                "domain": it["domain"],
                "repo": it["repo"],
                "stars": it["stars"],
                "trust_tier": it["trust_tier"],
                "path": it["path"],
                "description": it["description"][:220],
                "score": round(sc, 3),
                "fts_score": round(fts_sc, 3),
                "vector_score": round(cos_sc, 4),
            }
            for sc, fts_sc, cos_sc, it in results[:limit]
        ],
    }


def build_recommend_json(
    problem: str,
    tokens: list[str],
    top_skills: list[tuple[float, float, float, dict[str, Any]]],
    top_agents: list[tuple[float, float, float, dict[str, Any]]],
    top_cmds: list[tuple[float, float, float, dict[str, Any]]],
    top_rules: list[tuple[float, float, float, dict[str, Any]]],
    pack_scores: list[tuple[int, str, dict[str, Any]]],
    elapsed_ms: float,
) -> dict[str, Any]:
    def fmt(entries: list[tuple[float, float, float, dict[str, Any]]]) -> list[dict[str, Any]]:
        return [
            {
                "id": it["id"],
                "repo": it["repo"],
                "stars": it["stars"],
                "domain": it["domain"],
                "path": it["path"],
                "description": it["description"][:200],
                "score": round(sc, 3),
                "vector_score": round(cos_sc, 4),
            }
            for sc, _, cos_sc, it in entries
        ]

    return {
        "problem": problem,
        "engine": "sqlite-fts5+tfidf-cosine",
        "elapsed_ms": round(elapsed_ms, 2),
        "matched_tokens": tokens,
        "recommended_packs": [
            {"pack": pk, "name": pv["name"], "command": f"playbook-relay activate {pk}"}
            for _, pk, pv in pack_scores[:3]
        ],
        "skills": fmt(top_skills),
        "agents": fmt(top_agents),
        "commands": fmt(top_cmds),
        "rules": fmt(top_rules),
    }


def repo_license(repo_id: str) -> str:
    if repo_id.startswith("hub/"):
        return "hub-local"
    try:
        for repo in json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))["repositories"]:
            if repo["id"] == repo_id:
                return repo.get("license", "unknown")
    except (OSError, ValueError, KeyError):
        pass
    return "unknown"


def write_manifest_licenses() -> list[str]:
    """Detect each checkout's license and record it in sources-manifest.json."""
    import licenses
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    detected = licenses.detect_all(manifest, ROOT)
    changed = 0
    for repo in manifest["repositories"]:
        if repo.get("license") != detected[repo["id"]]:
            repo["license"] = detected[repo["id"]]
            changed += 1
    if changed:
        atomic_write_text(MANIFEST_PATH, json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")
    return [f"Licenses recorded for {len(detected)} repositories ({changed} changed)."]


def render_docs_stats() -> list[str]:
    """Refresh generated inventory lines between <!-- hub:stats:begin/end --> markers in the docs."""
    if not CATALOG_PATH.is_file():
        return []
    stats = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))["stats"]
    packs = len(load_packs(include_private=False))
    line = (f"**{stats['total_items']:,} items** ({stats['skills']:,} skills, {stats['agents']:,} agents, "
            f"{stats['commands']:,} commands, {stats['rules']:,} rules) from **{stats['repositories']} repositories**, "
            f"{packs} pack{'s' if packs != 1 else ''}. Generated by `playbook-relay update`; do not edit by hand.")
    begin, end = "<!-- hub:stats:begin -->", "<!-- hub:stats:end -->"
    touched = []
    for name in ("README.md", "README.vi.md", "AGENTS.md", "CLAUDE.md", "GEMINI.md"):
        path = ROOT / name
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        a, b = text.find(begin), text.find(end)
        if a < 0 or b < a:
            continue
        new = text[:a] + f"{begin}\n{line}\n" + text[b:]
        if new != text:
            atomic_write_text(path, new)
            touched.append(name)
    return [f"Docs inventory refreshed: {', '.join(touched)}"] if touched else []


def untrusted_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [it for it in items if it.get("trust_tier", 3) >= 3]


def note_ambiguous_slug(conn: sqlite3.Connection, it: dict[str, Any], query: str) -> None:
    """Warn when a bare slug matched several items so the caller can pin the exact id."""
    if "/" in query or ":" in query:
        return
    others = conn.execute(
        "SELECT id FROM items WHERE (lower(slug) = ? OR lower(name) = ?) AND id != ? ORDER BY trust_tier, stars DESC LIMIT 4",
        (query.strip().lower(), query.strip().lower(), it["id"]),
    ).fetchall()
    if others:
        print(f"note: '{query}' matches {len(others)}+ other items; using {it['id']}. Others: "
              + ", ".join(r["id"] for r in others), file=sys.stderr)


def render_show_text(it: dict[str, Any], mode: str = "preview", lines_spec: str | None = None) -> str:
    if mode not in ("preview", "outline", "lines", "full"):
        raise ValueError(f"Unsupported mode '{mode}'. Choose from: preview, outline, lines, full.")
    fpath = ensure_item_source(it)
    text = fpath.read_text(encoding="utf-8", errors="ignore")
    lines = text.splitlines()
    est_tokens = max(1, len(text) // 4) if text else 0

    if mode == "outline":
        out = [
            f"{it['id']} | {it['repo']} ({it['stars']:,}★) | path={it['path']}",
            f"lines={len(lines)} | bytes={len(text):,} | est_tokens≈{est_tokens:,}",
            f"trust=tier{it.get('trust_tier', '?')} | license={repo_license(it['repo'])}",
            f"desc: {it['description']}",
        ]
        if lines:
            out.append("\nOutline (use `playbook-relay show <id> --lines START:END` to read exact sections):")
            for idx, ln in enumerate(lines, start=1):
                if re.match(r"^#{1,3}\s+", ln):
                    out.append(f"  L{idx:>4}: {ln.strip()}")
        return "\n".join(out)

    if mode == "lines":
        if not lines_spec:
            raise ValueError("Missing lines range. Use START:END (e.g. --lines 1:120).")
        m = re.fullmatch(r"(\d+):(\d+)", lines_spec.strip())
        if not m:
            raise ValueError("Invalid --lines format. Use START:END (e.g. --lines 1:120).")
        start_req = int(m.group(1))
        end_req = int(m.group(2))
        if start_req < 1 or start_req > end_req:
            raise ValueError(f"Invalid --lines range '{lines_spec}': START must be >= 1 and <= END.")
        if lines and start_req > len(lines):
            raise ValueError(f"Requested start line {start_req} exceeds file length ({len(lines)} lines).")
        start = min(start_req, max(1, len(lines)))
        end = min(len(lines), end_req)
        out = [f"{it['id']} (L{start}-{end}/{len(lines)}, est_tokens≈{est_tokens:,}) | path={it['path']} | "
               f"tier{it.get('trust_tier', '?')} | {repo_license(it['repo'])}", "=" * 60]
        for idx in range(start, end + 1):
            out.append(f"{idx:>4}: {lines[idx - 1]}")
        return "\n".join(out)

    out = [json.dumps({**it, "license": repo_license(it["repo"])}, indent=2, ensure_ascii=False)]
    if lines:
        out.append("\n" + "=" * 60)
        if mode == "full":
            out.append("\n".join(lines))
        else:
            out.append("\n".join(lines[:45]))
            if len(lines) > 45:
                out.append(f"\n... ({len(lines) - 45} more lines, ~{est_tokens:,} tokens; pass --outline, --lines 1:120, or --full)")
    return "\n".join(out)


def cmd_search(args: argparse.Namespace) -> None:
    t0 = time.perf_counter()
    limit = max(1, min(200, int(args.limit)))
    conn = open_index_db()
    tokens = expand_tokens(args.query)
    results = hybrid_query_sqlite(
        conn,
        args.query,
        tokens,
        item_type=args.type,
        domain=args.domain,
        repo_sub=args.repo,
        candidate_limit=max(350, limit * 20),
    )
    conn.close()
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    if getattr(args, "toon", False):
        top = results[:limit]
        print(f"# query={args.query!r} engine=fts5+tfidf ms={elapsed_ms:.2f} candidates={len(results)}")
        print(f"results[{len(top)}\\t]{{id,type,stars,domain,vec,path,summary}}:")
        for sc, fts_sc, cos_sc, it in top:
            desc = " ".join(it["description"].split())[:110].replace("\t", " ")
            print(f"{it['id']}\t{it['type']}\t{it['stars']}\t{it['domain']}\t{cos_sc:.2f}\t{it['path']}\t{desc}")
        return

    if getattr(args, "json", False):
        print(json.dumps(build_search_json(args.query, tokens, results, limit, elapsed_ms), indent=2, ensure_ascii=False))
        return

    if not results:
        print("No matching skills, agents, or commands found.")
        return

    for sc, fts_sc, cos_sc, it in results[:limit]:
        desc = it["description"].replace("\n", " ")[:115]
        print(f"[{it['type']:<7}] {it['id']}  ({it['stars']:,}★ | {it['domain']} | vec:{cos_sc:.2f})")
        print(f"          {desc}")
        print(f"          path: {it['path']}")


def format_recommend_toon(
    problem: str, elapsed_ms: float, skills, agents, commands, rules, pack_scores,
    *, engine: str = "fts5+tfidf", command: str = "playbook-relay",
) -> str:
    lines = [f"# problem={problem!r} engine={engine} ms={elapsed_ms:.2f}"]
    if pack_scores:
        top_packs = pack_scores[:3]
        lines.append(f"packs[{len(top_packs)}\\t]{{pack,cmd}}:")
        lines.extend(f"{key}\t{command} activate {key}" for _, key, _ in top_packs)
    for label, entries in (("skills", skills), ("agents", agents), ("commands", commands), ("rules", rules)):
        if entries:
            lines.append(f"{label}[{len(entries)}\\t]{{id,stars,vec,path,summary}}:")
        for _, _, cos_score, item in entries:
            desc = " ".join(item["description"].split())[:100]
            lines.append(f"{item['id']}\t{item['stars']}\t{cos_score:.2f}\t{item['path']}\t{desc}")
    return "\n".join(lines)


def cmd_recommend(args: argparse.Namespace) -> None:
    t0 = time.perf_counter()
    limit = max(1, min(100, int(args.limit)))
    conn = open_index_db()
    packs = load_packs()
    tokens = expand_tokens(args.problem)
    all_scored = hybrid_query_sqlite(
        conn,
        args.problem,
        tokens,
        candidate_limit=450,
    )
    conn.close()
    top_skills, top_agents, top_cmds, top_rules, pack_scores = bucket_recommendations(all_scored, tokens, packs, limit)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    if args.toon:
        print(format_recommend_toon(
            args.problem, elapsed_ms, top_skills, top_agents, top_cmds, top_rules, pack_scores, command="playbook-relay",
        ))
        return

    if getattr(args, "json", False):
        print(json.dumps(build_recommend_json(args.problem, tokens, top_skills, top_agents, top_cmds, top_rules, pack_scores, elapsed_ms), indent=2, ensure_ascii=False))
        return

    print(f"Problem: {args.problem}")
    print(f"Matched tokens: {', '.join(tokens)} ({elapsed_ms:.1f} ms via FTS5+Vector)\n")

    if pack_scores:
        print("Recommended Packs:")
        for _, pk, pv in pack_scores[:3]:
            print(f"  - {pk}: {pv['name']} (playbook-relay activate {pk})")
        print()

    print(f"Top Recommended Skills (limit {args.limit}):")
    for _, _, cos_sc, it in top_skills:
        print(f"  - {it['id']} ({it['repo']}, {it['stars']:,}★ | vec:{cos_sc:.2f})")
        print(f"    {it['description'][:120]}")
        print(f"    path: {it['path']}")

    print(f"\nTop Recommended Specialist Agents (limit {min(6, args.limit)}):")
    for _, _, cos_sc, it in top_agents:
        print(f"  - {it['id']} ({it['repo']}, {it['stars']:,}★ | vec:{cos_sc:.2f})")
        print(f"    {it['description'][:120]}")
        print(f"    path: {it['path']}")

    if top_cmds:
        print("\nRelevant Commands:")
        for _, _, _, it in top_cmds:
            print(f"  - {it['id']} ({it['path']})")

    if top_rules:
        print("\nRelevant Rules:")
        for _, _, _, it in top_rules:
            print(f"  - {it['id']} ({it['path']})")


def cmd_show(args: argparse.Namespace) -> None:
    conn = open_index_db()
    it = resolve_item_sqlite(conn, args.target)
    if it:
        note_ambiguous_slug(conn, it, args.target)
    conn.close()
    if not it:
        print(f"Item not found: {args.target}", file=sys.stderr)
        sys.exit(1)

    if getattr(args, "outline", False):
        mode = "outline"
    elif getattr(args, "lines", None):
        mode = "lines"
    elif args.full:
        mode = "full"
    else:
        mode = "preview"
    try:
        print(render_show_text(it, mode=mode, lines_spec=getattr(args, "lines", None)))
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)


def cmd_packs(_: argparse.Namespace) -> None:
    packs = load_packs()
    print("Curated Problem-Solver Packs:\n")
    for key, pack in packs.items():
        print(f"  {key:<20} ({len(pack['items']):>2} items)  {pack['name']}")
        print(f"  {'':<20} {pack['description']}\n")


def parse_agent_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    if not text.startswith("---"):
        return {}, text
    lines = text.splitlines()
    end_idx = None
    for i in range(1, min(len(lines), 100)):
        if lines[i].strip() == "---":
            end_idx = i
            break
    if end_idx is None:
        return {}, text
    body = "\n".join(lines[end_idx + 1 :]).lstrip("\n")
    meta: dict[str, Any] = {}
    for line in lines[1:end_idx]:
        m = re.match(r"^([A-Za-z0-9_-]+)\s*:\s*(.*)$", line)
        if m:
            meta[m.group(1)] = m.group(2).strip().strip("'\"")
    return meta, body


def convert_agent_for_antigravity(item: dict[str, Any]) -> str:
    """Convert any Claude/Agency agent markdown into Antigravity plugin agent format."""
    src_text = source_path(item["path"]).read_text(encoding="utf-8", errors="ignore")
    meta, body = parse_agent_frontmatter(src_text)
    slug = item["slug"]
    desc = (meta.get("description") or item["description"] or f"Specialist agent: {item['name']}").replace("\\", "/").replace('"', "'")

    raw_tools = item.get("tools") or []
    if isinstance(raw_tools, str):
        raw_tools = [t.strip() for t in raw_tools.split(",") if t.strip()]

    mapped: list[str] = []
    for t in raw_tools:
        key = str(t).strip().lower()
        nt = CLAUDE_TO_AGY_TOOLS.get(key)
        if nt and nt not in mapped:
            mapped.append(nt)
    if not mapped:
        mapped = list(DEFAULT_AGY_TOOLS)

    tools_yaml = ", ".join(mapped)
    return (
        f"---\n"
        f"name: {slug}\n"
        f"description: \"{desc}\"\n"
        f"subagent: true\n"
        f"mainAgent: false\n"
        f"tools: [{tools_yaml}]\n"
        f"---\n\n"
        f"{body}\n"
    )


def normalize_markdown_frontmatter(text: str, slug: str, description: str) -> str:
    """Ensure copied SKILL.md or agent .md always has valid YAML frontmatter with matching name."""
    safe_desc = (description or f"Specialized workflow: {slug}").replace("\\", "\\\\").replace("\n", " ").replace('"', "'").strip()
    stripped = text.lstrip()
    if not stripped.startswith("---"):
        return f'---\nname: {slug}\ndescription: "{safe_desc}"\n---\n\n{stripped}'

    lines = stripped.splitlines()
    end_idx = None
    for i in range(1, min(len(lines), 120)):
        if lines[i].strip() == "---":
            end_idx = i
            break
    if end_idx is None:
        return f'---\nname: {slug}\ndescription: "{safe_desc}"\n---\n\n{stripped}'

    fm = lines[1:end_idx]
    has_name = any(re.match(r"^name\s*:", ln) for ln in fm)
    has_desc = any(re.match(r"^description\s*:", ln) for ln in fm)
    new_fm = [f"name: {slug}" if re.match(r"^name\s*:", ln) else ln for ln in fm]
    if not has_name:
        new_fm.insert(0, f"name: {slug}")
    if not has_desc:
        new_fm.append(f'description: "{safe_desc}"')
    if new_fm == fm and stripped == text:
        return text
    return "\n".join(["---", *new_fm, "---", *lines[end_idx + 1 :]]) + "\n"


def _extract_toml_command(raw: str) -> tuple[str, str]:
    """Extract (description, prompt) from Gemini/TOML custom command files without tomllib."""
    desc = ""
    prompt = ""
    m_d = re.search(r'^description\s*=\s*(?:"([^"\\]*(?:\\.[^"\\]*)*)"|\'([^\']*)\')', raw, re.M)
    if m_d:
        desc = m_d.group(1).replace('\\"', '"').strip() if m_d.group(1) is not None else m_d.group(2).strip()
    m_p = re.search(r'^prompt\s*=\s*(?:"""(.*?)"""|\'\'\'(.*?)\'\'\'|"([^"\\]*(?:\\.[^"\\]*)*)"|\'([^\']*)\')', raw, re.M | re.S)
    if m_p:
        ml_basic, ml_lit, sl_basic, sl_lit = m_p.groups()
        if ml_basic is not None:
            prompt = ml_basic.replace('\\"""', '"""').strip()
        elif ml_lit is not None:
            prompt = ml_lit.strip()
        elif sl_basic is not None:
            prompt = sl_basic.replace('\\n', '\n').replace('\\"', '"').strip()
        elif sl_lit is not None:
            prompt = sl_lit.strip()
    return desc, prompt


def _toml_string(value: str) -> str:
    return json.dumps(value, ensure_ascii=False).replace(chr(127), "\\u007f")


def _render_command_content(src_file: Path, dst_ext: str, fallback_desc: str = "") -> str | None:
    """Convert .md <-> .toml command definitions cleanly when target formats differ."""
    raw = src_file.read_text(encoding="utf-8", errors="ignore")
    if src_file.suffix == dst_ext:
        return raw
    if src_file.suffix == ".toml" and dst_ext == ".md":
        desc, prompt = _extract_toml_command(raw)
        if not prompt:
            return None
        safe_d = (desc or fallback_desc or src_file.stem).replace("\\", "\\\\").replace('"', "'")
        return f'---\ndescription: "{safe_d}"\n---\n\n{prompt}\n'
    if src_file.suffix == ".md" and dst_ext == ".toml":
        meta, body = parse_agent_frontmatter(raw)
        desc = str(meta.get("description") or fallback_desc or src_file.stem)
        prompt = body.strip() + "\n"
        return f"description = {_toml_string(desc)}\nprompt = {_toml_string(prompt)}\n"
    return None


AI_TARGETS: dict[str, dict[str, Any]] = {
    "antigravity": {"dot": ".agents", "doc": "AGENTS.md", "skill_sub": "skills", "agent_mode": "agy_plugin", "rule_dir": "rules", "rule_ext": ".md"},
    "claude": {"dot": ".claude", "doc": "CLAUDE.md", "skill_sub": "skills", "agent_dir": "agents", "cmd_dir": "commands", "cmd_ext": ".md", "rule_dir": "rules", "rule_ext": ".md"},
    "gemini": {"dot": ".gemini", "doc": "GEMINI.md", "skill_sub": "skills", "agent_dir": "agents", "cmd_dir": "commands", "cmd_ext": ".toml"},
    "codex": {"dot": ".codex", "doc": "AGENTS.md", "skill_dot": ".agents", "skill_sub": "skills", "agent_dir": "agents", "agent_suffix": ".toml", "cmd_dir": "prompts", "cmd_ext": ".md"},
    "cursor": {"dot": ".cursor", "doc": "AGENTS.md", "skill_sub": "skills", "rule_dir": "rules", "rule_ext": ".mdc"},
    "windsurf": {"dot": ".windsurf", "doc": "AGENTS.md", "skill_sub": "skills", "rule_dir": "rules", "rule_ext": ".md"},
    "copilot": {"dot": ".github", "doc": ".github/copilot-instructions.md", "skill_sub": "skills", "agent_dir": "agents", "agent_suffix": ".agent.md"},
    "opencode": {"dot": ".opencode", "doc": "AGENTS.md", "skill_sub": "skills", "agent_dir": "agents", "cmd_dir": "commands", "cmd_ext": ".md"},
    "roo": {"dot": ".roo", "doc": "AGENTS.md", "skill_sub": "skills", "rule_dir": "rules", "rule_ext": ".md", "cline_rules": True},
}
CORE4_TARGETS = ["antigravity", "claude", "gemini", "codex"]
UNIVERSAL_TARGETS = list(AI_TARGETS.keys())


def parse_targets(raw: str) -> list[str]:
    """Expand 'all' (4 primary CLI/IDEs), 'universal' (all 9 AIs), or comma-separated target names."""
    resolved: list[str] = []
    for part in (p.strip().lower() for p in raw.split(",") if p.strip()):
        if part == "all":
            expanded = CORE4_TARGETS
        elif part == "universal":
            expanded = UNIVERSAL_TARGETS
        elif part in AI_TARGETS:
            expanded = [part]
        else:
            valid = ", ".join([*UNIVERSAL_TARGETS, "all", "universal"])
            raise ValueError(f"Unknown target '{part}'. Choose from: {valid}")
        for t in expanded:
            if t not in resolved:
                resolved.append(t)
    return resolved or list(CORE4_TARGETS)


def ensure_repos(repo_ids: list[str] | set[str]) -> list[str]:
    """Clone any upstream repository that is not on disk yet (one-time, at the locked revision).

    This is what keeps a fresh clone small: only the repositories a user actually needs are fetched.
    Returns the ids that could not be fetched. Output goes to stderr so MCP/JSON stdout stays clean.
    """
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))["repositories"]
    by_id = {r["id"]: r for r in manifest}
    missing = [rid for rid in sorted(set(repo_ids)) if rid in by_id and not (ROOT / by_id[rid]["local_path"] / ".git").exists()]
    if not missing:
        return []
    if relay_private.env("PLAYBOOK_RELAY_NO_FETCH"):
        return missing  # callers such as the prompt hook must never wait for the network
    print(f"Fetching {len(missing)} upstream repositor{'y' if len(missing) == 1 else 'ies'} (one-time): {', '.join(missing[:4])}"
          + (" ..." if len(missing) > 4 else ""), file=sys.stderr)
    cmd = ["bash", str(ROOT / "scripts" / "sync-sources.sh"), "--new-only"]
    for rid in missing:
        cmd += ["--only", rid]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)  # a hung clone must not block a long-lived server
    except subprocess.TimeoutExpired:
        print("Fetching upstream repositories timed out after 30 minutes.", file=sys.stderr)
        return missing
    if result.returncode:
        print((result.stderr or result.stdout).strip()[-400:], file=sys.stderr)
    return [rid for rid in missing if not (ROOT / by_id[rid]["local_path"] / ".git").exists()]


def ensure_item_source(item: dict[str, Any]) -> Path:
    """Path of an item's entry file, fetching its upstream repository first when it is not on disk."""
    path = source_path(item["path"])
    if not path.is_file() and item.get("repo"):
        if ensure_repos([item["repo"]]):
            raise FileNotFoundError(f"{item['id']}: upstream repository '{item['repo']}' could not be fetched. "
                                    "Check your network, then run `playbook-relay sync --new-only`.")
    return path


def source_path(relative: str) -> Path:
    rel = Path(relative)
    path = ROOT / rel
    if rel.is_absolute() or ".." in rel.parts or not path.resolve().is_relative_to(ROOT.resolve()):
        raise ValueError(f"Catalog source is outside the hub: {relative}")
    return path


def project_path(project_root: Path, relative: Path, allow_leaf_symlink: bool = False) -> Path:
    if relative.is_absolute() or not relative.parts or ".." in relative.parts:
        raise ValueError(f"Invalid project path: {relative}")
    current = project_root
    for part in relative.parts[:-1]:
        current /= part
        if current.is_symlink():
            raise ValueError(f"Project path has a symlink ancestor: {current}")
        if current.exists() and not current.is_dir():
            raise ValueError(f"Project path is not a directory: {current}")
    path = project_root / relative
    if not allow_leaf_symlink and path.is_symlink():
        raise ValueError(f"Project path is a symlink: {path}")
    return path


def _skill_location(target: str) -> Path:
    spec = AI_TARGETS[target]
    return Path(spec.get("skill_dot", spec["dot"])) / spec["skill_sub"]


def _install_destinations(it: dict[str, Any], target: str) -> list[Path]:
    spec = AI_TARGETS[target]
    base = Path(spec["dot"])
    slug = it["slug"]
    kind = it["type"]
    if kind == "skill":
        return [_skill_location(target) / slug]
    if kind == "agent":
        if spec.get("agent_mode") == "agy_plugin":
            return [base / "plugins/skills-hub-agents/agents" / f"{slug}.md"]
        if "agent_dir" in spec:
            suffix = spec.get("agent_suffix", ".md")
            if suffix == ".agent.md":
                slug = slug.removesuffix(".agent")
            return [base / spec["agent_dir"] / f"{slug}{suffix}"]
    if kind == "command" and "cmd_dir" in spec:
        return [base / spec["cmd_dir"] / f"{slug}{spec.get('cmd_ext', '.md')}"]
    if kind == "rule":
        dest = []
        if "rule_dir" in spec:
            dest.append(base / spec["rule_dir"] / f"{slug}{spec.get('rule_ext', '.md')}")
        if spec.get("cline_rules"):
            dest.append(Path(".clinerules") / f"{slug}.md")
        return dest
    return []


def _file_fingerprint(path: Path) -> str | None:
    """Fingerprint the content we own without following links or reading unrelated files."""
    digest = hashlib.sha256()

    def add(entry: Path, rel: str) -> None:
        digest.update(os.fsencode(rel) + b"\0")
        if entry.is_symlink():
            digest.update(b"L" + os.fsencode(os.readlink(entry)) + b"\0")
        elif entry.is_file():
            digest.update(b"F" + (b"x" if entry.stat().st_mode & 0o111 else b"-"))
            content_hash = hashlib.sha256()
            with entry.open("rb") as stream:
                for chunk in iter(lambda: stream.read(65536), b""):
                    content_hash.update(chunk)
            digest.update(content_hash.digest())
        elif entry.is_dir():
            digest.update(b"D")
            for child in sorted(entry.iterdir()):
                add(child, f"{rel}/{child.name}")
        else:
            digest.update(b"?")

    if path.exists() or path.is_symlink():
        add(path, "")
        return digest.hexdigest()
    return None


def _copy_skill(it: dict[str, Any], src: Path, dest: Path, installed_name: str, copy_mode: bool) -> None:
    directory = source_path(it["dir_path"])
    if not directory.is_dir():
        raise FileNotFoundError(f"Skill directory missing: {it['dir_path']}")
    for parent, dirs, files in os.walk(directory):
        for name in dirs + files:
            child = Path(parent) / name
            if child.is_symlink() and not child.resolve().is_relative_to(directory.resolve()):
                raise ValueError(f"Skill contains a symlink outside its directory: {child}")
    if not copy_mode and src == directory / "SKILL.md" and installed_name == it["slug"]:
        dest.symlink_to(directory, target_is_directory=True)
        return

    shutil.copytree(
        directory, dest, symlinks=True,
        ignore=shutil.ignore_patterns(".DS_Store", "__pycache__", ".git", "tests", "test", "fixtures", "eval", "evals"),
    )
    entry = dest / "SKILL.md"
    if entry.is_symlink():
        entry.unlink()
    raw = src.read_text(encoding="utf-8", errors="ignore")
    entry.write_text(normalize_markdown_frontmatter(raw, installed_name, it["description"]), encoding="utf-8")


def _stage_item(it: dict[str, Any], relative: Path, stage: Path, copy_mode: bool) -> None:
    src = source_path(it["path"])
    if not src.is_file():
        raise FileNotFoundError(f"Catalog source missing: {it['path']}")
    kind = it["type"]
    suffix = ".agent.md" if kind == "agent" and relative.name.endswith(".agent.md") else relative.suffix
    name = relative.name if kind == "skill" else relative.name.removesuffix(suffix)
    desc = it.get("description") or f"Specialized workflow: {name}"
    if kind == "skill":
        _copy_skill(it, src, stage, name, copy_mode)
    elif kind == "agent":
        if relative.parent == Path(".codex/agents"):
            _, body = parse_agent_frontmatter(src.read_text(encoding="utf-8", errors="ignore"))
            stage.write_text(
                f"name = {_toml_string(name)}\ndescription = {_toml_string(desc)}\n"
                f"developer_instructions = {_toml_string(body.strip() + chr(10))}\n", encoding="utf-8",
            )
        elif relative.parent == Path(".agents/plugins/skills-hub-agents/agents"):
            stage.write_text(convert_agent_for_antigravity({**it, "slug": name}), encoding="utf-8")
        elif copy_mode or name != it["slug"].removesuffix(".agent"):
            raw = src.read_text(encoding="utf-8", errors="ignore")
            stage.write_text(normalize_markdown_frontmatter(raw, name, desc), encoding="utf-8")
        else:
            stage.symlink_to(src)
    elif kind == "command" and src.suffix != suffix:
        converted = _render_command_content(src, suffix, desc)
        if converted is None:
            raise ValueError(f"Cannot convert command: {it['id']}")
        stage.write_text(converted, encoding="utf-8")
    elif kind == "rule" and suffix == ".mdc":
        raw = src.read_text(encoding="utf-8", errors="ignore")
        if not raw.lstrip().startswith("---"):
            raw = f"---\ndescription: {json.dumps(desc, ensure_ascii=False)}\nalwaysApply: false\n---\n\n{raw}"
        stage.write_text(raw, encoding="utf-8")
    elif copy_mode:
        shutil.copy2(src, stage)
    else:
        stage.symlink_to(src)


def _managed_record_target(relative: Path, item_id: str, target: str) -> bool:
    if target not in AI_TARGETS or relative.is_absolute() or ".." in relative.parts:
        return False
    kind = item_id.split(":", 1)[0]
    probe = {"type": kind, "slug": "hub-item"}
    return any(
        relative.parent == example.parent
        and (kind == "skill" or relative.name.endswith(example.name.removeprefix("hub-item")))
        for example in _install_destinations(probe, target)
    )


def _plan_installation(items: list[dict[str, Any]], targets: list[str], records: dict[str, Any]) -> dict[Path, Any]:
    plan: dict[Path, Any] = {}
    occupied = {path.casefold(): record.get("id") for path, record in records.items()}
    for it in items:
        slug = it["slug"]
        if slug in {".", ".."} or not re.fullmatch(r"[a-zA-Z0-9._-]+", slug):
            raise ValueError(f"Invalid catalog slug: {slug!r}")
        for target in targets:
            for relative in _install_destinations(it, target):
                key = relative.as_posix().casefold()
                suffix = "" if it["type"] == "skill" else relative.suffix
                if relative.name.endswith(".agent.md"):
                    suffix = ".agent.md"
                name = relative.name.removesuffix(suffix)
                repo = re.sub(r"[^a-zA-Z0-9-]+", "-", it["repo"]).strip("-").lower()
                digest = hashlib.sha256(it["id"].encode()).hexdigest()[:8]
                alternate = relative.with_name(f"{name}-{repo}-{digest}{suffix}")
                alternate_key = alternate.as_posix().casefold()
                if occupied.get(alternate_key) == it["id"] or (key in occupied and occupied[key] != it["id"]):
                    relative, key = alternate, alternate_key
                    if key in occupied and occupied[key] != it["id"]:
                        raise ValueError(f"Cannot assign a distinct destination for {it['id']}: {relative}")
                occupied[key] = it["id"]
                if relative not in plan:
                    plan[relative] = (it, set())
                plan[relative][1].add(target)
    return plan


class InstallationRecoveryRequired(OSError):
    """Installation backups could not all be restored automatically."""


@contextlib.contextmanager
def _installation_stage(project_root: Path):
    stage = Path(tempfile.mkdtemp(prefix=".hub-stage-", dir=project_root))
    try:
        yield stage
    except InstallationRecoveryRequired:
        raise
    except BaseException:
        shutil.rmtree(stage)
        raise
    else:
        shutil.rmtree(stage)


def install_items(
    items: list[dict[str, Any]],
    target: str,
    project_root: Path,
    copy_mode: bool,
    clean: bool,
    state_fields: dict[str, Any] | None = None,
    *,
    state_file: Path | None = None,
    lock_file: Path | None = None,
    skip_conflicts: bool = False,
    report: dict[str, Any] | None = None,
) -> dict[str, int]:
    """Install items under project_root.

    state_file/lock_file relocate the ownership records (global installs keep them inside the hub, not in $HOME).
    skip_conflicts leaves unmanaged or user-modified destinations untouched and lists them in report["skipped"]
    instead of aborting the whole installation.
    """
    targets = parse_targets(target)
    project_root = project_root.resolve()
    project_root.mkdir(parents=True, exist_ok=True)
    state_path = state_file or project_path(project_root, Path(".hub-state.json"))
    lock_path = lock_file or project_path(project_root, Path(".hub-install.lock"))
    skipped: list[str] = []
    with private_file_lock(lock_path), _installation_stage(project_root) as root:
        state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
        records = state.get("files", {})
        plan = _plan_installation(items, targets, records)
        if items and not plan:
            raise ValueError("None of the selected targets support these items.")
        legacy = state.get("legacy_installation")
        if legacy is None and "files" not in state and state.get("target"):
            legacy = {"target": state["target"], "items": state.get("items", [])}
            if state.get("active_packs"):
                legacy["items"] = [*legacy["items"], ROUTER_ID]
            state["legacy_installation"] = legacy
        legacy_items = set(legacy["items"]) if legacy else set()
        legacy_targets = parse_targets(legacy["target"]) if legacy else []
        updates: dict[Path, Path | None] = {}
        installed = {key: set() for key in ("skills", "agents", "commands", "rules")}
        next_records = dict(records)
        for index, (relative, (it, owners)) in enumerate(plan.items()):
            dest = project_path(project_root, relative, allow_leaf_symlink=True)
            key = relative.as_posix()
            record = records.get(key, {})
            staged = root / str(index)
            _stage_item(it, relative, staged, copy_mode)
            expected = _file_fingerprint(staged)
            current = _file_fingerprint(dest)
            managed = current is not None and current == record.get("fingerprint")
            if current is not None and current != expected and not managed:
                if skip_conflicts:
                    skipped.append(key)
                    continue
                raise ValueError(f"Destination already contains unmanaged or modified content: {relative}")
            if current != expected:
                updates[dest] = staged
            legacy_owners = set()
            if current == expected and it["id"] in legacy_items:
                legacy_owners = {t for t in legacy_targets if relative in _install_destinations(it, t)}
            if managed or current is None or legacy_owners:
                next_records[key] = {
                    "id": it["id"], "fingerprint": expected,
                    "targets": sorted(owners.union(record.get("targets", []), legacy_owners)),
                }
            if clean and "codex" in owners and "codex" in legacy_targets and it["id"] in legacy_items:
                if it["type"] == "skill":
                    legacy = project_path(project_root, Path(".codex/skills") / it["slug"], allow_leaf_symlink=True)
                    if _file_fingerprint(legacy) == expected:
                        updates[legacy] = None
            installed[it["type"] + "s"].add(it["id"])

        if clean:
            for key, record in records.items():
                relative = Path(key)
                if relative in plan or record.get("id") == ROUTER_ID or not set(targets).intersection(record.get("targets", [])):
                    continue
                dest = project_path(project_root, relative, allow_leaf_symlink=True)
                if not all(_managed_record_target(relative, record["id"], t) for t in record["targets"]):
                    raise ValueError(f"Invalid managed destination in state: {relative}")
                remaining = set(record["targets"]).difference(targets)
                if remaining:
                    next_records[key] = {**record, "targets": sorted(remaining)}
                else:
                    next_records.pop(key)
                    if _file_fingerprint(dest) == record.get("fingerprint"):
                        updates[dest] = None

        plugin_path = Path(".agents/plugins/skills-hub-agents/plugin.json")
        if any(path.parent == plugin_path.parent / "agents" for path in plan):
            manifest = project_path(project_root, plugin_path)
            if not manifest.exists():
                staged = root / "plugin.json"
                staged.write_text(json.dumps({
                    "name": "skills-hub-agents", "displayName": "PlaybookRelay Specialist Agents",
                    "version": "1.0.0", "description": "Specialist subagents installed by PlaybookRelay.",
                }, indent=2) + "\n", encoding="utf-8")
                updates[manifest] = staged

        counts = {kind: len(ids) for kind, ids in installed.items()}
        if state_fields is not None:
            state.update(state_fields, installed_count=sum(counts.values()), counts=counts)
        state["files"] = next_records
        staged_state = root / "state.json"
        staged_state.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
        updates[state_path] = staged_state

        applied: list[tuple[Path, Path | None]] = []
        try:
            for index, (dest, staged) in enumerate(updates.items()):
                dest.parent.mkdir(parents=True, exist_ok=True)
                backup = None
                if dest.exists() or dest.is_symlink():
                    backup = root / f"backup-{index}"
                    dest.replace(backup)
                applied.append((dest, backup))
                if staged is not None:
                    staged.replace(dest)
        except (OSError, KeyboardInterrupt) as error:
            failed_restores = []
            for index, (dest, backup) in enumerate(reversed(applied)):
                try:
                    if dest.exists() or dest.is_symlink():
                        dest.replace(root / f"rollback-{index}")
                    if backup is not None:
                        backup.replace(dest)
                except OSError:
                    failed_restores.append(dest.relative_to(project_root).as_posix())
            if failed_restores:
                paths = ", ".join(failed_restores)
                raise InstallationRecoveryRequired(
                    f"Could not restore {paths}. Backups retained in {root}."
                ) from error
            raise
    if report is not None:
        report["skipped"] = skipped
    return counts


def activate_packs(
    pack_names: list[str],
    target: str,
    project_root: Path,
    copy_mode: bool = True,
    clean: bool = False,
    deploy_router: bool = False,
    conn: sqlite3.Connection | None = None,
    item_filter: Any = None,
    **install_options: Any,
) -> tuple[list[dict[str, Any]], dict[str, int], list[str]]:
    """Shared pack resolution + installation + .hub-state.json update used by CLI and MCP."""
    if not pack_names:
        raise ValueError("Select at least one pack.")
    packs = load_packs()
    for pn in pack_names:
        if pn not in packs:
            raise ValueError(f"Unknown pack: {pn}. Available: {', '.join(packs.keys())}")

    own_conn = conn is None
    if own_conn:
        conn = open_index_db()
    try:
        selected_ids: list[str] = []
        for pn in pack_names:
            for item_id in packs[pn]["items"]:
                if item_id not in selected_ids:
                    selected_ids.append(item_id)

        resolved: list[dict[str, Any]] = []
        missing: list[str] = []
        for iid in selected_ids:
            found = resolve_item_sqlite(conn, iid)
            if found and found["id"].casefold() == iid.casefold():
                resolved.append(found)
            else:
                missing.append(iid)
    finally:
        if own_conn and conn is not None:
            conn.close()

    if missing:
        raise ValueError(f"Unresolved pack items: {', '.join(missing)}")

    requested = [it for it in resolved if item_filter is None or item_filter(it)]
    ensure_repos({it["repo"] for it in requested if str(it.get("path", "")).startswith("sources/")})  # fresh clones hold no upstream
    if deploy_router and not any(it["slug"] == "playbook-relay-router" and it["type"] == "skill" for it in requested):
        router = resolve_router()
        if router is not None:
            requested.append(router)
    counts = install_items(
        requested, target, project_root, copy_mode, clean,
        state_fields={"active_packs": pack_names, "target": target, "items": [it["id"] for it in requested]},
        **install_options,
    )
    return resolved, counts, missing


def resolve_router() -> dict[str, Any] | None:
    relative = "skills/playbook-relay-router/SKILL.md"
    if not (ROOT / relative).is_file():
        return None
    return {
        "id": ROUTER_ID, "type": "skill", "slug": "playbook-relay-router",
        "repo": "hub/token-suite", "path": relative, "dir_path": str(Path(relative).parent),
        "description": "Find Hub skills, agents, commands and packs.",
    }



def warn_untrusted_packs(pack_names: list[str]) -> None:
    with contextlib.closing(open_index_db()) as conn:
        ids = [i for name in pack_names for i in load_packs().get(name, {}).get("items", [])]
        found = [resolve_item_sqlite(conn, i) for i in dict.fromkeys(ids)]
    risky = untrusted_items([f for f in found if f])
    if risky:
        print(f"Warning: {len(risky)} trust tier 3 item(s) in these packs (unvetted community content): "
              + ", ".join(it["slug"] for it in risky[:6]) + (" ..." if len(risky) > 6 else ""), file=sys.stderr)


def cmd_activate(args: argparse.Namespace) -> None:
    pack_names = [p.strip() for p in args.packs.split(",") if p.strip()]
    project_root = Path(args.project).resolve() if args.project else ROOT
    copy_mode = args.copy
    try:
        _, counts, missing = activate_packs(
            pack_names,
            target=args.target,
            project_root=project_root,
            copy_mode=copy_mode,
            clean=args.clean,
        )
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)

    print(f"Activated packs [{', '.join(pack_names)}] -> {project_root} (target={args.target}, mode={'copy' if copy_mode else 'symlink (live)'})")
    warn_untrusted_packs(pack_names)
    print(f"Installed: {counts['skills']} skills, {counts['agents']} agents, {counts['commands']} commands, {counts['rules']} rules")
    if missing:
        print(f"Warning - unresolved IDs: {missing}", file=sys.stderr)


def cmd_install(args: argparse.Namespace) -> None:
    conn = open_index_db()
    it = resolve_item_sqlite(conn, args.item)
    if it:
        note_ambiguous_slug(conn, it, args.item)
    conn.close()
    if not it:
        print(f"Item not found: {args.item}", file=sys.stderr)
        sys.exit(1)
    if untrusted_items([it]) and not args.allow_untrusted:
        print(f"{it['id']} is trust tier 3 (unvetted community content, license={repo_license(it['repo'])}). "
              "Review it with `playbook-relay show` and re-run with --allow-untrusted to install anyway.", file=sys.stderr)
        sys.exit(1)

    project_root = Path(args.project).resolve() if args.project else ROOT
    copy_mode = args.copy
    counts = install_items([it], target=args.target, project_root=project_root, copy_mode=copy_mode, clean=False)
    print(f"Installed {it['id']} -> {project_root} (target={args.target}): {counts}")


def repo_fetched(repo_id: str) -> bool:
    """False only for a manifest repository that has not been cloned yet (it is fetched on demand)."""
    try:
        for repo in json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))["repositories"]:
            if repo["id"] == repo_id:
                return (ROOT / repo["local_path"] / ".git").exists()
    except (OSError, ValueError, KeyError):
        pass
    return True


def overridden_packs() -> list[str]:
    """Describe public packs that the private overlay redefines. The overlay wins, so editing the public pack changes nothing here."""
    with open(PACKS_PATH, "r", encoding="utf-8") as f:
        public = json.load(f)["packs"]
    lines = []
    for name, pack in relay_private.extra_packs().items():
        if name in public:
            mine, theirs = set(pack.get("items", [])), set(public[name].get("items", []))
            if mine != theirs:
                lines.append(f"pack '{name}': private overlay replaces the public pack ({len(mine - theirs)} items added, "
                             f"{len(theirs - mine)} removed); to change what is installed here, edit the overlay's packs.json")
    return lines


def pack_issues(packs: dict[str, Any], conn: sqlite3.Connection) -> list[str]:
    issues = []
    checked = set()
    for name, pack in packs.items():
        for item_id in pack["items"]:
            if item_id in checked:
                continue
            checked.add(item_id)
            it = resolve_item_sqlite(conn, item_id)
            if it is None or it["id"].casefold() != item_id.casefold():
                issues.append(f"{name}: unresolved item {item_id}")
                continue
            try:
                if not source_path(it["path"]).is_file() and not repo_fetched(it["repo"]):
                    continue  # upstream not cloned yet: fetched on first use
                if not source_path(it["path"]).is_file():
                    issues.append(f"{name}: missing source for {item_id}: {it['path']}")
                elif it["type"] == "skill" and not source_path(it["dir_path"]).is_dir():
                    issues.append(f"{name}: missing directory for {item_id}: {it['dir_path']}")
            except ValueError as exc:
                issues.append(f"{name}: {exc}")
    return issues


def cmd_verify_packs(_: argparse.Namespace) -> None:
    with contextlib.closing(open_index_db()) as conn:
        packs = load_packs()
        total_items = conn.execute("SELECT COUNT(*) FROM items").fetchone()[0]
        issues = pack_issues(packs, conn)
    if issues:
        for issue in issues:
            print(f"[FAIL] {issue}", file=sys.stderr)
        sys.exit(1)
    print(f"All {len(packs)} packs verified against catalog and source files ({total_items} catalog items).")


def cmd_index(_: argparse.Namespace) -> None:
    info = build_all_indexes()
    print(json.dumps(info, indent=2))


def build_budget_report(project_root: Path, target_str: str = "all") -> dict[str, Any]:
    selected = parse_targets(target_str)
    report: dict[str, Any] = {"project": str(project_root), "targets": {}}

    for tgt in selected:
        spec = AI_TARGETS[tgt]
        base = project_root / spec["dot"]
        root_doc = project_root / spec["doc"]
        startup_chars = len(root_doc.read_text(encoding="utf-8", errors="ignore")) if root_doc.is_file() else 0

        skills_dir = project_root / _skill_location(tgt)
        skill_rows: list[dict[str, Any]] = []
        pool_chars = 0
        total_disk_bytes = 0
        if skills_dir.is_dir():
            for sd in sorted(skills_dir.iterdir()):
                if not sd.is_dir():
                    continue
                sm = sd / "SKILL.md"
                sz_dir = sum(f.stat().st_size for f in sd.rglob("*") if f.is_file())
                total_disk_bytes += sz_dir
                if not sm.is_file():
                    continue
                txt = sm.read_text(encoding="utf-8", errors="ignore")
                meta, _ = parse_agent_frontmatter(txt)
                meta_desc = str(meta.get("description") or "")
                startup_chars += len(sd.name) + len(meta_desc) + 24
                pool_chars += len(txt)
                skill_rows.append({
                    "name": sd.name,
                    "skill_md_bytes": len(txt),
                    "est_full_tokens": max(1, len(txt) // 4),
                    "est_meta_tokens": max(1, (len(sd.name) + len(meta_desc) + 24) // 4),
                    "dir_bytes": sz_dir,
                })

        if "rule_dir" in spec:
            rdir = base / spec["rule_dir"]
            if rdir.is_dir():
                for rf in sorted(rdir.iterdir()):
                    if rf.suffix in (".md", ".mdc") and rf.is_file():
                        rtxt = rf.read_text(encoding="utf-8", errors="ignore")
                        startup_chars += len(rtxt)
                        pool_chars += len(rtxt)

        skill_rows.sort(key=lambda x: -x["skill_md_bytes"])
        report["targets"][tgt] = {
            "active_skills": len(skill_rows),
            "est_startup_tokens": max(0, startup_chars // 4),
            "est_full_skill_pool_tokens": max(0, pool_chars // 4),
            "skills_disk_mb": round(total_disk_bytes / (1024 * 1024), 2),
            "top_heavy_skills": skill_rows[:5],
        }
    return report


def cmd_budget(args: argparse.Namespace) -> None:
    """Audit active skill/agent/rule token footprint across any supported AI targets."""
    project_root = Path(args.project).resolve() if getattr(args, "project", None) else ROOT
    report = build_budget_report(project_root, args.target)

    if getattr(args, "json", False):
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return

    print(f"Token Budget Audit -> {project_root}\n")
    for tgt, info in report["targets"].items():
        print(
            f"[{tgt:<11}] {info['active_skills']:>2} active skills | "
            f"startup_meta≈{info['est_startup_tokens']:>5,} tok/turn | "
            f"full_SKILL_pool≈{info['est_full_skill_pool_tokens']:>7,} tok | "
            f"disk={info['skills_disk_mb']:.2f} MB"
        )
        if info["top_heavy_skills"]:
            heavy = ", ".join(f"{r['name']}(~{r['est_full_tokens']:,}t)" for r in info["top_heavy_skills"][:4])
            print(f"             heaviest: {heavy}")
    print("\nTips:")
    print("  - Ultra-lean context: `playbook-relay activate core-lean --target all --clean`")
    print("  - Compact CLI lookups (-55-65% tokens): `playbook-relay recommend \"<task>\" --toon`")
    print("  - Section-only inspect: `playbook-relay show <id> --outline` then `--lines START:END`")


def detect_workspace_context(project_dir: Path | None = None) -> dict[str, Any]:
    """Detect non-sensitive workspace stack & guide files to ground brief prompts before execution."""
    base = (project_dir or Path.cwd()).resolve()
    if not base.is_dir():
        return {"root": str(base), "guides": [], "stack": []}
    guides = [name for name in ("AGENTS.md", "CLAUDE.md", "GEMINI.md", "DESIGN.md", "README.md") if (base / name).is_file()]
    stack: list[str] = []
    pkg_file = base / "package.json"
    if pkg_file.is_file():
        try:
            pkg = json.loads(pkg_file.read_text(encoding="utf-8", errors="ignore"))
            deps = {**pkg.get("dependencies", {}), **pkg.get("devDependencies", {})}
            known = [k for k in ("next", "react", "vue", "svelte", "typescript", "tailwindcss", "prisma", "playwright", "vitest", "jest") if k in deps]
            stack.append("Node.js/JS" + (f" ({', '.join(known[:6])})" if known else ""))
        except (OSError, ValueError):
            stack.append("Node.js")
    if (base / "pyproject.toml").is_file() or (base / "requirements.txt").is_file():
        stack.append("Python")
    for marker, label in (("go.mod", "Go"), ("Cargo.toml", "Rust"), ("build.gradle", "JVM/Gradle"), ("pom.xml", "Java/Maven")):
        if (base / marker).is_file():
            stack.append(label)
    return {"root": str(base), "guides": guides, "stack": stack}


def compile_prompt_text(
    problem: str,
    limit: int = 3,
    compact: bool = False,
    conn: sqlite3.Connection | None = None,
    project_dir: Path | None = None,
) -> str:
    """Analyze a brief request, ground it in workspace stack/playbook plan, and compile an execution-ready prompt."""
    import hub_plan
    own_conn = conn is None
    if own_conn:
        conn = open_index_db()
    try:
        packs = load_packs()
        tokens = expand_tokens(problem)
        scored = hybrid_query_sqlite(conn, problem, tokens, candidate_limit=300)
        top_skills, top_agents, _, _, pack_hits = bucket_recommendations(scored, tokens, packs, max(limit, 3))
        plan = hub_plan.make_plan(conn, problem, "brief" if compact else "standard", record=False)
    finally:
        if own_conn and conn is not None:
            conn.close()

    ctx = detect_workspace_context(project_dir)
    selected = [*top_agents[:1], *top_skills[:limit]]
    max_per_item = 1400 if compact else 3600
    stack_line = ", ".join(ctx["stack"]) if ctx["stack"] else "Not detected (inspect target directory first)"
    guides_line = ", ".join(ctx["guides"]) if ctx["guides"] else "None at root"
    packs_line = ", ".join(p[1] for p in pack_hits[:3]) if pack_hits else "core-lean"

    sections = [
        "# AI Specialist Role & Refined Execution Prompt",
        f"> Raw User Request: {problem}",
        "",
        "## Auto-Analyzed Intent & Refined Brief",
        f"- **Inferred Intent Keywords**: {', '.join(tokens[:12]) if tokens else problem}",
        f"- **Workspace Stack**: {stack_line} (guides: {guides_line})",
        f"- **Confidence & Packs**: `{plan.get('confidence', 'medium')}` | suggested packs: `{packs_line}`",
        "- **Operating Directive**: First inspect exact relevant files/configs in the workspace before changing anything. Do not guess unverified behavior; if scope, choices, or risks remain unclear, STOP and ask concise clarifying questions first.",
    ]
    if plan.get("clarify"):
        sections.append(f"- **Clarification Needed First**: {plan['clarify']}")
    card = plan.get("primary") if plan.get("confidence") != "low" else None  # a low-confidence match is not a plan to follow
    if card and card.get("steps"):
        sections.extend(["", "## Structured Execution Plan", *(f"{i}. {s['text']}" for i, s in enumerate(card["steps"], 1))])
    verify_items = (card.get("verify") if card and card.get("verify") else hub_plan.GENERIC_VERIFY)
    sections.extend(["", "## Objective Verification Gate", *(f"- {v}" for v in verify_items[:4])])

    for _, _, _, it in selected:
        fpath = source_path(it["path"])
        if not fpath.is_file():
            continue
        raw = fpath.read_text(encoding="utf-8", errors="ignore")
        _, body = parse_agent_frontmatter(raw)
        snippet = body.strip()[:max_per_item]
        if len(body.strip()) > max_per_item:
            snippet += "\n... (truncated for prompt budget)"
        sections.extend(["", f"## [{it['type'].upper()}] {it['name']} (`{it['id']}`)", "", snippet])

    text = "\n".join(sections)
    est = max(1, len(text) // 4)
    return f"<!-- Compiled by PlaybookRelay | est_tokens≈{est:,} -->\n" + text


def cmd_prompt(args: argparse.Namespace) -> None:
    proj = Path(args.project).resolve() if getattr(args, "project", None) else Path.cwd()
    prompt_text = compile_prompt_text(args.problem, limit=args.limit, compact=args.compact, project_dir=proj)
    if args.copy:
        try:
            subprocess.run(["pbcopy"], input=prompt_text.encode("utf-8"), check=True)
            print(f"Copied prompt ({len(prompt_text):,} chars, ~{len(prompt_text)//4:,} tokens) to clipboard via pbcopy.", file=sys.stderr)
        except Exception as exc:
            print(f"Clipboard copy failed ({exc}); printing to stdout.", file=sys.stderr)
    print(prompt_text)


def cmd_bundle(args: argparse.Namespace) -> None:
    """Compile packs or item IDs into one clean Markdown knowledge bundle for Custom GPTs / Claude Projects / Gems."""
    conn = open_index_db()
    packs = load_packs()
    target_ids: list[str] = []
    for token in (t.strip() for t in args.sources.split(",") if t.strip()):
        if token in packs:
            for iid in packs[token]["items"]:
                if iid not in target_ids:
                    target_ids.append(iid)
        else:
            target_ids.append(token)

    items = [x for x in (resolve_item_sqlite(conn, iid) for iid in target_ids) if x]
    conn.close()
    if not items:
        print("No matching packs or items found to bundle.", file=sys.stderr)
        sys.exit(1)

    max_chars = args.max_chars
    heading = f"# Unified Knowledge Bundle ({args.sources})\n\n"

    def header(count: int) -> str:
        return heading + f"> {count} items from PlaybookRelay.\n\n## Table of Contents\n"

    # Reserve the largest possible header and keep the contents and sections in sync.
    remaining = max_chars - len(header(len(items)))
    excerpt_cap = max(240, max_chars // len(items))
    entries, blocks = [], []
    for it in items:
        raw = source_path(it["path"]).read_text(encoding="utf-8", errors="ignore")
        _, body = parse_agent_frontmatter(raw)
        body = body.strip()
        if not body:
            continue
        entry = f"- `{it['id']}` ({it['stars']:,}★) — {it['description'][:100]}\n"
        block = f"\n---\n\n## [{it['type'].upper()}] {it['name']} (`{it['id']}`)\n\n"
        available = remaining - len(entry) - len(block) - 1
        if available < min(100, len(body)):
            continue
        excerpt = body[:min(available, excerpt_cap)]
        entries.append(entry)
        blocks.append(block + excerpt + "\n")
        remaining -= len(entry) + len(blocks[-1])
        if remaining <= 0:
            break
    if not entries:
        raise ValueError(f"No item content fits in the {max_chars}-character bundle.")
    out_text = header(len(entries)) + "".join(entries + blocks)
    est_tok = max(1, len(out_text) // 4)
    if args.output:
        out_path = Path(args.output).resolve()
        out_path.write_text(out_text, encoding="utf-8")
        print(f"Wrote bundle ({len(entries)} of {len(items)} items, {len(out_text):,} chars, ~{est_tok:,} tokens) -> {out_path}")
    else:
        sys.stdout.write(out_text)


def install_global_cli() -> Path | None:
    """Link `playbook-relay` (and the short alias `pbr`) onto PATH; repoint a legacy `hub` link made by earlier versions."""
    target = ROOT / "playbook-relay"
    if relay_private.env("PLAYBOOK_RELAY_HOME", "HUB_HOME"):
        return None  # a rehearsal HOME must never change the real PATH
    for candidate_dir in (Path("/opt/homebrew/bin"), Path.home() / ".local" / "bin", Path("/usr/local/bin")):
        in_home = candidate_dir == Path.home() / ".local" / "bin"
        if not candidate_dir.exists() and not in_home:
            continue  # never invent /opt/homebrew/bin or /usr/local/bin (a root shell on Linux would create a dead directory)
        parent = candidate_dir
        while not parent.exists() and parent != parent.parent:
            parent = parent.parent  # ~/.local may not exist yet on a fresh account
        if not os.access(parent, os.W_OK):
            continue
        candidate_dir.mkdir(parents=True, exist_ok=True)
        linked = None
        for name in ("playbook-relay", "pbr"):
            dst = candidate_dir / name
            if dst.is_symlink() and dst.resolve() == target.resolve():
                linked = linked or dst
                continue
            if dst.is_symlink():
                other = dst.resolve()
                if other.exists() and other != target.resolve() and other.name == "playbook-relay":
                    print(f"  {dst} already points at another checkout ({other.parent}); left alone. "
                          f"Switch with: ln -sfn {target} {dst}", file=sys.stderr)
                    linked = linked or dst
                    continue  # never take over a link that works for another checkout
                dst.unlink()
            elif dst.exists():
                continue  # someone else's executable: never overwrite
            os.symlink(target, dst)
            linked = linked or dst
        legacy = candidate_dir / "hub"
        if legacy.is_symlink() and os.readlink(legacy) == str(ROOT / "hub"):
            legacy.unlink()
            os.symlink(target, legacy)  # keep the old command working on this machine
        if linked:
            return linked
    return None


def uninstall_global_cli() -> list[Path]:
    """Remove the PATH links `install_global_cli` made, but only those that point at this checkout."""
    target = ROOT / "playbook-relay"
    if relay_private.env("PLAYBOOK_RELAY_HOME", "HUB_HOME"):
        return []
    removed = []
    for directory in (Path("/opt/homebrew/bin"), Path.home() / ".local" / "bin", Path("/usr/local/bin")):
        for name in ("playbook-relay", "pbr", "hub"):
            link = directory / name
            if link.is_symlink() and os.readlink(link) in (str(target), str(ROOT / "hub")):
                try:
                    link.unlink()
                    removed.append(link)
                except OSError:
                    pass
    return removed


def _bridge_updates(project_root: Path, targets: list[str]) -> dict[Path, str]:
    body = (
        "# PlaybookRelay — Universal AI Instructions\n\n"
        f"This workspace connects to the PlaybookRelay ({ROOT}).\n\n"
        "## Token-Optimal Lookup Protocol\n"
        '1. Use `playbook-relay recommend "<task>" --toon` to find relevant workflows.\n'
        "2. Inspect skills with `playbook-relay show <id> --outline` and `playbook-relay show <id> --lines 1:120`.\n"
        "3. Audit workspace token overhead with `playbook-relay budget`.\n"
    )
    start = "<!-- skills-hub:begin -->"
    end = "<!-- skills-hub:end -->"
    managed_block = f"{start}\n{body}{end}\n"
    bridge_targets = {
        "cursor": (".cursor/rules/skills-hub.mdc",
                   "---\ndescription: PlaybookRelay lookup protocol\nalwaysApply: true\n---\n\n"),
        "windsurf": (".windsurf/rules/skills-hub.md", ""),
        "copilot": (".github/copilot-instructions.md", ""),
        "roo": (".clinerules/skills-hub.md", ""),
    }
    updates = {}
    for target in targets:
        if target not in bridge_targets:
            continue
        relative, prefix = bridge_targets[target]
        path = project_path(project_root, Path(relative))
        old_bytes = path.read_bytes() if path.exists() else b""
        old = old_bytes.decode("utf-8")
        start_at, end_at = old.find(start), old.find(end)
        if start_at >= 0 and end_at >= start_at:
            tail = old[end_at + len(end):].removeprefix("\r\n").removeprefix("\n")
            result = old[:start_at] + managed_block + tail
        elif start_at >= 0 or end_at >= 0:
            raise ValueError(f"Invalid managed bridge markers in {relative}")
        else:
            if old:
                separator = "\n" if old.endswith("\n") else "\n\n"
                result = old + separator + managed_block
            else:
                result = prefix + managed_block
        updates[path] = result
    return updates


def write_universal_ai_bridge_files(project_root: Path, targets: list[str]) -> list[str]:
    updates = _bridge_updates(project_root, targets)
    for path, content in updates.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_text(path, content)
    return [path.relative_to(project_root).as_posix() for path in updates]


def cmd_setup_ai(args: argparse.Namespace) -> None:
    """One-command setup to enable this Hub across ALL supported AI coding tools & global CLI."""
    project_root = Path(args.project).resolve() if getattr(args, "project", None) else ROOT
    pack_names = [p.strip() for p in args.packs.split(",") if p.strip()]
    targets = parse_targets(args.target)
    try:
        if args.bridges:
            _bridge_updates(project_root, targets)
        _, counts, _ = activate_packs(
            pack_names,
            target=args.target,
            project_root=project_root,
            copy_mode=args.copy,
            clean=args.clean,
            deploy_router=True,
        )
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)

    bridges = write_universal_ai_bridge_files(project_root, targets) if args.bridges else []
    cli_path = install_global_cli() if args.install_cli else None
    print(f"Setup complete for {len(targets)} AI target(s): {', '.join(targets)}")
    print(f"  Project : {project_root}")
    print(f"  Packs   : {', '.join(pack_names)} -> {counts}")
    if bridges:
        print(f"  Bridges : {', '.join(bridges)}")
    if cli_path:
        print(f"  Global CLI: {cli_path} -> {ROOT / 'playbook-relay'}")


def cmd_mcp_config(_: argparse.Namespace) -> None:
    hub_bin = str(ROOT / "playbook-relay")
    print("# 1. Antigravity / Claude Code / Claude Desktop / Cursor / Windsurf / Gemini CLI / VS Code (JSON):")
    cfg = {
        "mcpServers": {
            "playbook-relay": {
                "command": hub_bin,
                "args": ["mcp"],
            }
        }
    }
    print(json.dumps(cfg, indent=2))
    print("\n# 2. OpenAI Codex CLI (~/.codex/config.toml):")
    print(f'[mcp_servers.playbook_relay]\ncommand = "{hub_bin}"\nargs = ["mcp"]')


def cmd_mcp(args: argparse.Namespace) -> None:
    from hub_mcp import serve_mcp
    serve_mcp(Path(args.workspace).resolve() if args.workspace else ROOT)


def cmd_serve(args: argparse.Namespace) -> None:
    from hub_server import run_server
    run_server(host=args.host, port=args.port)


def cmd_doctor(args: argparse.Namespace) -> None:
    """Verify health of repos, SQLite FTS5/Vector DB, packs, global install, and active AI configs."""
    issues: list[str] = []
    print("PlaybookRelay — Doctor\n")

    # 1. Python & SQLite FTS5
    try:
        c = sqlite3.connect(":memory:")
        c.execute("CREATE VIRTUAL TABLE t USING fts5(x)")
        c.close()
        print(f"  [OK] Python {sys.version.split()[0]} + SQLite {sqlite3.sqlite_version} (FTS5 enabled)")
    except Exception as exc:
        issues.append(f"SQLite FTS5 check failed: {exc}")
        print(f"  [FAIL] SQLite FTS5: {exc}")

    # 2. Global CLI in PATH
    global_hub = shutil.which("playbook-relay")
    if global_hub:
        print(f"  [OK] Global CLI on PATH: {global_hub}")
    elif getattr(args, "fix", False):
        installed = install_global_cli()
        if installed:
            print(f"  [FIXED] Linked global CLI: {installed}")
        else:
            issues.append("Global `hub` not on PATH (run `playbook-relay setup-ai --install-cli`)")
            print("  [WARN] Global `hub` not in PATH")
    else:
        print("  [WARN] `hub` not in global PATH (fix with: `playbook-relay setup-ai --install-cli` or `playbook-relay doctor --fix`)")

    # 3. Check artifacts without creating them during a diagnostic run.
    files = (CATALOG_PATH, INDEX_DB_PATH, ROOT / "catalog/INDEX_MAP.md", ROOT / "catalog/index_map.json")
    stale = (
        CATALOG_PATH.is_file() and INDEX_DB_PATH.is_file()
        and CATALOG_PATH.stat().st_mtime_ns > INDEX_DB_PATH.stat().st_mtime_ns
    )
    if args.fix and (stale or any(not fp.is_file() for fp in files)):
        if CATALOG_PATH.is_file():
            build_all_indexes()
        else:
            _rebuild_catalog()
        stale = False
        print("  [FIXED] Rebuilt catalog index files")
    for fp in files:
        if fp.is_file():
            print(f"  [OK] {fp.relative_to(ROOT)} ({fp.stat().st_size:,} bytes)")
        else:
            issues.append(f"Missing {fp.relative_to(ROOT)}")
            print(f"  [FAIL] {issues[-1]}")
    if stale:
        issues.append("catalog/hub_index.db is older than catalog/catalog.json")
        print(f"  [FAIL] {issues[-1]} (run `playbook-relay index`)")

    # 4. Check source checkouts and the contents referenced by every pack.
    repos = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))["repositories"]
    present = [r["id"] for r in repos if (source_path(r["local_path"]) / ".git").exists()]
    print(f"  [OK] {len(present)}/{len(repos)} upstream repositories on disk"
          + ("" if len(present) == len(repos) else " (the rest are fetched on demand; `playbook-relay sync --new-only` fetches all)"))

    if INDEX_DB_PATH.is_file():
        try:
            with contextlib.closing(open_index_db(allow_rebuild=False)) as conn:
                check = conn.execute("PRAGMA quick_check").fetchone()[0]
                if check != "ok":
                    issues.append(f"SQLite quick_check: {check}")
                    print(f"  [FAIL] {issues[-1]}")
                packs = load_packs()
                broken_packs = pack_issues(packs, conn)
            if broken_packs:
                issues.extend(broken_packs)
                print(f"  [FAIL] {len(broken_packs)} broken pack references: {broken_packs[:5]}")
            else:
                print(f"  [OK] All {len(packs)} packs verified against catalog and source files")
            for line in overridden_packs():
                print(f"  [INFO] {line}")
        except sqlite3.Error as exc:
            issues.append(f"Index database: {exc}")
            print(f"  [FAIL] {issues[-1]}")

    import hub_schedule
    report = hub_schedule.report_path()
    if report.is_file():
        first = (report.read_text(encoding="utf-8").splitlines() or [""])[0]
        age = (time.time() - report.stat().st_mtime) / 86400
        print(f"  [{'WARN' if age > 14 else 'OK'}] Last upstream check {age:.0f} days ago: {first}")
    else:
        print("  [WARN] No upstream check yet (run `playbook-relay update --check`, or `playbook-relay schedule install` for a weekly one)")

    import hub_hooks
    for name in hub_hooks.detect_tools():
        print("  " + hub_hooks.status_one(hub_hooks.ADAPTERS[name]).replace(f"[{name}] ", f"[INFO] {name} ") + "  (enable: `playbook-relay hooks install`)")

    import hub_global
    global_lines, global_issues = hub_global.global_status()
    print("\n".join(global_lines))
    issues.extend(global_issues)

    if issues:
        print(f"\nDoctor finished with {len(issues)} issue(s).")
        sys.exit(1)
    print("\nDoctor passed cleanly with 0 issues.")


def _resolve_or_exit(target: str) -> dict[str, Any]:
    with contextlib.closing(open_index_db()) as conn:
        it = resolve_item_sqlite(conn, target)
    if not it:
        print(f"Item not found: {target}", file=sys.stderr)
        sys.exit(1)
    return it


def cmd_plan(args: argparse.Namespace) -> None:
    import hub_plan
    with contextlib.closing(open_index_db()) as conn:
        plan = hub_plan.make_plan(conn, args.problem, args.detail, record=not args.no_log)
    if args.json:
        print(json.dumps(plan, indent=2, ensure_ascii=False, default=list))
    else:
        print(hub_plan.render_plan(plan, args.max_tokens))


def cmd_feedback(args: argparse.Namespace) -> None:
    import hub_learn
    if args.miss:
        hub_learn.record("miss", query=args.miss, note=args.note or "")
        print("Recorded gap. See `playbook-relay learn-report`.")
        return
    if not args.item or args.verdict not in ("good", "bad"):
        print("Usage: playbook-relay feedback <id> good|bad [--query TASK] [--note TEXT]   or   playbook-relay feedback --miss TASK", file=sys.stderr)
        sys.exit(1)
    it = _resolve_or_exit(args.item)
    hub_learn.record("feedback", id=it["id"], verdict=args.verdict, query=args.query or "", note=args.note or "")
    print(f"Recorded {args.verdict} for {it['id']}. Future rankings for similar tasks will reflect it.")


def cmd_scaffold_skill(args: argparse.Namespace) -> None:
    """Create a draft skill in skills/ for a task nothing covered. A stronger model or a human fills it in."""
    import hub_learn
    task = args.task
    if args.from_gap is not None:
        gaps = hub_learn.gaps()
        if not 1 <= args.from_gap <= len(gaps):
            print(f"No gap #{args.from_gap}. Gaps: " + ("; ".join(f"{i}. {g}" for i, g in enumerate(gaps, 1)) or "none"), file=sys.stderr)
            sys.exit(1)
        task = gaps[args.from_gap - 1]
    if not task:
        print("Give --task \"<what the skill is for>\" or --from-gap N (see `playbook-relay learn-report`).", file=sys.stderr)
        sys.exit(1)
    slug = re.sub(r"[^a-z0-9]+", "-", (args.name or task).lower()).strip("-")[:48]
    if not slug:
        print("Cannot derive a skill name; pass --name.", file=sys.stderr)
        sys.exit(1)
    target = ROOT / "skills" / slug / "SKILL.md"
    if target.exists():
        print(f"{target.relative_to(ROOT)} already exists; not overwriting.", file=sys.stderr)
        sys.exit(1)
    target.parent.mkdir(parents=True)
    description = json.dumps(f"Use when {task.rstrip('.')}. TODO: add trigger words the user would say.", ensure_ascii=False)
    atomic_write_text(target, (
        f"---\nname: {slug}\ndescription: {description}\n---\n\n"
        "<!-- hub:draft: fill in every section with real, verified steps, then delete this line -->\n\n"
        f"# {slug.replace('-', ' ').title()}\n\n## When to use\n- {task}\n\n## Workflow\n"
        "1. TODO: first concrete action, with the exact command\n2. TODO: next action\n3. TODO: how to confirm it worked\n\n"
        "## Common pitfalls\n- TODO: what goes wrong and how to avoid it\n\n## Verification\n"
        "- TODO: a command or check whose output proves the task is done\n"))
    print(f"Created draft {target.relative_to(ROOT)}. It ranks very low until you delete the hub:draft line.")
    print("Fill it in (a stronger model can: `playbook-relay plan` for similar skills shows the expected shape), then `playbook-relay update`.")


def cmd_hook_context(args: argparse.Namespace) -> None:
    import hub_hooks
    hub_hooks.run_hook(args.tool)


def cmd_hooks(args: argparse.Namespace) -> None:
    import hub_hooks
    hub_hooks.cmd_hooks(args)


def cmd_schedule(args: argparse.Namespace) -> None:
    import hub_schedule
    hub_schedule.cmd_schedule(args)


def cmd_learn_report(_: argparse.Namespace) -> None:
    import hub_learn
    print("\n".join(hub_learn.report()))


def cmd_audit(args: argparse.Namespace) -> None:
    import hub_update
    with contextlib.closing(open_index_db()) as conn:
        if args.all:
            items = [row_to_item(r) for r in conn.execute("SELECT * FROM items").fetchall()]
        else:
            names = [p.strip() for p in args.packs.split(",") if p.strip()]
            packs = load_packs()
            unknown = [n for n in names if n not in packs]
            if unknown:
                print(f"Unknown pack(s): {', '.join(unknown)}", file=sys.stderr)
                sys.exit(1)
            ids = list(dict.fromkeys(i for n in names for i in packs[n]["items"]))
            items = [it for it in (resolve_item_sqlite(conn, i) for i in ids) if it]
    lines, high = hub_update.audit(items, args.show)
    print("\n".join(lines))
    if args.strict and high:
        sys.exit(1)


def cmd_eval(args: argparse.Namespace) -> None:
    """Retrieval quality on tests/golden_queries.json (learning is switched off so the score is reproducible)."""
    os.environ["PLAYBOOK_RELAY_LEARN"] = "off"
    golden = relay_private.read_json("golden_queries.json") or json.loads(
        (ROOT / "tests" / "golden_queries.json").read_text(encoding="utf-8"))
    packs = load_packs()
    hits = {1: 0, 3: 0, 5: 0}
    reciprocal = 0.0
    missed = []
    with contextlib.closing(open_index_db()) as conn:
        for case in golden:
            tokens = expand_tokens(case["q"])
            scored = hybrid_query_sqlite(conn, case["q"], tokens, candidate_limit=450)
            skills = bucket_recommendations(scored, tokens, packs, 10)[0]
            pattern = re.compile(case["any"], re.I)
            rank = next((i for i, e in enumerate(skills, start=1) if pattern.search(e[3]["id"])), None)
            if case.get("not") and skills and re.search(case["not"], skills[0][3]["id"], re.I):
                rank = None  # a too-specific skill ranked first for a generic question
            if rank is None:
                missed.append(case["q"])
                continue
            reciprocal += 1 / rank
            for k in hits:
                hits[k] += rank <= k
    n = len(golden)
    print(f"queries={n} hit@1={hits[1] / n:.2f} hit@3={hits[3] / n:.2f} hit@5={hits[5] / n:.2f} MRR={reciprocal / n:.2f}")
    for q in missed:
        print(f"  MISS: {q}")
    if hits[5] / n < args.min_hit5:
        print(f"hit@5 below required {args.min_hit5:.2f}", file=sys.stderr)
        sys.exit(1)


def cmd_licenses(args: argparse.Namespace) -> None:
    import licenses
    if args.write:
        for line in write_manifest_licenses():
            print(line)
    repos = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))["repositories"]
    groups: dict[str, list[str]] = {"ok": [], "review": [], "missing": []}
    for repo in repos:
        groups[licenses.risk(repo.get("license", "unknown"))].append(f"{repo['id']} ({repo.get('license', 'unknown')})")
    print(f"Licenses: {len(groups['ok'])} permissive, {len(groups['review'])} need review, {len(groups['missing'])} without a root license file")
    print("\nNeed review (copyleft, non-commercial or custom terms):")
    print("  " + "\n  ".join(groups["review"]) if groups["review"] else "  none")
    print("\nNo license file at repository root (all rights reserved unless the upstream says otherwise):")
    print("  " + "\n  ".join(groups["missing"]) if groups["missing"] else "  none")
    if not any("license" in r for r in repos):
        print("\nNo licenses recorded yet. Run `playbook-relay licenses --write`.")


def cmd_install_global(args: argparse.Namespace) -> None:
    import hub_global
    hub_global.cmd_install_global(args)
    if not args.dry_run and not args.no_cli:
        cli = install_global_cli()
        print(f"Global CLI: {cli} -> {cli.resolve()}" if cli else "Global CLI: not linked onto PATH (try `sudo ln -s`, or it is a rehearsal HOME)")
        if cli and str(cli.parent) not in os.environ.get("PATH", "").split(os.pathsep):
            print(f"  {cli.parent} is not on your PATH yet. Add this to your shell profile: export PATH=\"{cli.parent}:$PATH\"")


def cmd_uninstall_global(args: argparse.Namespace) -> None:
    import hub_global
    hub_global.cmd_uninstall_global(args)
    if not getattr(args, "dry_run", False):
        for link in uninstall_global_cli():
            print(f"Removed PATH link {link}")


def cmd_update(args: argparse.Namespace) -> None:
    import hub_global
    hub_global.cmd_update(args)
    if not (args.check or args.no_global) and hub_global.state_file().exists():
        cli = install_global_cli()  # also migrates the pre-rename `hub` link
        if cli:
            print(f"Global CLI: {cli} -> {ROOT / 'playbook-relay'}")


def cmd_sync(args: argparse.Namespace) -> None:
    cmd = ["bash", str(ROOT / "scripts" / "sync-sources.sh")]
    if args.new_only:
        cmd.append("--new-only")
    if args.update_lock:
        cmd.append("--update-lock")
    if getattr(args, "jobs", None):
        cmd.extend(["--jobs", str(max(1, int(args.jobs)))])
    for rid in getattr(args, "only", None) or []:
        cmd.extend(["--only", rid])
    if not args.no_rebuild:
        cmd.append("--rebuild")
    subprocess.run(cmd, check=True)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="playbook-relay", description="PlaybookRelay: relay the right playbook to any AI (CLI, MCP, installer)")
    sub = p.add_subparsers(dest="cmd", required=True)

    st = sub.add_parser("stats", help="Show inventory statistics across all repos and domains")
    st.add_argument("--json", action="store_true", help="Output JSON statistics")

    s = sub.add_parser("search", help="Search skills, agents, commands, and rules")
    s.add_argument("query", help="Search query")
    s.add_argument("--type", choices=["skill", "agent", "command", "rule"])
    s.add_argument("--domain", help="Filter by domain key")
    s.add_argument("--repo", help="Filter by repository substring")
    s.add_argument("--limit", type=int, default=15)
    s.add_argument("--json", action="store_true", help="Output compact machine-readable JSON")
    s.add_argument("--toon", action="store_true", help="Output ultra-compact TOON format (~55-65% fewer tokens)")

    r = sub.add_parser("recommend", help="Recommend skills, agents, and packs for any problem")
    r.add_argument("problem", help="Describe the task or problem (Vietnamese or English)")
    r.add_argument("--limit", type=int, default=10)
    r.add_argument("--json", action="store_true", help="Output compact machine-readable JSON")
    r.add_argument("--toon", action="store_true", help="Output ultra-compact TOON format (~55-65% fewer tokens)")

    sh = sub.add_parser("show", help="Inspect a skill, agent, or command")
    sh.add_argument("target", help="Item ID or slug")
    sh.add_argument("--outline", action="store_true", help="Print metadata + markdown headings only (~200-600 tokens)")
    sh.add_argument("--lines", help="Read specific 1-based line range START:END (e.g. 1:120)")
    sh.add_argument("--full", action="store_true", help="Print full file contents")

    sub.add_parser("packs", help="List curated Problem-Solver Packs")

    tgt_help = "Target AI: all (core 4), universal (all 9 AIs), or comma-separated (antigravity,claude,gemini,codex,cursor,windsurf,copilot,opencode,roo)"
    act = sub.add_parser("activate", help="Activate one or more packs into any AI coding tool")
    act.add_argument("packs", help="Comma-separated pack names (e.g. core-lean,token-optimizer)")
    act.add_argument("--target", default="all", help=tgt_help)
    act.add_argument("--project", help="Target project directory (defaults to this hub)")
    act.add_argument("--copy", action="store_true", help="Copy files instead of symlinking (portable, but goes stale)")
    act.add_argument("--symlink", action="store_true", help=argparse.SUPPRESS)  # kept for old scripts: symlink is now the default
    act.add_argument("--clean", action="store_true", help="Remove previously activated pack items first")

    inst = sub.add_parser("install", help="Install a single skill, agent, or command by ID or slug")
    inst.add_argument("item", help="Item ID or slug")
    inst.add_argument("--target", default="all", help=tgt_help)
    inst.add_argument("--project", help="Target project directory (defaults to this hub)")
    inst.add_argument("--copy", action="store_true", help="Copy files instead of symlinking (portable, but goes stale)")
    inst.add_argument("--symlink", action="store_true", help=argparse.SUPPRESS)
    inst.add_argument("--allow-untrusted", action="store_true", help="Allow installing a trust tier 3 (unvetted) item")

    b = sub.add_parser("budget", help="Audit startup & active skill token footprint across AI targets")
    b.add_argument("--target", default="all", help=tgt_help)
    b.add_argument("--project", help="Target project directory (defaults to this hub)")
    b.add_argument("--json", action="store_true", help="Output JSON report")

    pr = sub.add_parser("prompt", help="Analyze rough input + workspace context and compile a structured execution prompt")
    pr.add_argument("problem", help="Task or problem description")
    pr.add_argument("--project", help="Project directory to inspect for stack/guides (defaults to cwd)")
    pr.add_argument("--limit", type=int, default=2, help="Number of top skills to include")
    pr.add_argument("--compact", action="store_true", help="Trim sections tightly for small context windows")
    pr.add_argument("--copy", action="store_true", help="Copy prompt to macOS clipboard via pbcopy")

    bd = sub.add_parser("bundle", help="Bundle packs or item IDs into one Knowledge Markdown file for Custom GPTs/Claude Projects/Gems")
    bd.add_argument("sources", help="Comma-separated pack names or item IDs")
    bd.add_argument("-o", "--output", help="Write bundle to output file path (defaults to stdout)")
    bd.add_argument("--max-chars", type=int, default=80000, help="Character budget across the entire bundle")

    sai = sub.add_parser("setup-ai", help="One-command setup across ALL 9 AIs + global CLI symlink")
    sai.add_argument("--packs", default="core-lean", help="Comma-separated pack names")
    sai.add_argument("--target", default="universal", help=tgt_help)
    sai.add_argument("--project", help="Target project directory (defaults to this hub)")
    sai.add_argument("--copy", action="store_true", help="Copy files instead of symlinking (portable, but goes stale)")
    sai.add_argument("--symlink", action="store_true", help=argparse.SUPPRESS)
    sai.add_argument("--clean", action="store_true")
    sai.add_argument("--install-cli", action="store_true", help="Link global `hub` command into PATH")
    sai.add_argument("--bridges", action="store_true", help="Generate Cursor/Windsurf/Copilot/Cline rule bridges")

    mcp = sub.add_parser("mcp", help="Run the stdio MCP server")
    mcp.add_argument("--workspace", help="Host-selected project root for activation (defaults to this hub)")
    sub.add_parser("mcp-config", help="Print copy-ready MCP config JSON/TOML for Antigravity, Claude, Cursor, Windsurf, Codex, Gemini")

    sv = sub.add_parser("serve", help="Run fast warm local HTTP REST/TOON API + Interactive Web Explorer")
    sv.add_argument("--host", default="127.0.0.1")
    sv.add_argument("--port", type=int, default=8765)

    dr = sub.add_parser("doctor", help="Diagnose repos, SQLite FTS5/Vector DB, packs, PATH, global install, and AI configs")
    dr.add_argument("--fix", action="store_true", help="Automatically repair missing index or global CLI link")

    sub.add_parser("verify-packs", help="Verify all pack references exist in catalog/index")
    sub.add_parser("index", help="Rebuild INDEX_MAP.md, index_map.json, and SQLite FTS5 + TF-IDF vector index")
    ig = sub.add_parser("install-global", help="Install the hub once at user level for every detected AI tool (symlinks + MCP + instructions)")
    ig.add_argument("--packs", default="core-lean", help="Comma-separated packs to expose (default: core-lean)")
    ig.add_argument("--tools", default="auto", help="auto (detected), all, or comma list: claude,codex,gemini,cursor,windsurf,copilot,opencode")
    ig.add_argument("--copy", action="store_true", help="Copy instead of symlinking (symlinks give live updates)")
    ig.add_argument("--no-mcp", action="store_true", help="Do not register the MCP server")
    ig.add_argument("--no-instructions", action="store_true", help="Do not write the managed instruction block")
    ig.add_argument("--no-cli", action="store_true", help="Do not link `hub` onto PATH")
    ig.add_argument("--dry-run", action="store_true", help="Show what would be installed without changing anything")
    ig.add_argument("--with-hooks", action="store_true", help="Also install the automatic prompt hooks (see `hooks`)")
    ig.add_argument("--permissive-only", action="store_true", help="Skip items from repos with copyleft, custom or missing licenses (the default)")
    ig.add_argument("--all-licenses", action="store_true", help="Also install items from repos with copyleft, custom or missing licenses")
    sub.add_parser("uninstall-global", help="Remove everything install-global added (your own files are left alone)")
    pl = sub.add_parser("plan", help="One call: pick the best skill and return an execution-ready playbook (steps, pitfalls, verification)")
    pl.add_argument("problem", help="Task in English or Vietnamese. 3-6 topic keywords (e.g. 'stripe webhook signature') find the right skill more often than a full sentence")
    pl.add_argument("--detail", choices=["brief", "standard", "explicit"], default="standard",
                    help="explicit = most guidance, meant for weaker models")
    pl.add_argument("--max-tokens", type=int, help="Trim the playbook to roughly this many tokens")
    pl.add_argument("--json", action="store_true")
    pl.add_argument("--no-log", action="store_true", help="Do not record this plan in the learning log")
    fb = sub.add_parser("feedback", help="Rate a skill for a task so future rankings and plans learn from it")
    fb.add_argument("item", nargs="?", help="Item id or slug")
    fb.add_argument("verdict", nargs="?", choices=["good", "bad"])
    fb.add_argument("--query", help="The task the skill was used for")
    fb.add_argument("--note", help="One-line lesson (shown to later sessions as a hint)")
    fb.add_argument("--miss", metavar="TASK", help="Record that nothing fit this task (a gap to fill)")
    sk = sub.add_parser("scaffold-skill", help="Create a draft skill for a task nothing covered (from a gap in learn-report)")
    sk.add_argument("--task", help="What the skill is for")
    sk.add_argument("--from-gap", type=int, metavar="N", help="Use gap number N from `playbook-relay learn-report`")
    sk.add_argument("--name", help="Skill folder name (default: derived from the task)")
    hk = sub.add_parser("hooks", help="Install or remove the prompt hook that injects a playbook automatically (Claude Code, Codex and more)")
    hk.add_argument("action", choices=["install", "remove", "status"])
    hk.add_argument("--tools", default="auto", help="auto (detected), all, or a comma list (see `hooks status --tools all`)")
    hk.add_argument("--dry-run", action="store_true", help="Show what would change without writing")
    hc = sub.add_parser("hook-context", help=argparse.SUPPRESS)  # called by the AI tool; reads the hook payload on stdin
    hc.add_argument("--tool", default="claude")
    sc = sub.add_parser("schedule", help="Weekly read-only upstream check (launchd on macOS, cron elsewhere)")
    sc.add_argument("action", choices=["install", "remove", "status"])
    sc.add_argument("--day", default="mon", help="mon..sun (default mon)")
    sc.add_argument("--hour", type=int, default=9, help="0-23 (default 9)")
    sc.add_argument("--dry-run", action="store_true", help="Show what would be installed")
    sub.add_parser("learn-report", help="Summarise feedback, never-rated skills and gaps")
    au = sub.add_parser("audit", help="Scan skills and their scripts for risky patterns (pipe-to-shell, prompt injection, ...)")
    au.add_argument("--packs", default="core-lean", help="Comma-separated packs to scan (default: core-lean)")
    au.add_argument("--all", action="store_true", help="Scan every indexed item")
    au.add_argument("--show", type=int, default=20, help="How many HIGH findings to list")
    au.add_argument("--strict", action="store_true", help="Exit 1 when HIGH findings exist")
    ev = sub.add_parser("eval", help="Measure retrieval quality on the golden query set")
    ev.add_argument("--min-hit5", type=float, default=0.0, help="Exit 1 if hit@5 falls below this")
    up = sub.add_parser("update", help="Rebuild catalog, refresh docs and the global install (optionally pull upstream repos)")
    up.add_argument("--upstream", action="store_true", help="Also fetch the latest upstream commits and advance the revision lock")
    up.add_argument("--no-global", action="store_true", help="Skip refreshing the user-level install")
    up.add_argument("--check", action="store_true", help="Read-only: list repos with newer upstream commits")
    up.add_argument("--force", action="store_true", help="With --upstream: keep the update even if it breaks pack references")
    lc = sub.add_parser("licenses", help="Report upstream licenses and flag copyleft/missing ones")
    lc.add_argument("--write", action="store_true", help="Detect licenses and record them in sources-manifest.json")
    sy = sub.add_parser("sync", help="Sync locked upstream revisions and rebuild the catalog")
    sync_mode = sy.add_mutually_exclusive_group()
    sync_mode.add_argument("--new-only", action="store_true", help="Clone missing repositories and keep existing locked checkouts")
    sync_mode.add_argument("--update-lock", action="store_true", help="Fetch upstream default branches and record new revisions")
    sy.add_argument("--jobs", type=int, default=12, help="Number of parallel git sync workers")
    sy.add_argument("--only", action="append", metavar="REPO_ID", help="Sync just this repository id (repeatable)")
    sy.add_argument("--no-rebuild", action="store_true", help="Skip rebuilding catalog/index after sync")
    return p


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    dispatch = {
        "stats": cmd_stats,
        "search": cmd_search,
        "recommend": cmd_recommend,
        "show": cmd_show,
        "packs": cmd_packs,
        "activate": cmd_activate,
        "install": cmd_install,
        "verify-packs": cmd_verify_packs,
        "index": cmd_index,
        "budget": cmd_budget,
        "prompt": cmd_prompt,
        "bundle": cmd_bundle,
        "setup-ai": cmd_setup_ai,
        "mcp": cmd_mcp,
        "mcp-config": cmd_mcp_config,
        "serve": cmd_serve,
        "doctor": cmd_doctor,
        "sync": cmd_sync,
        "install-global": cmd_install_global,
        "uninstall-global": cmd_uninstall_global,
        "update": cmd_update,
        "licenses": cmd_licenses,
        "plan": cmd_plan,
        "feedback": cmd_feedback,
        "learn-report": cmd_learn_report,
        "scaffold-skill": cmd_scaffold_skill,
        "schedule": cmd_schedule,
        "hooks": cmd_hooks,
        "hook-context": cmd_hook_context,
        "audit": cmd_audit,
        "eval": cmd_eval,
    }
    try:
        dispatch[args.cmd](args)
    except (ValueError, OSError, sqlite3.Error, subprocess.CalledProcessError) as exc:
        print(f"hub: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
