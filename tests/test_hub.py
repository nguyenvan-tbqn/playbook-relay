import os as _os
_os.environ["PLAYBOOK_RELAY_PRIVATE"] = "off"  # tests never see a maintainer overlay
import contextlib
import io
import json
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
import build_catalog
import hub
import hub_mcp
import hub_server


def item(slug, source, kind="skill", repo="fixture/one"):
    return {
        "id": f"{kind}:{repo}/{slug}", "type": kind, "name": slug, "slug": slug,
        "description": "A test item", "path": source, "dir_path": str(Path(source).parent),
        "domain": "sdlc-engineering", "repo": repo, "stars": 0, "trust_tier": 2,
    }


class HubTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.source = self.base / "source"
        self.source.mkdir()
        self.project = self.base / "project"
        self.project.mkdir()
        self.addCleanup(patch.stopall)
        patch.object(hub, "ROOT", self.source).start()

    def make_item(self, slug, kind="skill", repo="fixture/one", filename=None):
        filename = filename or ("SKILL.md" if kind == "skill" else slug + ".md")
        relative = Path(repo) / slug / filename
        path = self.source / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"---\nname: {slug}\ndescription: Test item\n---\n\n# {repo}\n", encoding="utf-8")
        return item(slug, str(relative), kind, repo)

    def install(self, items, target="claude", clean=False, copy=True):
        return hub.install_items(items, target, self.project, copy, clean)

    def test_clean_removes_only_unmodified_managed_items(self):
        a, b = self.make_item("current"), self.make_item("previous")
        self.install([a, b])
        custom = self.project / ".claude/skills/custom/SKILL.md"
        custom.parent.mkdir()
        custom.write_text("hand written")
        active = self.project / ".claude/skills/current/SKILL.md"
        active.write_text("developer edits")
        self.install([], clean=True)
        self.assertEqual(custom.read_text(), "hand written")
        self.assertEqual(active.read_text(), "developer edits")
        self.assertFalse((self.project / ".claude/skills/previous").exists())

    def test_preexisting_collision_preserves_project_and_skips_other_writes(self):
        a, b = self.make_item("current"), self.make_item("custom")
        custom = self.project / ".claude/skills/custom/SKILL.md"
        custom.parent.mkdir(parents=True)
        custom.write_text("hand written")
        with self.assertRaisesRegex(ValueError, "custom"):
            self.install([a, b])
        self.assertEqual(custom.read_text(), "hand written")
        self.assertFalse((self.project / ".claude/skills/current").exists())

    def test_unsafe_slug_and_linked_destination_are_rejected(self):
        self.assertNotIn(build_catalog.normalize_slug("."), {".", ".."})
        external = self.base / "external"
        external.mkdir()
        (self.project / ".claude").symlink_to(external, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "symlink"):
            self.install([self.make_item("ordinary")])
        self.assertEqual(list(external.iterdir()), [])

    def test_bridge_preserves_existing_text_and_selected_destinations(self):
        instructions = self.project / ".github/copilot-instructions.md"
        instructions.parent.mkdir()
        instructions.write_text("# Project instructions\n")
        for _ in range(2):
            hub.write_universal_ai_bridge_files(self.project, ["copilot"])
        text = instructions.read_text()
        self.assertTrue(text.startswith("# Project instructions\n"))
        self.assertEqual(text.count("## Token-Optimal Lookup Protocol"), 1)
        self.assertFalse((self.project / ".cursor").exists())

    def test_colliding_agents_both_install(self):
        a = self.make_item("reviewer", "agent", "fixture/one")
        b = self.make_item("reviewer", "agent", "fixture/two")
        counts = self.install([a, b])
        agents = list((self.project / ".claude/agents").glob("*.md"))
        self.assertEqual(counts["agents"], 2)
        self.assertEqual(len(agents), 2)
        self.assertTrue(any("fixture/one" in x.read_text() for x in agents))
        self.assertTrue(any("fixture/two" in x.read_text() for x in agents))

    def test_codex_agents_and_shared_skills_use_native_locations(self):
        self.install([self.make_item("reviewer", "agent"), self.make_item("ordinary")], "antigravity,codex")
        self.assertTrue((self.project / ".agents/skills/ordinary/SKILL.md").is_file())
        self.assertFalse((self.project / ".codex/skills").exists())
        agent = self.project / ".codex/agents/reviewer.toml"
        self.assertIn("developer_instructions = ", agent.read_text())

    def test_clean_migrates_identical_codex_legacy_copy_only(self):
        legacy = self.project / ".codex/skills"
        a, b = self.make_item("migration"), self.make_item("edited")
        for row in (a, b):
            shutil.copytree(self.source / row["dir_path"], legacy / row["slug"])
        (legacy / "edited/SKILL.md").write_text("keep this user edit")
        (self.project / ".hub-state.json").write_text(json.dumps({
            "target": "all", "active_packs": ["core"], "items": [a["id"], b["id"]],
        }))
        self.install([a, b], "codex", clean=True)
        self.assertFalse((legacy / "migration").exists())
        self.assertEqual((legacy / "edited/SKILL.md").read_text(), "keep this user edit")
        state = json.loads((self.project / ".hub-state.json").read_text())
        self.assertIn(".agents/skills/migration", state["files"])

    def test_clean_only_accepts_real_item_destinations(self):
        unrelated = self.project / "README.md"
        unrelated.write_text("project content")
        (self.project / ".hub-state.json").write_text(json.dumps({"files": {
            "README.md": {"id": "skill:fixture/one/readme", "targets": ["claude"],
                          "fingerprint": hub._file_fingerprint(unrelated)}
        }}))
        with self.assertRaises(ValueError):
            self.install([], clean=True)
        self.assertEqual(unrelated.read_text(), "project content")

    def test_install_rolls_back_files_when_publishing_state_fails(self):
        a = self.make_item("current")
        self.install([a])
        dest = self.project / ".claude/skills/current/SKILL.md"
        original = dest.read_text()
        (self.source / a["path"]).write_text(original + "new content")
        replace = Path.replace

        def fail_on_state(path, target):
            if path.name == "state.json":
                raise OSError("could not publish state")
            return replace(path, target)

        with patch.object(Path, "replace", fail_on_state):
            with self.assertRaisesRegex(OSError, "could not publish state"):
                self.install([a])
        self.assertEqual(dest.read_text(), original)

    def test_install_preserves_backup_if_rollback_also_fails(self):
        a = self.make_item("current")
        self.install([a])
        original = (self.project / ".claude/skills/current/SKILL.md").read_text()
        (self.source / a["path"]).write_text(original + "new content")
        replace = Path.replace

        def fail_on_state_and_restore(path, target):
            if path.name in {"state.json", "backup-0"}:
                raise OSError("file temporarily unavailable")
            return replace(path, target)

        with patch.object(Path, "replace", fail_on_state_and_restore):
            with self.assertRaisesRegex(OSError, "Backups retained"):
                self.install([a])
        backups = list(self.project.glob(".hub-stage-*/backup-0/SKILL.md"))
        self.assertEqual([path.read_text() for path in backups], [original])

    def test_gemini_command_round_trips_literal_text(self):
        cmd = self.source / "command.md"
        body = r"keep \q and \n and \u0041 and " + '"""' + "\nnext"
        cmd.write_text(body)
        rendered = hub._render_command_content(cmd, ".toml", "Summary")
        self.assertEqual(json.loads(rendered.split("prompt = ", 1)[1]), body + "\n")

    def test_graphify_style_symlink_entry_point(self):
        skill = self.make_item("alternative-entry", filename="alternative.md")
        self.install([skill], copy=False)
        entry = self.project / ".claude/skills/alternative-entry/SKILL.md"
        self.assertIn("fixture/one", entry.read_text())

    def test_missing_source_fails_show_and_pack_verification(self):
        missing = item("missing", "missing/SKILL.md")
        with self.assertRaises(FileNotFoundError):
            hub.render_show_text(missing, mode="outline")
        with patch.object(hub, "open_index_db", return_value=sqlite3.connect(":memory:")), \
                patch.object(hub, "load_packs", return_value={"pack": {"items": [missing["id"]]}}), \
                patch.object(hub, "resolve_item_sqlite", return_value=missing):
            self.assertTrue(hub.pack_issues({"pack": {"items": [missing["id"]]}}, None))

    def test_bundle_budget_only_lists_items_with_included_content(self):
        fixtures = [self.make_item(f"ordinary-{i}") for i in range(70)]
        for row in fixtures:
            row["description"] = "A" * 200
        by_id = {x["id"]: x for x in fixtures}
        args = hub.argparse.Namespace(sources="mypack", max_chars=4000, output=None)
        stdout = io.StringIO()
        with patch.object(hub, "open_index_db", return_value=sqlite3.connect(":memory:")), \
                patch.object(hub, "load_packs", return_value={"mypack": {"items": list(by_id)}}), \
                patch.object(hub, "resolve_item_sqlite", side_effect=lambda _, k: by_id.get(k)), \
                contextlib.redirect_stdout(stdout):
            hub.cmd_bundle(args)
        text = stdout.getvalue()
        self.assertLessEqual(len(text), 4000)
        self.assertGreater(text.count("\n## [SKILL]"), 0)
        self.assertEqual(text.count("\n- `skill:"), text.count("\n## [SKILL]"))

    def test_recommend_toon_includes_packs(self):
        toon = hub.format_recommend_toon("fixture", 1, (), (), (), (), [(1, "pack", {})])
        self.assertIn("pack\tplaybook-relay activate pack", toon)

    @unittest.skipUnless(shutil.which("node"), "Node is required to exercise the Web Explorer")
    def test_web_renders_only_the_latest_response(self):
        embedded = hub_server.INDEX_HTML.split("<script>", 1)[1].split("</script>", 1)[0]
        check = subprocess.run(["node", str(REPO / "tests/web_explorer.test.cjs")], input=embedded,
                               text=True, capture_output=True, timeout=10)
        self.assertEqual(check.returncode, 0, check.stderr)

    def test_mcp_activation_is_scoped_by_server_workspace(self):
        with self.assertRaises(ValueError):
            hub_mcp._call_tool("activate", {"packs": "test", "project": str(self.base)}, None,
                               workspace=self.project)

    def test_compile_prompt_and_mcp_refine_prompt_ground_workspace_stack(self):
        (self.project / "package.json").write_text('{"dependencies": {"next": "15.0.0", "tailwindcss": "4.0.0"}}')
        (self.project / "CLAUDE.md").write_text("# rules\n")
        conn = __import__("sqlite3").connect(":memory:")
        conn.row_factory = __import__("sqlite3").Row
        conn.executescript(
            "CREATE TABLE items (rowid_id INTEGER PRIMARY KEY, id TEXT, type TEXT, name TEXT, slug TEXT, "
            "description TEXT, domain TEXT, repo TEXT, group_name TEXT, authority TEXT, trust_tier INTEGER, "
            "stars INTEGER, path TEXT, dir_path TEXT, tools_json TEXT);"
            "CREATE VIRTUAL TABLE items_fts USING fts5(slug, name, description, domain, repo, content='items', content_rowid='rowid_id');"
            "CREATE TABLE term_idf (term TEXT PRIMARY KEY, idf REAL);"
            "CREATE TABLE vector_postings (term TEXT, item_rowid INTEGER, weight REAL);"
        )
        res = hub_mcp._call_tool("refine_prompt", {"problem": "tạo trang checkout", "compact": True}, conn, workspace=self.project)
        conn.close()
        txt = res["content"][0]["text"]
        self.assertIn("Node.js/JS (next, tailwindcss)", txt)
        self.assertIn("CLAUDE.md", txt)
        self.assertIn("Objective Verification Gate", txt)
        self.assertIn("STOP and ask concise clarifying questions", txt)
        with self.assertRaises(ValueError):
            hub_mcp._call_tool("refine_prompt", {"problem": "test", "project": str(self.base)}, conn, workspace=self.project)


class QueryTokenTests(unittest.TestCase):
    def test_natural_language_filler_is_dropped_but_topic_words_stay(self):
        tokens = hub.expand_tokens("Implement a Stripe webhook endpoint in a web backend. What must it do to be correct and safe?")
        self.assertEqual(tokens, ["stripe", "webhook", "endpoint", "web", "backend"])
        tokens = hub.expand_tokens("Give me the steps to fix a failing pytest test in CI")
        self.assertIn("fix", tokens)
        self.assertIn("pytest", tokens)
        self.assertNotIn("give", tokens)

    def test_words_that_name_a_technical_topic_are_kept(self):
        self.assertEqual(hub.expand_tokens("api key rotation"), ["api", "key", "rotation"])
        self.assertEqual(hub.expand_tokens("aws step functions"), ["aws", "step", "functions"])
        self.assertEqual(hub.expand_tokens("redis set command"), ["redis", "set", "command"])
        self.assertEqual(hub.expand_tokens("docker compose up"), ["docker", "compose", "up"])
        self.assertEqual(hub.expand_tokens("the user's password reset"), ["user", "password", "reset"])

    def test_a_query_made_only_of_filler_still_returns_tokens(self):
        self.assertTrue(hub.expand_tokens("how do i do it"))


class McpRobustnessTests(unittest.TestCase):
    def run_server(self, payload: bytes) -> list[dict]:
        env = {**_os.environ, "PLAYBOOK_RELAY_PRIVATE": "off", "PLAYBOOK_RELAY_NO_FETCH": "1"}
        out = subprocess.run([sys.executable, "-B", "-S", str(Path(hub.__file__)), "mcp"], input=payload, capture_output=True,
                             env=env, timeout=60)
        return [json.loads(line) for line in out.stdout.decode().splitlines() if line.strip().startswith("{")]

    def test_one_bad_message_does_not_end_the_server(self):
        if not hub.INDEX_DB_PATH.is_file():
            self.skipTest("index not built")
        replies = self.run_server(
            b'{"jsonrpc":"2.0","id":1,"method":"ping"}\n'
            b'garbage{\n'
            b'[]\n'
            b'{"jsonrpc":"2.0","id":2,"method":"tools/call","params":"x"}\n'
            b'{"jsonrpc":"2.0","id":3,"method":"ping"}\n')
        self.assertEqual([r.get("id") for r in replies], [1, None, None, 2, 3])
        self.assertEqual(replies[1]["error"]["code"], -32700)
        self.assertEqual(replies[2]["error"]["code"], -32600)
        self.assertEqual(replies[3]["error"]["code"], -32602)
        self.assertEqual(replies[4]["result"], {})


class ServerPromptTests(unittest.TestCase):
    def test_prompt_endpoint_answers_404_when_an_upstream_repository_is_missing(self):
        import http.client
        import threading
        from http.server import ThreadingHTTPServer
        if not hub.INDEX_DB_PATH.is_file():
            self.skipTest("index not built")
        server = ThreadingHTTPServer(("127.0.0.1", 0), hub_server.HubHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        with patch.object(hub, "compile_prompt_text", side_effect=FileNotFoundError("missing")):
            conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=20)
            conn.request("GET", "/api/prompt?q=fix%20login")
            response = conn.getresponse()
            body = response.read().decode()
        self.assertEqual(response.status, 404)
        self.assertIn("sync --new-only", body)


class OverriddenPackTests(unittest.TestCase):
    def test_doctor_explains_when_the_private_overlay_replaces_a_public_pack(self):
        with tempfile.TemporaryDirectory() as tmp:
            public = Path(tmp) / "packs.json"
            public.write_text(json.dumps({"packs": {"core": {"items": ["a", "b"]}, "same": {"items": ["x"]}}}))
            private = {"core": {"items": ["b", "c", "d"]}, "same": {"items": ["x"]}, "own": {"items": ["z"]}}
            with patch.object(hub, "PACKS_PATH", public), patch.object(hub.relay_private, "extra_packs", return_value=private):
                lines = hub.overridden_packs()
        self.assertEqual(len(lines), 1)
        self.assertIn("'core'", lines[0])
        self.assertIn("2 items added, 1 removed", lines[0])


class CompilePromptTests(unittest.TestCase):
    def compile(self, confidence):
        card = {"steps": [{"text": "run sonar auth login"}], "verify": []}
        plan = {"confidence": confidence, "primary": card, "clarify": "ask first" if confidence == "low" else None}
        with unittest.mock.patch.object(hub, "hybrid_query_sqlite", return_value=[]), \
                unittest.mock.patch.object(hub, "bucket_recommendations", return_value=([], [], [], [], [])), \
                unittest.mock.patch("hub_plan.make_plan", return_value=plan):
            return hub.compile_prompt_text("fix login", conn=object())

    def test_low_confidence_match_is_not_presented_as_an_execution_plan(self):
        self.assertNotIn("run sonar auth login", self.compile("low"))
        self.assertIn("Clarification Needed First", self.compile("low"))

    def test_confident_match_contributes_its_steps(self):
        self.assertIn("run sonar auth login", self.compile("high"))


class ProcessTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name)
        shutil.copytree(REPO / "scripts", self.repo / "scripts")
        shutil.copy2(REPO / "playbook-relay", self.repo / "playbook-relay")
        (self.repo / "packs").mkdir()
        (self.repo / "packs/packs.json").write_text('{"packs":{}}')
        (self.repo / "sources-manifest.json").write_text('{"repositories":[]}')

    def hub(self, *args, input=None):
        return subprocess.run([str(self.repo / "playbook-relay"), *args], cwd=self.repo, input=input,
                              capture_output=True, text=True, timeout=30)

    def test_cold_json_and_cold_mcp_stdout_are_parseable(self):
        p = self.hub("stats", "--json")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout)["stats"]["total_items"], 0)
        shutil.rmtree(self.repo / "catalog")
        rpc = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                          "params": {"protocolVersion": "2024-11-05"}}) + "\n"
        p = self.hub("mcp", input=rpc)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout)["id"], 1)

    def test_doctor_never_rebuilds_without_fix(self):
        p = self.hub("doctor")
        self.assertEqual(p.returncode, 1)
        self.assertFalse((self.repo / "catalog").exists())

    def test_concurrent_index_builds_complete(self):
        p = self.hub("stats")
        self.assertEqual(p.returncode, 0, p.stderr)
        args = [str(self.repo / "playbook-relay"), "index"]
        processes = [subprocess.Popen(args, cwd=self.repo, text=True, stdout=subprocess.PIPE,
                                      stderr=subprocess.PIPE) for _ in range(3)]
        for process in processes:
            _, err = process.communicate(timeout=25)
            self.assertEqual(process.returncode, 0, err)
        with sqlite3.connect(str(self.repo / "catalog/hub_index.db")) as conn:
            self.assertEqual(conn.execute("PRAGMA integrity_check").fetchone()[0], "ok")

    def test_sync_keeps_locked_revision_and_can_advance_it(self):
        upstream = self.repo / "upstream"
        upstream.mkdir()
        subprocess.run(["git", "init", "-q", "-b", "main", str(upstream)], check=True)
        def commit(text):
            (upstream / "README.md").write_text(text)
            subprocess.run(["git", "-C", str(upstream), "add", "README.md"], check=True)
            subprocess.run(["git", "-C", str(upstream), "-c", "user.name=Fixture",
                            "-c", "user.email=fixture@example.invalid", "commit", "-qm", text], check=True)
            return subprocess.check_output(["git", "-C", str(upstream), "rev-parse", "HEAD"], text=True).strip()

        locked = commit("locked")
        latest = commit("latest")
        manifest = self.repo / "sources-manifest.json"
        manifest.write_text(json.dumps({"repositories": [
            {"id": "fixture/sample", "local_path": "sources/sample", "url": upstream.as_uri(), "revision": locked}
        ]}))
        p = self.hub("sync", "--no-rebuild")
        self.assertEqual(p.returncode, 0, p.stderr)
        checkout = self.repo / "sources/sample/README.md"
        self.assertEqual(checkout.read_text(), "locked")
        p = self.hub("sync", "--update-lock", "--no-rebuild")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(checkout.read_text(), "latest")
        self.assertEqual(json.loads(manifest.read_text())["repositories"][0]["revision"], latest)

    def test_sync_reports_update_failure(self):
        checkout = self.repo / "sources/sample"
        checkout.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(checkout)], check=True, capture_output=True)
        (self.repo / "sources-manifest.json").write_text(json.dumps({"repositories": [
            {"id": "fixture/sample", "local_path": "sources/sample", "url": (self.repo / "absent").as_uri()}
        ]}))
        p = self.hub("sync", "--no-rebuild")
        self.assertNotEqual(p.returncode, 0)
        self.assertNotIn("Sync complete.", p.stdout)


if __name__ == "__main__":
    unittest.main()
