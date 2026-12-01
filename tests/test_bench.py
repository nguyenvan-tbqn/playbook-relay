import importlib.util
import os
import sys
import unittest
from pathlib import Path

os.environ["PLAYBOOK_RELAY_PRIVATE"] = "off"
REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
import check_public

AT = "@"  # addresses are assembled at run time so this file does not trip the leak check it tests


def load_bench():
    spec = importlib.util.spec_from_file_location("bench_run", REPO / "bench" / "run.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class RedactionTests(unittest.TestCase):
    def test_bench_answers_never_keep_an_email_address(self):
        bench = load_bench()
        text = f'LABEL maintainer="someone{AT}corp.test"\nUse {AT}pytest.fixture and x{AT}y.io'
        out = bench.redact(text)
        self.assertNotIn(f"someone{AT}corp", out)
        self.assertNotIn(f"x{AT}y.io", out)
        self.assertIn(f"{AT}pytest.fixture", out)


class EmailLeakCheckTests(unittest.TestCase):
    def scan(self, text):
        return [h for h in check_public.scan(["doc.md"], lambda rel: text) if "email" in h]

    def test_an_unexpected_email_address_is_a_leak(self):
        self.assertEqual(len(self.scan(f"contact: someone{AT}corp.test")), 1)
        self.assertEqual(len(self.scan(f'LABEL maintainer="me{AT}work-mail.test"')), 1)
        self.assertEqual(len(self.scan(f"json string with a backslash: \\\"me{AT}work-mail.test\\\"")), 1)

    def test_the_published_contact_reserved_domains_and_decorators_are_fine(self):
        self.assertEqual(self.scan(f"mail nguyenvan.tbqn{AT}gmail.com or a{AT}example.com, a{AT}sub.example.org"), [])
        self.assertEqual(self.scan(f"line\\n{AT}pytest.fixture\\n{AT}pytest.mark.slow and {AT}latest"), [])


if __name__ == "__main__":
    unittest.main()
