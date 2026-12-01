#!/usr/bin/env python3
"""Zero-dependency stdio Model Context Protocol (MCP) server for PlaybookRelay."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import hub


TOOLS_SCHEMA: list[dict[str, Any]] = [
    {
        "name": "recommend",
        "description": (
            "Recommend the best skills, specialist agents, commands, rules, and packs for any engineering, AI, "
            "security, token-optimization, design, or business task (supports English & Vietnamese). Returns compact TOON by default."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "problem": {"type": "string", "description": "Task or problem description in English or Vietnamese"},
                "limit": {"type": "integer", "default": 8, "description": "Max items per category"},
                "format": {"type": "string", "enum": ["toon", "json"], "default": "toon"},
            },
            "required": ["problem"],
        },
    },
    {
        "name": "search",
        "description": "Search all indexed skills, specialist agents, commands, and rules via SQLite FTS5 + TF-IDF Cosine.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "type": {"type": "string", "enum": ["skill", "agent", "command", "rule"]},
                "domain": {"type": "string"},
                "repo": {"type": "string"},
                "limit": {"type": "integer", "default": 12},
                "format": {"type": "string", "enum": ["toon", "json"], "default": "toon"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "show",
        "description": "Inspect a skill, agent, command, or rule using progressive disclosure (--outline, --lines, or full).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "target": {"type": "string", "description": "Item ID (e.g. skill:anthropics/skills/claude-api) or slug"},
                "mode": {"type": "string", "enum": ["outline", "lines", "full"], "default": "outline"},
                "lines": {"type": "string", "description": "1-based START:END range when mode='lines' (e.g. '1:120')"},
            },
            "required": ["target"],
        },
    },
    {
        "name": "packs",
        "description": "List all curated Problem-Solver Packs available for instant activation.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "activate",
        "description": "Rarely needed: copies packs into a project. Prefer hub_plan / hub_show; the hub is already installed globally.",
        "annotations": {"readOnlyHint": False, "destructiveHint": True},
        "inputSchema": {
            "type": "object",
            "properties": {
                "packs": {"type": "string", "description": "Comma-separated pack keys (e.g. core-lean,token-optimizer)"},
                "target": {"type": "string", "default": "universal", "description": "Target AI or 'all' (core 4) or 'universal' (all 9 AIs)"},
                "project": {"type": "string", "default": "", "description": "Project path within the host-selected workspace (defaults to workspace root)"},
                "clean": {"type": "boolean", "default": False},
            },
            "required": ["packs"],
        },
    },
    {
        "name": "plan",
        "description": (
            "BEST FIRST CALL for any task. Picks the best skill and returns an execution-ready playbook in one step: "
            "ordered STEPS, AVOID list, VERIFY checklist, exact line ranges to read for details, lessons from earlier runs, "
            "and a confidence level. If confidence is low it tells you to ask the user instead of guessing. "
            "Use detail='explicit' if you are a smaller model."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "problem": {"type": "string", "description": "3-6 topic keywords (technology, problem, goal), for example 'stripe webhook signature' or 'postgresql add not null column migration'. Short keywords find the right skill far more often than a full sentence. English or Vietnamese; add the exact error text when debugging."},
                "detail": {"type": "string", "enum": ["brief", "standard", "explicit"], "default": "standard"},
                "max_tokens": {"type": "integer", "description": "Trim the playbook to about this many tokens"},
            },
            "required": ["problem"],
        },
    },
    {
        "name": "feedback",
        "description": (
            "After finishing a task, rate the skill you used so the hub learns: verdict good or bad with a one-line note. "
            "Or set miss=true with the task text when no skill fit (records a gap)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "id": {"type": "string", "description": "Skill id from hub_plan (omit when miss=true)"},
                "verdict": {"type": "string", "enum": ["good", "bad"]},
                "query": {"type": "string", "description": "The task the skill was used for"},
                "note": {"type": "string", "description": "One-line lesson for future sessions"},
                "miss": {"type": "boolean", "default": False},
            },
        },
    },
    {
        "name": "budget",
        "description": "Audit active skill token footprint (startup metadata tokens vs full skill pool) across AI targets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project": {"type": "string", "default": ""},
                "target": {"type": "string", "default": "all"},
            },
        },
    },
    {
        "name": "refine_prompt",
        "description": (
            "Analyze a brief, simple, or rough user prompt against workspace files and PlaybookRelay playbooks, "
            "returning a refined, concrete specification + execution steps + verification checks."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "problem": {"type": "string", "description": "Short or rough user request in English or Vietnamese"},
                "limit": {"type": "integer", "default": 2},
                "compact": {"type": "boolean", "default": True},
                "project": {"type": "string", "default": ""},
            },
            "required": ["problem"],
        },
    },
]


def _format_recommend_toon(problem: str, limit: int, conn: Any) -> str:
    t0 = time.perf_counter()
    limit = max(1, min(50, limit))
    packs = hub.load_packs()
    tokens = hub.expand_tokens(problem)
    scored = hub.hybrid_query_sqlite(conn, problem, tokens, candidate_limit=450)
    top_skills, top_agents, top_cmds, top_rules, pack_scores = hub.bucket_recommendations(scored, tokens, packs, limit)
    ms = round((time.perf_counter() - t0) * 1000.0, 2)
    return hub.format_recommend_toon(
        problem, ms, top_skills, top_agents, top_cmds, top_rules, pack_scores, engine="fts5+tfidf-warm",
    )


def _format_search_toon(args: dict[str, Any], conn: Any) -> str:
    t0 = time.perf_counter()
    q = str(args.get("query", ""))
    limit = max(1, min(100, int(args.get("limit", 12))))
    tokens = hub.expand_tokens(q)
    results = hub.hybrid_query_sqlite(
        conn,
        q,
        tokens,
        item_type=args.get("type") or None,
        domain=args.get("domain") or None,
        repo_sub=args.get("repo") or None,
        candidate_limit=max(350, limit * 20),
    )
    ms = round((time.perf_counter() - t0) * 1000.0, 2)
    top = results[:limit]
    lines = [
        f"# query={q!r} engine=fts5+tfidf-warm ms={ms} candidates={len(results)}",
        f"results[{len(top)}\\t]{{id,type,stars,domain,vec,path,summary}}:",
    ]
    for _, _, cos_sc, it in top:
        desc = " ".join(it["description"].split())[:110].replace("\t", " ")
        lines.append(f"{it['id']}\t{it['type']}\t{it['stars']}\t{it['domain']}\t{cos_sc:.2f}\t{it['path']}\t{desc}")
    return "\n".join(lines)


def _workspace_project(workspace: Path, requested: str | None) -> Path:
    root = workspace.resolve()
    project = (root / requested).resolve() if requested else root
    if not project.is_relative_to(root):
        raise ValueError("Project is outside the MCP server workspace.")
    return project


def _call_tool(name: str, args: dict[str, Any], conn: Any, *, workspace: Path) -> dict[str, Any]:
    if name == "recommend":
        problem = str(args["problem"])
        limit = max(1, min(50, int(args.get("limit", 8))))
        fmt = str(args.get("format", "toon"))
        if fmt == "json":
            t0 = time.perf_counter()
            packs = hub.load_packs()
            tokens = hub.expand_tokens(problem)
            scored = hub.hybrid_query_sqlite(conn, problem, tokens, candidate_limit=450)
            s, a, c, r, ps = hub.bucket_recommendations(scored, tokens, packs, limit)
            out = json.dumps(hub.build_recommend_json(problem, tokens, s, a, c, r, ps, (time.perf_counter() - t0) * 1000.0), ensure_ascii=False)
        else:
            out = _format_recommend_toon(problem, limit, conn)
        return {"content": [{"type": "text", "text": out}]}

    if name == "search":
        fmt = str(args.get("format", "toon"))
        if fmt == "json":
            t0 = time.perf_counter()
            q = str(args["query"])
            limit = max(1, min(100, int(args.get("limit", 12))))
            tokens = hub.expand_tokens(q)
            res = hub.hybrid_query_sqlite(
                conn, q, tokens, item_type=args.get("type") or None, domain=args.get("domain") or None, repo_sub=args.get("repo") or None
            )
            out = json.dumps(hub.build_search_json(q, tokens, res, limit, (time.perf_counter() - t0) * 1000.0), ensure_ascii=False)
        else:
            out = _format_search_toon(args, conn)
        return {"content": [{"type": "text", "text": out}]}

    if name == "show":
        it = hub.resolve_item_sqlite(conn, str(args["target"]))
        if not it:
            return {"content": [{"type": "text", "text": f"Item not found: {args.get('target')}"}], "isError": True}
        mode = str(args.get("mode", "outline"))
        lines_arg = str(args.get("lines", "")) or None
        text = hub.render_show_text(it, mode=mode, lines_spec=lines_arg)
        return {"content": [{"type": "text", "text": text}]}

    if name == "packs":
        packs = hub.load_packs()
        lines = ["packs[" + str(len(packs)) + "\t]{key,items,name}:"]
        for k, v in packs.items():
            lines.append(f"{k}\t{len(v['items'])}\t{v['name']}")
        return {"content": [{"type": "text", "text": "\n".join(lines)}]}

    if name == "activate":
        proj = _workspace_project(workspace, args.get("project"))
        pack_names = [p.strip() for p in args["packs"].split(",") if p.strip()]
        clean = args.get("clean", False)
        if not isinstance(clean, bool):
            raise ValueError("clean must be a boolean")
        tgt = str(args.get("target") or "universal")
        _, counts, missing = hub.activate_packs(
            pack_names,
            target=tgt,
            project_root=proj,
            copy_mode=True,
            clean=clean,
            deploy_router=True,
            conn=conn,
        )
        note = f" (unresolved: {missing})" if missing else ""
        return {"content": [{"type": "text", "text": f"Activated {pack_names} -> {proj} (target={tgt}): {counts}{note}"}]}

    if name == "plan":
        import hub_plan
        plan = hub_plan.make_plan(conn, str(args["problem"]), str(args.get("detail") or "standard"))
        max_tokens = int(args["max_tokens"]) if args.get("max_tokens") else None
        return {"content": [{"type": "text", "text": hub_plan.render_plan(plan, max_tokens)}]}

    if name == "feedback":
        import hub_learn
        if args.get("miss"):
            hub_learn.record("miss", query=str(args.get("query", "")), note=str(args.get("note", "")))
            return {"content": [{"type": "text", "text": "Recorded gap."}]}
        item = hub.resolve_item_sqlite(conn, str(args.get("id", "")))
        if not item or args.get("verdict") not in ("good", "bad"):
            return {"content": [{"type": "text", "text": "Need a valid skill id and verdict good|bad (or miss=true)."}], "isError": True}
        hub_learn.record("feedback", id=item["id"], verdict=args["verdict"], query=str(args.get("query", "")), note=str(args.get("note", "")))
        return {"content": [{"type": "text", "text": f"Recorded {args['verdict']} for {item['id']}."}]}

    if name == "budget":
        proj = _workspace_project(workspace, args.get("project"))
        rep = hub.build_budget_report(proj, str(args.get("target") or "all"))
        return {"content": [{"type": "text", "text": json.dumps(rep, indent=2, ensure_ascii=False)}]}

    if name == "refine_prompt":
        proj = _workspace_project(workspace, args.get("project"))
        limit = max(1, min(6, int(args.get("limit", 2))))
        compact = bool(args.get("compact", True))
        txt = hub.compile_prompt_text(str(args["problem"]), limit=limit, compact=compact, conn=conn, project_dir=proj)
        return {"content": [{"type": "text", "text": txt}]}

    return {"content": [{"type": "text", "text": f"Unknown tool: {name}"}], "isError": True}


def _read_rpc(stdin_buf: Any) -> tuple[dict[str, Any] | None, bool]:
    """Read either newline-delimited JSON-RPC or Content-Length framed JSON-RPC."""
    while True:
        first = stdin_buf.readline()
        if not first:
            return None, False
        if first.lower().startswith(b"content-length:"):
            try:
                length = int(first.split(b":", 1)[1].strip())
            except ValueError:
                length = 0
            while True:
                hdr = stdin_buf.readline()
                if not hdr or hdr in (b"\r\n", b"\n"):
                    break
            body = stdin_buf.read(length) if length > 0 else b""
            return _parse(body), True
        stripped = first.strip()
        if not stripped:
            continue
        return _parse(stripped), False


PARSE_ERROR = {"_error": -32700}


def _parse(raw: bytes) -> Any:
    """One malformed message must not end a long-lived server: report it and keep reading."""
    try:
        return json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return PARSE_ERROR


def _write_rpc(stdout_buf: Any, msg: dict[str, Any], content_length: bool) -> None:
    raw = json.dumps(msg, ensure_ascii=False).encode("utf-8")
    if content_length:
        header = f"Content-Length: {len(raw)}\r\n\r\n".encode("ascii")
        stdout_buf.write(header + raw)
    else:
        stdout_buf.write(raw + b"\n")
    stdout_buf.flush()


def _index_stamp() -> tuple[int, int]:
    stat = hub.INDEX_DB_PATH.stat()
    return stat.st_mtime_ns, stat.st_ino


def _reset_caches() -> None:
    hub.relay_private.reset()


def serve_mcp(workspace: Path) -> None:
    conn = hub.open_index_db(read_only=True)
    # Warm mmap pages on startup
    conn.execute("SELECT COUNT(*) FROM items").fetchone()
    stamp = _index_stamp()
    stdin_buf = sys.stdin.buffer
    stdout_buf = sys.stdout.buffer

    try:
        while True:
            req, use_cl = _read_rpc(stdin_buf)
            if req is None:
                break
            if req is PARSE_ERROR or not isinstance(req, dict):
                code, text = (-32700, "Parse error") if req is PARSE_ERROR else (-32600, "Invalid Request")
                _write_rpc(stdout_buf, {"jsonrpc": "2.0", "id": None, "error": {"code": code, "message": text}}, use_cl)
                continue
            req_id = req.get("id")
            method = req.get("method", "")
            params = req.get("params") or {}
            if not isinstance(params, dict):
                if req_id is not None:
                    _write_rpc(stdout_buf, {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32602, "message": "params must be an object"}}, use_cl)
                continue

            if method == "notifications/initialized" or req_id is None:
                continue

            if method == "initialize":
                resp = {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "protocolVersion": (
                            params.get("protocolVersion") if params.get("protocolVersion") in
                            {"2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25"} else "2025-11-25"
                        ),
                        "capabilities": {"tools": {}, "resources": {}},
                        "serverInfo": {"name": "playbook-relay", "version": "2.0.0"},
                    },
                }
            elif method == "ping":
                resp = {"jsonrpc": "2.0", "id": req_id, "result": {}}
            elif method == "tools/list":
                resp = {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS_SCHEMA}}
            elif method == "tools/call":
                tname = str(params.get("name", ""))
                targs = params.get("arguments") or {}
                try:
                    # `playbook-relay update` replaces the index while this long-lived server runs: reopen instead of serving stale data.
                    if _index_stamp() != stamp:
                        conn.close()
                        conn = hub.open_index_db(read_only=True)
                        _reset_caches()
                        stamp = _index_stamp()
                    res = _call_tool(tname, targs, conn, workspace=workspace)
                except Exception as exc:  # pragma: no cover
                    res = {"content": [{"type": "text", "text": f"Tool error: {exc}"}], "isError": True}
                resp = {"jsonrpc": "2.0", "id": req_id, "result": res}
            elif method == "resources/list":
                resp = {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "resources": [
                            {"uri": "relay://index-map", "name": "AI Quick-Read Index Map", "mimeType": "text/markdown"},
                            {"uri": "relay://packs", "name": "Curated Problem-Solver Packs", "mimeType": "application/json"},
                        ]
                    },
                }
            elif method == "resources/read":
                uri = str(params.get("uri", ""))
                if uri == "relay://index-map":
                    txt = (hub.ROOT / "catalog" / "INDEX_MAP.md").read_text(encoding="utf-8", errors="ignore")
                    resp = {"jsonrpc": "2.0", "id": req_id, "result": {"contents": [{"uri": uri, "mimeType": "text/markdown", "text": txt}]}}
                elif uri == "relay://packs":
                    txt = (hub.ROOT / "packs" / "packs.json").read_text(encoding="utf-8", errors="ignore")
                    resp = {"jsonrpc": "2.0", "id": req_id, "result": {"contents": [{"uri": uri, "mimeType": "application/json", "text": txt}]}}
                else:
                    resp = {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32602, "message": f"Unknown resource: {uri}"}}
            else:
                resp = {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}

            _write_rpc(stdout_buf, resp, use_cl)
    finally:
        conn.close()


if __name__ == "__main__":
    serve_mcp(hub.ROOT)
