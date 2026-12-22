import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import guard  # noqa: E402
import sync  # noqa: E402


def run_hook(payload, root: Path = ROOT, raw: str | None = None):
    data = raw if raw is not None else json.dumps(payload)
    return subprocess.run([sys.executable, str(root / "guard.py")], input=data,
                          capture_output=True, text=True)


class ProbeTests(unittest.TestCase):
    def setUp(self):
        self.rules = guard.load()

    def test_deny_probes_are_blocked(self):
        for cmd in sync.PROBES["deny"]:
            with self.subTest(cmd=cmd):
                self.assertIsNotNone(guard.verdict(cmd, self.rules))

    def test_allow_probes_are_allowed(self):
        for cmd in sync.PROBES["allow"]:
            with self.subTest(cmd=cmd):
                self.assertIsNone(guard.verdict(cmd, self.rules))

    def test_newline_cannot_hide_a_second_command(self):
        self.assertIsNotNone(guard.verdict("echo ok\ngit push --force", self.rules))


class HookPayloadTests(unittest.TestCase):
    def test_claude_code_block(self):
        r = run_hook({"tool_name": "Bash", "tool_input": {"command": "git push origin main"}})
        self.assertEqual(r.returncode, 2)
        self.assertIn("Blocked by team guardrail", r.stderr)

    def test_claude_code_allow(self):
        r = run_hook({"tool_name": "Bash", "tool_input": {"command": "git status"}})
        self.assertEqual(r.returncode, 0)

    def test_kiro_block(self):
        r = run_hook({"hook_event_name": "preToolUse", "tool_name": "execute_bash",
                      "tool_input": {"command": "rm -rf ~"}})
        self.assertEqual(r.returncode, 2)

    def test_kiro_camel_case_and_string_input(self):
        r = run_hook({"toolName": "execute_bash", "toolInput": json.dumps({"command": "gh pr merge 3"})})
        self.assertEqual(r.returncode, 2)

    def test_non_shell_payload_is_allowed(self):
        r = run_hook({"tool_name": "Read", "tool_input": {"file_path": "README.md"}})
        self.assertEqual(r.returncode, 0)

    def test_empty_and_invalid_stdin_are_allowed(self):
        self.assertEqual(run_hook(None, raw="").returncode, 0)
        self.assertEqual(run_hook(None, raw="not json").returncode, 0)

    def test_test_mode(self):
        r = subprocess.run([sys.executable, str(ROOT / "guard.py"), "--test", "git push -f"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0)
        self.assertTrue(r.stdout.startswith("BLOCK"))
        r = subprocess.run([sys.executable, str(ROOT / "guard.py"), "--test", "git status"],
                           capture_output=True, text=True)
        self.assertEqual(r.stdout.strip(), "ALLOW")


class FailClosedTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        shutil.copy(ROOT / "guard.py", self.tmp / "guard.py")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.harmless = {"tool_name": "Bash", "tool_input": {"command": "ls"}}

    def test_missing_rules_file_blocks(self):
        r = run_hook(self.harmless, root=self.tmp)
        self.assertEqual(r.returncode, 2)
        self.assertIn("blocking shell commands", r.stderr)

    def test_invalid_json_rules_block(self):
        (self.tmp / "guardrails.json").write_text("{ broken", encoding="utf-8")
        self.assertEqual(run_hook(self.harmless, root=self.tmp).returncode, 2)

    def test_bad_regex_blocks(self):
        (self.tmp / "guardrails.json").write_text(
            json.dumps({"deny": [{"why": "x", "regex": "(unclosed", "prefixes": []}]}), encoding="utf-8")
        self.assertEqual(run_hook(self.harmless, root=self.tmp).returncode, 2)

    def test_missing_deny_key_blocks(self):
        (self.tmp / "guardrails.json").write_text("{}", encoding="utf-8")
        self.assertEqual(run_hook(self.harmless, root=self.tmp).returncode, 2)


if __name__ == "__main__":
    unittest.main()
