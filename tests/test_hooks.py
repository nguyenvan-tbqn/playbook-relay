import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import os as _os
_os.environ["PLAYBOOK_RELAY_PRIVATE"] = "off"
REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
import hub
import hub_global
import hub_hooks
import hub_plan


def plan(confidence="high", tier=1, skill="skill:a/b/c"):
    card = {"id": skill, "type": "skill", "description": "d", "tier": tier, "license": "MIT", "when": [],
            "steps": [{"text": "do the thing", "lines": (1, 5)}], "avoid": [], "verify": [], "est_tokens": 100,
            "outline": [], "steps_kind": "procedure"}
    return {"problem": "p", "confidence": confidence, "score": 80.0, "primary": card, "support": [], "agent": None,
            "lessons": [], "parts": [], "alternatives": [], "clarify": None, "rules": hub_plan.OPERATING_RULES[:2]}


# Prompts the hook must act on, and ones it must leave alone (mixed English and Vietnamese, several found by review).
FIRE = ["The login page crashes on submit. Can you fix it?","I'm getting a 500 on /api/users, how do I fix it?","Hey, can you fix the flaky test?",
"Why is the build failing? Please fix it.","Explain the bug in auth.py and fix it","Do a security review of auth.py","Do not touch the API, just refactor utils.py",
"Have a look at the failing test and fix it","How do we fix the N+1 query?","How can we cache this?","Let’s refactor the parser please",
"please debug the failing integration test in the payments module","can you fix the failing login test in the auth module?","how do I add rate limiting to this express server?",
"implement oauth login for the dashboard app","giúp tôi sửa lỗi build trong project này","viết tài liệu hướng dẫn cài đặt cho người dùng mới","làm hết luôn cho tôi tất cả các việc còn lại",
"sửa hook để bỏ qua câu hỏi và thảo luận, chỉ chèn khi giao việc","add rate limiting to my express api","The login page crashes on submit with a 500 error"]

QUIET = ["I get this error, what is wrong?\n```\nTraceback\nValueError: bad\n```","How does JWT refresh work","Can we use Redis here","Giải thích cách JWT hoạt động","Tại sao app chậm khi build",
"Cho mình hỏi về cache","Build vs buy: which is better for a CMS?","Test coverage is 40%, is that fine?","what is the difference between a mutex and a semaphore",
"why does my react component re-render so often?","is this repo ready to publish to github","explain how the planner picks a skill for me",
"tài liệu để cho người khác sử dụng cái này đã có hết chưa","cách cài đặt của cái này vào để sử dụng như thế nào","khi public lên thì người khác sử dụng như thế nào",
"và các luồng chạy của các skill đã ổn hết chưa","What is the difference between add and remove?"]


class HookContextTests(unittest.TestCase):
    PROMPT = "please debug the failing integration test in the payments module"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.addCleanup(patch.stopall)
        patch.object(hub, "ROOT", self.root).start()
        patch.dict(os.environ, {"PLAYBOOK_RELAY_LEARN_FILE": str(self.root / "learn.jsonl")}).start()
        os.environ.pop("PLAYBOOK_RELAY_HOOK", None)

    def run_hook(self, prompt=None, session="s1", planner=None, **extra):
        payload = json.dumps({"session_id": session, "prompt": self.PROMPT if prompt is None else prompt, **extra})
        return hub_hooks.handle(payload, planner or (lambda p: plan()))

    def test_injects_labelled_playbook_as_additional_context(self):
        out = json.loads(self.run_hook())
        spec = out["hookSpecificOutput"]
        self.assertEqual(spec["hookEventName"], "UserPromptSubmit")
        self.assertIn("third-party", spec["additionalContext"])
        self.assertIn("do the thing", spec["additionalContext"])

    def test_short_three_word_actionable_prompt_is_considered_and_adds_refinement_hint(self):
        out = self.run_hook("sửa lỗi login", session="short3")
        self.assertIsNotNone(out)
        ctx = json.loads(out)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("Goal, Scope, Verification", ctx)
        self.assertIn("third-party", ctx)

    def test_skips_noise(self):
        for prompt in ("ok", "làm luôn", "/clear", "thanks!", "fix it", "", "# note to self", "!ls -la now please"):
            self.assertIsNone(self.run_hook(prompt), prompt)

    def test_questions_and_discussion_are_skipped_but_requests_are_kept(self):
        for prompt in QUIET:
            self.assertFalse(hub_hooks.should_consider(prompt), prompt)
        for prompt in FIRE:
            self.assertTrue(hub_hooks.should_consider(prompt), prompt)

    def test_hook_command_survives_a_path_with_spaces(self):
        import shlex
        with patch.object(hub, "ROOT", Path("/tmp/my skills; rm -rf x")):
            parts = shlex.split(hub_hooks.ADAPTERS["claude"].command())
        self.assertEqual(parts[1:], ["hook-context", "--tool", "claude"])
        self.assertEqual(parts[0], "/tmp/my skills; rm -rf x/playbook-relay")

    def test_hook_exits_zero_even_when_stdout_is_unusable(self):
        class Broken:
            def write(self, _):
                raise OSError("closed")

            def flush(self):
                raise OSError("closed")

        with patch("sys.stdin", __import__("io").StringIO(json.dumps({"prompt": self.PROMPT, "session_id": "x"}))), \
                patch("sys.stdout", Broken()), patch.object(hub_hooks, "handle", return_value="{}"):
            with self.assertRaises(SystemExit) as caught:
                hub_hooks.run_hook("gemini")
        self.assertEqual(caught.exception.code, 0)

    def test_medium_confidence_is_silent_by_default_but_can_be_enabled(self):
        medium = lambda p: plan("medium")  # noqa: E731
        self.assertIsNone(self.run_hook(planner=medium))
        with patch.dict(os.environ, {"PLAYBOOK_RELAY_HOOK_MIN": "medium"}):
            self.assertIsNotNone(self.run_hook(planner=medium, session="m"))
            self.assertIsNone(self.run_hook(planner=lambda p: plan("low"), session="m2"))

    def test_skips_low_confidence_and_unvetted_tier3_and_missing_plan(self):
        self.assertIsNone(self.run_hook(planner=lambda p: plan("low")))
        self.assertIsNone(self.run_hook(planner=lambda p: plan(tier=3)))
        self.assertIsNone(self.run_hook(planner=lambda p: None))

    def test_same_skill_is_injected_once_per_session_but_again_in_another(self):
        self.assertIsNotNone(self.run_hook(session="a"))
        self.assertIsNone(self.run_hook(session="a"))
        self.assertIsNotNone(self.run_hook(session="b"))
        self.assertIsNotNone(self.run_hook(session="a", planner=lambda p: plan(skill="skill:x/y/other")))

    def test_hook_never_fetches_from_the_network(self):
        with patch.dict(os.environ, {"PLAYBOOK_RELAY_NO_FETCH": "1"}), patch("subprocess.run") as run:
            (self.root / "sources-manifest.json").write_text(json.dumps({"repositories": [
                {"id": "a/b", "local_path": "sources/a-b", "url": "https://example.invalid/x.git"}]}))
            with patch.object(hub, "MANIFEST_PATH", self.root / "sources-manifest.json"):
                self.assertEqual(hub.ensure_repos(["a/b"]), ["a/b"])
        run.assert_not_called()

    def test_default_planner_stays_silent_when_the_skill_source_is_missing(self):
        with patch.object(hub.INDEX_DB_PATH.__class__, "is_file", return_value=True), \
                patch.object(hub, "open_index_db", return_value=__import__("sqlite3").connect(":memory:")), \
                patch.object(hub_plan, "make_plan", side_effect=FileNotFoundError("missing")):
            self.assertIsNone(hub_hooks.default_planner("some long enough prompt for the planner"))

    def test_disabled_by_environment(self):
        with patch.dict(os.environ, {"PLAYBOOK_RELAY_HOOK": "off"}):
            self.assertIsNone(self.run_hook())

    def test_garbage_payloads_are_ignored(self):
        for text in ("", "not json", "[]", '{"prompt": 5}', "null"):
            self.assertIsNone(hub_hooks.handle(text, lambda p: plan()))

    def test_planner_errors_never_escape_run_hook(self):
        def boom(_):
            raise RuntimeError("boom")
        with patch.object(sys, "stdin") as fake_in, patch.object(hub_hooks, "default_planner", boom), \
                self.assertRaises(SystemExit) as raised:
            fake_in.read.return_value = json.dumps({"prompt": self.PROMPT})
            hub_hooks.run_hook()
        self.assertEqual(raised.exception.code, 0)

    def test_injected_text_respects_the_token_budget(self):
        big = plan()
        big["primary"]["steps"] = [{"text": "long step " * 30, "lines": (1, 9)}] * 10
        big["lessons"] = ["lesson " * 40] * 3
        text = json.loads(self.run_hook(planner=lambda p: big))["hookSpecificOutput"]["additionalContext"]
        self.assertLess(len(text), 10_000)
        self.assertLess(len(text) // 4, hub_hooks.MAX_TOKENS + 150)


class OtherToolTests(unittest.TestCase):
    PROMPT = "please debug the failing integration test in the payments module"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.addCleanup(patch.stopall)
        patch.dict(os.environ, {"PLAYBOOK_RELAY_HOME": str(self.home), "PLAYBOOK_RELAY_LEARN_FILE": str(self.home / "l.jsonl")}).start()
        patch.object(hub, "ROOT", self.home).start()
        os.environ.pop("PLAYBOOK_RELAY_HOOK", None)

    def test_codex_uses_hooks_json_with_the_claude_schema(self):
        hub_hooks.install_one(hub_hooks.ADAPTERS["codex"])
        data = json.loads((self.home / ".codex/hooks.json").read_text())
        hook = data["hooks"]["UserPromptSubmit"][0]["hooks"][0]
        self.assertEqual((hook["type"], hook["timeout"]), ("command", 10))
        self.assertIn("hook-context --tool codex", hook["command"])
        self.assertNotIn("matcher", data["hooks"]["UserPromptSubmit"][0])

    def test_gemini_uses_beforeagent_matcher_name_and_millisecond_timeout(self):
        (self.home / ".gemini").mkdir()
        (self.home / ".gemini/settings.json").write_text('{"theme": "dark", "mcpServers": {"x": {}}}')
        hub_hooks.install_one(hub_hooks.ADAPTERS["gemini"])
        data = json.loads((self.home / ".gemini/settings.json").read_text())
        entry = data["hooks"]["BeforeAgent"][0]
        self.assertEqual(entry["matcher"], "*")
        self.assertEqual(entry["hooks"][0]["name"], "playbook-relay")
        self.assertEqual(entry["hooks"][0]["timeout"], 10000)
        self.assertEqual(data["theme"], "dark")
        self.assertIn("x", data["mcpServers"])
        hub_hooks.remove_one(hub_hooks.ADAPTERS["gemini"])
        self.assertEqual(json.loads((self.home / ".gemini/settings.json").read_text()), {"theme": "dark", "mcpServers": {"x": {}}})

    def test_gemini_output_is_json_only_without_event_name_and_silent_is_empty_object(self):
        out = hub_hooks.handle(json.dumps({"session_id": "g", "prompt": self.PROMPT}), lambda p: plan(), tool="gemini")
        self.assertEqual(list(json.loads(out)["hookSpecificOutput"]), ["additionalContext"])
        self.assertEqual(hub_hooks.ADAPTERS["gemini"].silent, "{}")
        self.assertIsNone(hub_hooks.handle(json.dumps({"prompt": "ok"}), lambda p: plan(), tool="gemini"))

    def test_sessions_are_tracked_per_tool(self):
        payload = json.dumps({"session_id": "same", "prompt": self.PROMPT})
        self.assertIsNotNone(hub_hooks.handle(payload, lambda p: plan(), tool="claude"))
        self.assertIsNotNone(hub_hooks.handle(payload, lambda p: plan(), tool="codex"))
        self.assertIsNone(hub_hooks.handle(payload, lambda p: plan(), tool="codex"))

    def test_unsupported_tools_are_rejected_clearly(self):
        with self.assertRaises(ValueError) as raised:
            hub_hooks.pick_tools("cursor")
        self.assertIn("No prompt-hook support", str(raised.exception))
        self.assertEqual(hub_hooks.handle("{}", tool="cursor"), None)

    def test_auto_detects_only_installed_tools(self):
        (self.home / ".codex").mkdir()
        self.assertEqual(hub_hooks.detect_tools(), ["codex"])


class ClaudeSettingsTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.addCleanup(patch.stopall)
        patch.dict(os.environ, {"PLAYBOOK_RELAY_HOME": str(self.home)}).start()
        self.path = self.home / ".claude/settings.json"
        self.path.parent.mkdir()

    def test_install_keeps_other_hooks_is_idempotent_and_removes_cleanly(self):
        other = {"hooks": [{"type": "command", "command": "node ~/.claude/hooks/other.js"}]}
        original = {"model": "x", "hooks": {"UserPromptSubmit": [other], "SessionStart": [other]}}
        self.path.write_text(json.dumps(original))
        hub_hooks.install_one(hub_hooks.ADAPTERS['claude'])
        hub_hooks.install_one(hub_hooks.ADAPTERS['claude'])
        data = json.loads(self.path.read_text())
        entries = data["hooks"]["UserPromptSubmit"]
        self.assertEqual(len(entries), 2)
        self.assertEqual(entries[0], other)
        self.assertIn("hook-context", entries[1]["hooks"][0]["command"])
        self.assertEqual(entries[1]["hooks"][0]["timeout"], 10)
        self.assertEqual(data["model"], "x")
        self.assertTrue(self.path.with_name("settings.json.playbook-relay.bak").is_file())
        hub_hooks.remove_one(hub_hooks.ADAPTERS['claude'])
        self.assertEqual(json.loads(self.path.read_text()), original)

    def test_install_creates_file_and_remove_cleans_empty_containers(self):
        hub_hooks.install_one(hub_hooks.ADAPTERS['claude'])
        self.assertTrue(any("hook-context" in h["command"] for e in json.loads(self.path.read_text())["hooks"]["UserPromptSubmit"] for h in e["hooks"]))
        hub_hooks.remove_one(hub_hooks.ADAPTERS['claude'])
        self.assertFalse(self.path.exists())  # we created it and it holds nothing else: no empty file, no stray backup
        self.assertFalse(self.path.with_name("settings.json.playbook-relay.bak").exists())

    def test_invalid_settings_are_never_overwritten(self):
        self.path.write_text("{ broken")
        with self.assertRaises(ValueError):
            hub_hooks.install_one(hub_hooks.ADAPTERS['claude'])
        self.assertEqual(self.path.read_text(), "{ broken")

    def test_dry_run_changes_nothing(self):
        hub_hooks.install_one(hub_hooks.ADAPTERS['claude'], dry_run=True)
        self.assertFalse(self.path.exists())

    def test_status_and_remove_when_absent(self):
        self.assertIn("installed: no", hub_hooks.status_one(hub_hooks.ADAPTERS["claude"]))
        self.assertIn("nothing to remove", hub_hooks.remove_one(hub_hooks.ADAPTERS["claude"])[0])


if __name__ == "__main__":
    unittest.main()
