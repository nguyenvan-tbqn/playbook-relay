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
import check_public


class LeakScanTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        (self.root / "private/skills/secret-skill").mkdir(parents=True)
        (self.root / "private/ranking.py").write_text("SECRET_TABLE = {}\n\ndef factor(i, t, q):\n    return 1.0\n\ndef helper_function():\n    pass\n")
        (self.root / "private/tuning.json").write_text('{"secret_weight": 0.77, "synonyms": {"phrase": ["w"]}}')
        patcher = patch.object(check_public, "ROOT", self.root)
        patcher.start()
        self.addCleanup(patcher.stop)

    def scan(self, files):
        return check_public.scan(list(files), lambda rel: files[rel])

    def test_clean_files_pass(self):
        self.assertEqual(self.scan({"README.md": "hello world", "scripts/a.py": "x = 1"}), [])

    def test_private_path_tracked_is_flagged(self):
        self.assertTrue(any("private overlay file is tracked" in h for h in self.scan({"private/ranking.py": "x"})))

    def test_private_skill_name_is_flagged_but_substrings_are_not(self):
        self.assertTrue(self.scan({"README.md": "uses secret-skill daily"}))
        self.assertEqual(self.scan({"README.md": "a not-secret-skill-like thing"}), [])

    def test_private_identifiers_and_tuning_keys_are_flagged_hook_names_are_not(self):
        self.assertTrue(self.scan({"a.py": "SECRET_TABLE = 1"}))
        self.assertTrue(self.scan({"a.py": "secret_weight = 3"}))
        self.assertTrue(self.scan({"a.py": "helper_function()"}))
        self.assertEqual(self.scan({"a.py": "def factor(i, t, q): pass"}), [])

    def test_tuned_number_only_matters_on_ranking_lines(self):
        self.assertTrue(self.scan({"docs/x.md": "the penalty is 0.77 per word"}))
        self.assertEqual(self.scan({"docs/x.md": "version 0.77 released"}), [])

    def test_distinctive_names_need_underscore_or_caps(self):
        self.assertTrue(check_public.distinctive("some_long_name"))
        self.assertTrue(check_public.distinctive("GENERICS"))
        self.assertFalse(check_public.distinctive("assess"))
        self.assertFalse(check_public.distinctive("specificity"))


if __name__ == "__main__":
    unittest.main()
