#!/usr/bin/env python3
"""Zero-dependency fast local HTTP REST/TOON API + Interactive Web Explorer for PlaybookRelay."""

from __future__ import annotations

import html
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import hub

_THREAD_LOCAL = threading.local()


def _get_conn() -> Any:
    conn = getattr(_THREAD_LOCAL, "conn", None)
    if conn is None:
        conn = hub.open_index_db(read_only=True)
        _THREAD_LOCAL.conn = conn
    return conn


INDEX_HTML = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>PlaybookRelay Explorer</title>
<style>
  :root { --bg:#0d1117; --card:#161b22; --fg:#e6edf3; --muted:#8b949e; --accent:#58a6ff; --border:#30363d; }
  * { box-sizing:border-box; }
  body { margin:0; font:14px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif; background:var(--bg); color:var(--fg); }
  header { padding:20px 24px; border-bottom:1px solid var(--border); background:#010409; }
  h1 { margin:0 0 6px; font-size:19px; }
  .sub { color:var(--muted); font-size:13px; }
  main { max-width:1100px; margin:20px auto; padding:0 16px; }
  .bar { display:flex; gap:8px; flex-wrap:wrap; margin-bottom:14px; }
  input, select, button { background:var(--card); color:var(--fg); border:1px solid var(--border); border-radius:8px; padding:9px 12px; font-size:14px; }
  input { flex:1; min-width:240px; }
  button { background:#1f6feb; border-color:#388bfd; cursor:pointer; font-weight:600; }
  button.sec { background:var(--card); border-color:var(--border); font-weight:500; }
  .meta { color:var(--muted); font-size:12px; margin-bottom:12px; }
  .grid { display:grid; gap:10px; }
  .card { background:var(--card); border:1px solid var(--border); border-radius:10px; padding:12px 14px; }
  .row { display:flex; justify-content:space-between; gap:8px; align-items:center; flex-wrap:wrap; }
  .id { font-family:ui-monospace,SFMono-Regular,Menlo,monospace; color:var(--accent); font-size:13px; word-break:break-all; }
  .badge { font-size:11px; padding:2px 7px; border-radius:999px; border:1px solid var(--border); color:var(--muted); }
  .desc { margin:6px 0; color:#c9d1d9; }
  .path { font-family:ui-monospace,SFMono-Regular,Menlo,monospace; font-size:11px; color:var(--muted); }
  pre { background:#010409; border:1px solid var(--border); border-radius:8px; padding:12px; overflow:auto; max-height:420px; font-size:12px; white-space:pre-wrap; }
</style>
</head>
<body>
<header>
  <h1>PlaybookRelay</h1>
  <div class="sub" id="hdr">Loading inventory...</div>
</header>
<main>
  <div class="bar">
    <input id="q" placeholder="Search skills, agents, commands &amp; rules (English or Vietnamese)..." autofocus>
    <select id="mode">
      <option value="search">Search</option>
      <option value="recommend">Recommend (Task)</option>
    </select>
    <select id="type">
      <option value="">All types</option>
      <option value="skill">skill</option>
      <option value="agent">agent</option>
      <option value="command">command</option>
      <option value="rule">rule</option>
    </select>
    <button onclick="runQuery()">Go</button>
    <button class="sec" onclick="copyPrompt()">Copy Web-AI Prompt</button>
  </div>
  <div class="meta" id="meta"></div>
  <div id="detail" style="display:none;margin-bottom:14px;">
    <div class="row" style="margin-bottom:6px;"><strong id="dtitle"></strong><button class="sec" onclick="document.getElementById('detail').style.display='none'">Close</button></div>
    <pre id="dpre"></pre>
  </div>
  <div class="grid" id="results"></div>
</main>
<script>
async function init() {
  const r = await fetch('/api/stats'); const d = await r.json();
  const s = d.stats;
  document.getElementById('hdr').textContent = `${s.total_items.toLocaleString()} items (${s.skills.toLocaleString()} skills, ${s.agents.toLocaleString()} agents, ${s.commands} cmds, ${s.rules} rules) across ${s.repositories} repos — SQLite FTS5 + TF-IDF Cosine`;
  runQuery();
}
let queryRequest = 0;
async function runQuery() {
  const requestId = ++queryRequest;
  const q = document.getElementById('q').value.trim() || 'token optimization';
  const mode = document.getElementById('mode').value;
  const typ = document.getElementById('type').value;
  let url = mode === 'recommend' ? `/api/recommend?q=${encodeURIComponent(q)}&limit=12` : `/api/search?q=${encodeURIComponent(q)}&type=${encodeURIComponent(typ)}&limit=20`;
  let d;
  try {
    const r = await fetch(url);
    if (!r.ok) throw new Error(r.statusText);
    d = await r.json();
  } catch (error) {
    if (requestId === queryRequest) {
      document.getElementById('meta').textContent = 'Search failed. Try again.';
    }
    return;
  }
  if (requestId !== queryRequest) return;
  const list = mode === 'recommend'
    ? [
        ...(d.skills||[]).map(x=>({...x,type:'skill'})),
        ...(d.agents||[]).map(x=>({...x,type:'agent'})),
        ...(d.commands||[]).map(x=>({...x,type:'command'})),
        ...(d.rules||[]).map(x=>({...x,type:'rule'}))
      ]
    : (d.results||[]);
  const recPacks = (mode === 'recommend' && d.recommended_packs && d.recommended_packs.length)
    ? ` | Top packs: ${d.recommended_packs.map(p=>p.pack).join(', ')}` : '';
  document.getElementById('meta').textContent = `Engine: ${d.engine} | ${d.elapsed_ms} ms | showing ${list.length} items${recPacks}`;
  const box = document.getElementById('results'); box.innerHTML = '';
  for (const it of list) {
    const el = document.createElement('div'); el.className = 'card';
    el.innerHTML = `<div class="row"><span class="id">${esc(it.id)}</span><div><span class="badge">${esc(it.type||'skill')}</span> <span class="badge">${(it.stars||0).toLocaleString()}★</span> <span class="badge">vec:${it.vector_score??''}</span></div></div><div class="desc">${esc(it.description||'')}</div><div class="row"><span class="path">${esc(it.path)}</span><div><button class="sec">Outline</button> <button class="sec">Full</button></div></div>`;
    const [outline, full] = el.querySelectorAll("button");
    outline.addEventListener("click", () => showItem(it.id, "outline"));
    full.addEventListener("click", () => showItem(it.id, "full"));
    box.appendChild(el);
  }
}
async function showItem(id, mode) {
  const r = await fetch(`/api/show?target=${encodeURIComponent(id)}&mode=${mode}`);
  const txt = await r.text();
  document.getElementById('dtitle').textContent = `${id} (${mode})`;
  document.getElementById('dpre').textContent = txt;
  document.getElementById('detail').style.display = 'block';
  window.scrollTo({top:0, behavior:'smooth'});
}
async function copyPrompt() {
  const q = document.getElementById('q').value.trim() || 'software architecture';
  const r = await fetch(`/api/prompt?q=${encodeURIComponent(q)}&compact=1`);
  const txt = await r.text();
  try {
    await navigator.clipboard.writeText(txt);
    document.getElementById('meta').textContent = `Copied Web-AI system prompt for "${q}" (${txt.length} chars) to clipboard!`;
  } catch (e) {
    document.getElementById('dtitle').textContent = `Web-AI Prompt (${q})`;
    document.getElementById('dpre').textContent = txt;
    document.getElementById('detail').style.display = 'block';
    document.getElementById('meta').textContent = `Clipboard unavailable; showing Web-AI prompt below (${txt.length} chars).`;
  }
}
function esc(s){return String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
document.getElementById('q').addEventListener('keydown', e => { if (e.key === 'Enter') runQuery(); });
init();
</script>
</body>
</html>
"""


class HubHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:  # noqa: A003
        return

    def _send(self, code: int, body: str | bytes, content_type: str = "application/json; charset=utf-8") -> None:
        raw = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:  # noqa: N802
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]").lower()
        if host not in ("127.0.0.1", "localhost", "::1"):
            self._send(403, json.dumps({"error": "forbidden host"}))
            return
        parsed = urlparse(self.path)
        qs = parse_qs(parsed.query)
        conn = _get_conn()

        if parsed.path == "/":
            self._send(200, INDEX_HTML, "text/html; charset=utf-8")
            return

        if parsed.path == "/api/health":
            cnt = int(conn.execute("SELECT COUNT(*) FROM items").fetchone()[0])
            self._send(200, json.dumps({"status": "ok", "items": cnt}))
            return

        if parsed.path == "/api/stats":
            rows = {r["key"]: r["value"] for r in conn.execute("SELECT key, value FROM meta").fetchall()}
            self._send(200, json.dumps({
                "stats": json.loads(rows["stats_json"]),
                "domains": json.loads(rows["domains_json"]),
            }, ensure_ascii=False))
            return

        if parsed.path == "/api/packs":
            self._send(200, json.dumps({"packs": hub.load_packs()}, ensure_ascii=False))
            return

        if parsed.path == "/api/index-map":
            fmt = qs.get("format", ["md"])[0]
            if fmt == "json":
                self._send(200, (hub.ROOT / "catalog" / "index_map.json").read_text(encoding="utf-8"))
            else:
                self._send(200, (hub.ROOT / "catalog" / "INDEX_MAP.md").read_text(encoding="utf-8"), "text/markdown; charset=utf-8")
            return

        if parsed.path == "/api/search":
            t0 = time.perf_counter()
            q = qs.get("q", [""])[0]
            typ = qs.get("type", [""])[0] or None
            dom = qs.get("domain", [""])[0] or None
            repo = qs.get("repo", [""])[0] or None
            try:
                limit = max(1, min(100, int(qs.get("limit", ["15"])[0])))
            except ValueError:
                self._send(400, json.dumps({"error": "Invalid 'limit' query parameter"}))
                return
            fmt = qs.get("format", ["json"])[0]
            tokens = hub.expand_tokens(q)
            res = hub.hybrid_query_sqlite(conn, q, tokens, item_type=typ, domain=dom, repo_sub=repo, candidate_limit=max(350, limit * 15))
            ms = (time.perf_counter() - t0) * 1000.0
            if fmt == "toon":
                lines = [f"# query={q!r} engine=fts5+tfidf-http ms={ms:.2f} candidates={len(res)}", f"results[{min(limit, len(res))}\\t]{{id,type,stars,domain,vec,path,summary}}:"]
                for _, _, cos_sc, it in res[:limit]:
                    desc = " ".join(it["description"].split())[:110].replace("\t", " ")
                    lines.append(f"{it['id']}\t{it['type']}\t{it['stars']}\t{it['domain']}\t{cos_sc:.2f}\t{it['path']}\t{desc}")
                self._send(200, "\n".join(lines), "text/plain; charset=utf-8")
            else:
                self._send(200, json.dumps(hub.build_search_json(q, tokens, res, limit, ms), ensure_ascii=False))
            return

        if parsed.path == "/api/recommend":
            t0 = time.perf_counter()
            q = qs.get("q", [""])[0]
            try:
                limit = max(1, min(50, int(qs.get("limit", ["10"])[0])))
            except ValueError:
                self._send(400, json.dumps({"error": "Invalid 'limit' query parameter"}))
                return
            fmt = qs.get("format", ["json"])[0]
            packs = hub.load_packs()
            tokens = hub.expand_tokens(q)
            scored = hub.hybrid_query_sqlite(conn, q, tokens, candidate_limit=450)
            s, a, c, r, ps = hub.bucket_recommendations(scored, tokens, packs, limit)
            ms = (time.perf_counter() - t0) * 1000.0
            if fmt == "toon":
                self._send(200, hub.format_recommend_toon(
                    q, ms, s, a, c, r, ps, engine="fts5+tfidf-http",
                ), "text/plain; charset=utf-8")
            else:
                self._send(200, json.dumps(hub.build_recommend_json(q, tokens, s, a, c, r, ps, ms), ensure_ascii=False))
            return

        if parsed.path == "/api/show":
            target = qs.get("target", [""])[0]
            mode = qs.get("mode", ["outline"])[0]
            lines_arg = qs.get("lines", [""])[0] or None
            it = hub.resolve_item_sqlite(conn, target)
            if not it:
                self._send(404, f"Item not found: {html.escape(target)}", "text/plain; charset=utf-8")
                return
            try:
                out_text = hub.render_show_text(it, mode=mode, lines_spec=lines_arg)
            except FileNotFoundError:
                self._send(404, "Catalog source file is missing.", "text/plain; charset=utf-8")
                return
            except ValueError as exc:
                self._send(400, str(exc), "text/plain; charset=utf-8")
                return
            self._send(200, out_text, "text/plain; charset=utf-8")
            return

        if parsed.path == "/api/prompt":
            q = qs.get("q", [""])[0]
            try:
                limit = max(1, min(6, int(qs.get("limit", ["2"])[0])))
            except ValueError:
                self._send(400, json.dumps({"error": "Invalid 'limit' query parameter"}))
                return
            compact = qs.get("compact", ["0"])[0] in ("1", "true")
            try:
                text = hub.compile_prompt_text(q, limit=limit, compact=compact, conn=conn)
            except FileNotFoundError:
                self._send(404, "A skill's upstream repository is not on disk (run `playbook-relay sync --new-only`).", "text/plain; charset=utf-8")
                return
            self._send(200, text, "text/plain; charset=utf-8")
            return

        self._send(404, json.dumps({"error": f"Unknown endpoint: {parsed.path}"}))


def run_server(host: str = "127.0.0.1", port: int = 8765) -> None:
    # A request must never start a `git clone`: a web page can make the browser send a GET to 127.0.0.1.
    os.environ.setdefault("PLAYBOOK_RELAY_NO_FETCH", "1")
    # Pre-warm main thread DB connection before listening
    conn = _get_conn()
    conn.execute("SELECT COUNT(*) FROM items").fetchone()
    srv = ThreadingHTTPServer((host, port), HubHandler)
    print(f"PlaybookRelay API + Web Explorer listening on http://{host}:{port}")
    print("  GET /             -> Web Explorer UI")
    print("  GET /api/recommend?q=...&format=toon|json")
    print("  GET /api/search?q=...&format=toon|json")
    print("  GET /api/prompt?q=...&compact=1")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nServer stopped.")
    finally:
        srv.server_close()


if __name__ == "__main__":
    run_server()
