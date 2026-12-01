import os as _os
_os.environ["PLAYBOOK_RELAY_PRIVATE"] = "off"  # tests never see a maintainer overlay
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
import hub
import hub_global
import licenses


def make_item(source: Path, slug: str, kind="skill", repo="fixture/one"):
    relative = Path(repo) / slug / "SKILL.md"
    path = source / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"---\nname: {slug}\ndescription: Test\n---\n\n# {slug}\n", encoding="utf-8")
    return {"id": f"{kind}:{repo}/{slug}", "type": kind, "name": slug, "slug": slug, "description": "Test",
            "path": str(relative), "dir_path": str(relative.parent), "domain": "sdlc-engineering",
            "repo": repo, "stars": 0, "trust_tier": 2}


class GlobalInstallTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name).resolve()
        self.source, self.home = base / "hub", base / "home"
        self.source.mkdir()
        self.home.mkdir()
        self.addCleanup(patch.stopall)
        patch.object(hub, "ROOT", self.source).start()
        patch.dict(os.environ, {"PLAYBOOK_RELAY_HOME": str(self.home)}).start()

    def install(self, items, tools="claude,codex", **kw):
        with hub_global.global_targets():
            return hub.install_items(items, tools, self.home, False, True,
                                     state_file=hub_global.state_file(), lock_file=hub_global.lock_file(), **kw)

    def test_skills_are_symlinks_into_one_source_and_state_stays_in_hub(self):
        item = make_item(self.source, "alpha")
        self.install([item])
        claude, shared = self.home / ".claude/skills/alpha", self.home / ".agents/skills/alpha"
        self.assertTrue(claude.is_symlink() and shared.is_symlink())
        self.assertEqual(claude.resolve(), shared.resolve())
        self.assertEqual(claude.resolve(), (self.source / item["dir_path"]).resolve())
        self.assertTrue(hub_global.state_file().is_file())
        self.assertFalse((self.home / ".hub-state.json").exists())

    def test_gemini_shares_the_agents_skill_folder_instead_of_duplicating_skills(self):
        item = make_item(self.source, "alpha")
        self.install([item], tools="gemini,codex,claude")
        self.assertTrue((self.home / ".agents/skills/alpha").is_symlink())
        self.assertFalse((self.home / ".gemini/skills/alpha").exists())  # a second copy makes Gemini warn about a conflict
        self.install([make_item(self.source, "beta")], tools="gemini")
        self.assertTrue((self.home / ".agents/skills/beta").is_symlink())  # a Gemini-only install still works

    def test_links_made_for_gemini_by_older_versions_are_migrated(self):
        item = make_item(self.source, "alpha")
        old = self.home / ".gemini/skills/alpha"
        old.parent.mkdir(parents=True)
        old.symlink_to(self.source / item["dir_path"])
        mine = self.home / ".gemini/skills/mine"
        mine.mkdir()  # a skill the user wrote must survive
        hub_global.state_file().write_text(json.dumps({"target": "gemini", "files": {".gemini/skills/alpha": {"id": item["id"], "targets": ["gemini"]}}}))
        self.assertEqual(hub_global.migrate_gemini_skills(), 1)
        self.assertFalse(old.exists() or old.is_symlink())
        self.assertTrue(mine.is_dir())
        self.assertNotIn(".gemini/skills/alpha", json.loads(hub_global.state_file().read_text())["files"])

    def test_antigravity_gets_skills_in_its_config_folder_but_no_agents_or_rules(self):
        skill = make_item(self.source, "alpha")
        agent = make_item(self.source, "bot", kind="agent")
        self.install([skill, agent], tools="antigravity")
        self.assertTrue((self.home / ".gemini/config/skills/alpha").is_symlink())
        self.assertFalse((self.home / ".gemini/config/plugins").exists())  # agents are plugins there; not written
        self.assertFalse((self.home / ".agents").exists())

    def test_cli_link_is_not_touched_in_a_rehearsal_home(self):
        # returns before looking at any PATH directory, so this cannot change the real machine
        with patch.dict(os.environ, {"PLAYBOOK_RELAY_HOME": str(self.home)}):
            self.assertIsNone(hub.install_global_cli())

    def test_config_files_that_are_symlinks_keep_their_link_when_written(self):
        from build_index import atomic_write_text
        real = self.home / "dotfiles" / "CLAUDE.md"
        real.parent.mkdir()
        real.write_text("mine\n")
        link = self.home / "CLAUDE.md"
        link.symlink_to(real)
        atomic_write_text(link, "mine\nmanaged\n")
        self.assertTrue(link.is_symlink())
        self.assertEqual(real.read_text(), "mine\nmanaged\n")

    def test_toml_mcp_command_is_escaped(self):
        path = self.home / ".codex"
        path.mkdir()
        with patch.object(hub, "ROOT", Path('/tmp/my "hub"/x')):
            hub_global.register_mcp("codex")
        text = (path / "config.toml").read_text()
        self.assertIn('command = "/tmp/my \\"hub\\"/x/playbook-relay"', text)

    def test_uninstall_without_a_record_removes_nothing_and_with_one_cleans_every_tool(self):
        claude_doc, codex_doc = self.home / ".claude/CLAUDE.md", self.home / ".codex/AGENTS.md"
        for doc in (claude_doc, codex_doc):
            doc.parent.mkdir(parents=True)
            hub_global._write_text_block(doc, "managed", hub_global.BEGIN, hub_global.END)
        with patch.object(hub_global, "register_mcp", return_value="removed"), patch("hub_hooks.remove_one", return_value=["x"]):
            self.assertIn("Nothing is recorded", hub_global.uninstall_global()[0])
            self.assertIn(hub_global.BEGIN, codex_doc.read_text())  # another checkout's install is untouched
            hub_global.state_file().write_text(json.dumps({"target": "claude", "files": {}}))
            hub_global.uninstall_global()
        for doc in (claude_doc, codex_doc):  # codex was configured by an earlier install, not the last one
            self.assertTrue(not doc.exists() or hub_global.BEGIN not in doc.read_text())

    def test_a_symlinked_tool_folder_skips_skills_for_that_tool_only(self):
        dotfiles = self.home.parent / "dotfiles" / "claude"
        dotfiles.mkdir(parents=True)
        (self.home / ".claude").symlink_to(dotfiles)
        self.assertEqual(hub_global._symlinked_roots(["claude", "codex"]), {"claude": "~/.claude"})
        self.assertEqual(hub_global._symlinked_roots(["codex"]), {})

    def test_hub_edits_are_visible_without_reinstalling(self):
        item = make_item(self.source, "alpha")
        self.install([item])
        (self.source / item["path"]).write_text("changed upstream", encoding="utf-8")
        self.assertEqual((self.home / ".claude/skills/alpha/SKILL.md").read_text(), "changed upstream")

    def test_existing_user_skill_is_kept_and_reported(self):
        mine = self.home / ".claude/skills/alpha"
        mine.mkdir(parents=True)
        (mine / "SKILL.md").write_text("mine")
        report = {}
        self.install([make_item(self.source, "alpha"), make_item(self.source, "beta")], skip_conflicts=True, report=report)
        self.assertEqual((mine / "SKILL.md").read_text(), "mine")
        self.assertIn(".claude/skills/alpha", report["skipped"])
        self.assertTrue((self.home / ".claude/skills/beta").is_symlink())

    def test_conflicts_still_abort_without_skip_flag(self):
        (self.home / ".claude/skills/alpha").mkdir(parents=True)
        with self.assertRaises(ValueError):
            self.install([make_item(self.source, "alpha")], tools="claude")

    def test_opencode_uses_xdg_config_dir(self):
        self.install([make_item(self.source, "alpha")], tools="opencode")
        self.assertTrue((self.home / ".config/opencode/skills/alpha").is_symlink())

    def test_detection_needs_the_tool_directory_not_just_a_shared_parent(self):
        (self.home / ".config").mkdir()
        (self.home / ".gemini").mkdir()
        with patch("shutil.which", return_value=None):
            self.assertEqual(hub_global.detect_tools(), ["gemini"])

    def test_legacy_env_names_still_work(self):
        legacy = self.home / "legacy"
        legacy.mkdir()
        with patch.dict(os.environ, {"HUB_HOME": str(legacy)}):
            os.environ.pop("PLAYBOOK_RELAY_HOME", None)
            self.assertEqual(hub_global.home(), legacy.resolve())

    def test_old_ownership_file_is_migrated_to_the_new_name(self):
        (self.source / ".hub-global-state.json").write_text('{"files": {}}')
        path = hub_global.state_file()
        self.assertEqual(path.name, ".playbook-relay-global.json")
        self.assertTrue(path.exists())
        self.assertFalse((self.source / ".hub-global-state.json").exists())

    def test_blocks_written_under_the_old_marker_names_are_migrated(self):
        path = self.home / "CLAUDE.md"
        path.write_text("# mine\n\n<!-- skills-hub:begin -->\nold text\n<!-- skills-hub:end -->\n")
        hub_global._write_text_block(path, "new text\n", hub_global.BEGIN, hub_global.END)
        text = path.read_text()
        self.assertNotIn("skills-hub", text)
        self.assertNotIn("old text", text)
        self.assertIn("new text", text)
        self.assertTrue(text.startswith("# mine"))
        hub_global._remove_text_block(path, hub_global.BEGIN, hub_global.END)
        self.assertEqual(path.read_text(), "# mine\n")

    def test_legacy_block_is_removed_on_uninstall_even_if_never_migrated(self):
        path = self.home / "AGENTS.md"
        path.write_text("# mine\n\n<!-- skills-hub:begin -->\nold\n<!-- skills-hub:end -->\n")
        self.assertTrue(hub_global._remove_text_block(path, hub_global.BEGIN, hub_global.END))
        self.assertEqual(path.read_text(), "# mine\n")

    def test_legacy_mcp_name_is_migrated_in_json_configs(self):
        path = self.home / ".gemini/settings.json"
        path.parent.mkdir()
        path.write_text(json.dumps({"mcpServers": {"unified-skills-hub": {"command": "old"}, "other": {"command": "x"}}}))
        hub_global.register_mcp("gemini")
        servers = json.loads(path.read_text())["mcpServers"]
        self.assertEqual(sorted(servers), ["other", "playbook-relay"])
        hub_global.register_mcp("gemini", remove=True)
        self.assertEqual(list(json.loads(path.read_text())["mcpServers"]), ["other"])

    def test_text_block_round_trip_preserves_user_content(self):
        path = self.home / "AGENTS.md"
        path.write_text("# mine\n")
        hub_global._write_text_block(path, "hub text\n", hub_global.BEGIN, hub_global.END)
        hub_global._write_text_block(path, "hub text v2\n", hub_global.BEGIN, hub_global.END)
        text = path.read_text()
        self.assertEqual(text.count(hub_global.BEGIN), 1)
        self.assertIn("v2", text)
        self.assertTrue(hub_global._remove_text_block(path, hub_global.BEGIN, hub_global.END))
        self.assertEqual(path.read_text(), "# mine\n")

    def test_block_only_file_is_deleted_on_removal(self):
        path = self.home / "G.md"
        hub_global._write_text_block(path, "x\n", hub_global.BEGIN, hub_global.END)
        hub_global._remove_text_block(path, hub_global.BEGIN, hub_global.END)
        self.assertFalse(path.exists())

    def test_json_mcp_merges_backs_up_and_removes(self):
        path = self.home / ".gemini/settings.json"
        path.parent.mkdir()
        path.write_text(json.dumps({"theme": "dark", "mcpServers": {"other": {"command": "x"}}}))
        hub_global.register_mcp("gemini")
        data = json.loads(path.read_text())
        self.assertEqual(data["theme"], "dark")
        self.assertIn("other", data["mcpServers"])
        self.assertEqual(data["mcpServers"]["playbook-relay"]["args"], ["mcp"])
        self.assertTrue(path.with_name("settings.json.skills-hub.bak").is_file())
        hub_global.register_mcp("gemini", remove=True)
        self.assertEqual(list(json.loads(path.read_text())["mcpServers"]), ["other"])

    def test_invalid_json_config_is_never_overwritten(self):
        path = self.home / ".cursor/mcp.json"
        path.parent.mkdir()
        path.write_text("{ not json")
        with self.assertRaises(ValueError):
            hub_global.register_mcp("cursor")
        self.assertEqual(path.read_text(), "{ not json")

    def test_toml_mcp_skips_unmanaged_entry_and_manages_its_own_block(self):
        path = self.home / ".codex/config.toml"
        path.parent.mkdir()
        path.write_text('[mcp_servers.playbook_relay]\ncommand = "custom"\n')
        self.assertTrue(hub_global.register_mcp("codex").startswith("skipped"))
        self.assertIn("custom", path.read_text())
        path.write_text('[model]\nname = "x"\n')
        hub_global.register_mcp("codex")
        hub_global.register_mcp("codex")
        self.assertEqual(path.read_text().count("[mcp_servers.playbook_relay]"), 1)
        hub_global.register_mcp("codex", remove=True)
        self.assertEqual(path.read_text(), '[model]\nname = "x"\n')

    def test_uninstall_removes_router_symlink_but_not_user_files(self):
        item = make_item(self.source, "alpha")
        router = make_item(self.source, "playbook-relay-router", repo="hub/token-suite")
        router["id"] = hub.ROUTER_ID
        self.install([item, router], tools="claude")
        mine = self.home / ".claude/skills/mine"
        mine.mkdir()
        hub_global.uninstall_global()
        self.assertTrue(mine.is_dir())
        self.assertFalse((self.home / ".claude/skills/alpha").exists())
        self.assertFalse((self.home / ".claude/skills/playbook-relay-router").is_symlink())
        self.assertFalse(hub_global.state_file().exists())


class PartialCheckoutTests(unittest.TestCase):
    """A fresh clone has the shipped catalog but few or no upstream repositories on disk."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.addCleanup(patch.stopall)
        (self.root / "sources-manifest.json").write_text(json.dumps({"repositories": [
            {"id": "a/b", "local_path": "sources/a-b", "url": "https://example.invalid/a-b.git"}]}))

    def test_catalog_rebuild_refuses_when_upstream_is_missing(self):
        import build_catalog
        with patch.object(build_catalog, "ROOT", self.root), \
                patch.object(build_catalog, "MANIFEST_PATH", self.root / "sources-manifest.json"):
            with self.assertRaises(SystemExit) as raised:
                build_catalog.build_catalog()
        self.assertIn("Refusing to rebuild", str(raised.exception))
        self.assertFalse((self.root / "catalog").exists())

    def test_update_does_not_rebuild_catalog_without_upstream_repos(self):
        with patch.object(hub, "ROOT", self.root), patch.object(hub, "MANIFEST_PATH", self.root / "sources-manifest.json"), \
                patch.object(hub_global, "build_all_indexes") as rebuild_index, patch("subprocess.run") as run:
            lines = hub_global.refresh_catalog(upstream=False)
        self.assertTrue(any("Catalog not rebuilt" in line for line in lines))
        run.assert_not_called()
        rebuild_index.assert_called_once()

    def test_missing_source_of_an_unfetched_repo_is_not_a_pack_error(self):
        with patch.object(hub, "ROOT", self.root), patch.object(hub, "MANIFEST_PATH", self.root / "sources-manifest.json"):
            self.assertFalse(hub.repo_fetched("a/b"))
            self.assertTrue(hub.repo_fetched("not/in-manifest"))


class LicenseTests(unittest.TestCase):
    def test_classify(self):
        self.assertEqual(licenses.classify("MIT License\n\nPermission is hereby granted, free of charge, to any person"), "MIT")
        self.assertEqual(licenses.classify("Apache License\nVersion 2.0, January 2004"), "Apache-2.0")
        self.assertEqual(licenses.classify("GNU AFFERO GENERAL PUBLIC LICENSE Version 3"), "AGPL-3.0")
        self.assertEqual(licenses.classify("All rights reserved by ACME"), "custom")

    def test_risk(self):
        self.assertEqual(licenses.risk("MIT"), "ok")
        self.assertEqual(licenses.risk("GPL-3.0"), "review")
        self.assertEqual(licenses.risk("none"), "missing")

    def test_detect_reads_root_license_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "LICENSE").write_text("Permission is hereby granted, free of charge")
            self.assertEqual(licenses.detect_license(Path(tmp)), "MIT")

    def test_install_global_skips_restricted_licenses_unless_asked(self):
        from unittest.mock import patch
        calls = []
        with patch.object(hub_global, "install_global", side_effect=lambda *a, **k: calls.append(k) or []), \
                patch.object(hub_global, "parse_tools", return_value=["claude"]):
            for argv, expected in ((["install-global"], True), (["install-global", "--all-licenses"], False)):
                hub_global.cmd_install_global(hub.build_parser().parse_args(argv))
                self.assertEqual(calls[-1]["permissive_only"], expected, argv)

    def test_global_instructions_ask_for_keywords_not_whole_sentences(self):
        body = hub_global.instruction_body()
        self.assertIn("3-6 topic keywords", body)
        self.assertIn("plan \"<keywords>\"", body)

    def test_global_instructions_enforce_stop_and_ask_before_assuming(self):
        body = hub_global.instruction_body()
        self.assertIn("Never silently assume or auto-decide", body)
        self.assertIn("STOP and ask the user", body)


if __name__ == "__main__":
    unittest.main()
