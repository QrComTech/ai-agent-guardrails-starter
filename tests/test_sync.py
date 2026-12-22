import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import sync  # noqa: E402


def run_sync(root: Path, *args: str):
    return subprocess.run([sys.executable, str(root / "sync.py"), *args], capture_output=True, text=True)


class GeneratedFileTests(unittest.TestCase):
    def setUp(self):
        self.files = sync.generated_files()

    def test_expected_files(self):
        self.assertEqual(set(self.files), {
            "CLAUDE.md", "GEMINI.md", ".github/copilot-instructions.md", ".cursor/rules/agents.mdc",
            ".claude/settings.json", ".kiro/agents/guarded.json"})

    def test_committed_files_are_current(self):
        for rel, text in self.files.items():
            with self.subTest(rel=rel):
                self.assertEqual((ROOT / rel).read_text(encoding="utf-8"), text)

    def test_every_file_has_marker(self):
        for rel, text in self.files.items():
            with self.subTest(rel=rel):
                self.assertIn(sync.MARK, text)

    def test_markdown_pointers(self):
        self.assertIn("@AGENTS.md", self.files["CLAUDE.md"])
        self.assertIn("@AGENTS.md", self.files["GEMINI.md"])
        self.assertIn("AGENTS.md", self.files[".github/copilot-instructions.md"])

    def test_cursor_frontmatter(self):
        text = self.files[".cursor/rules/agents.mdc"]
        self.assertTrue(text.startswith("---\ndescription: Team rules\nalwaysApply: true\n---\n"))
        self.assertIn("AGENTS.md", text)

    def test_claude_settings(self):
        s = json.loads(self.files[".claude/settings.json"])
        deny = s["permissions"]["deny"]
        self.assertIn("Bash(git push --force)", deny)
        self.assertIn("Bash(git push --force *)", deny)
        hook = s["hooks"]["PreToolUse"][0]
        self.assertEqual(hook["matcher"], "Bash")
        self.assertEqual(hook["hooks"][0]["command"], 'python3 "$CLAUDE_PROJECT_DIR/guard.py"')

    def test_kiro_agent(self):
        a = json.loads(self.files[".kiro/agents/guarded.json"])
        g = sync.load_rules()
        self.assertEqual(a["name"], "guarded")
        self.assertEqual(a["resources"], ["file://AGENTS.md"])
        self.assertIn("AGENTS.md", a["prompt"])
        self.assertEqual(a["toolsSettings"]["execute_bash"]["deniedCommands"], sync.deny_regex(g))
        rule = a["permissions"]["rules"][0]
        self.assertEqual((rule["capability"], rule["effect"]), ("shell", "deny"))
        self.assertEqual(rule["match"], sync.deny_globs(g))
        hook = a["hooks"]["preToolUse"][0]
        self.assertEqual(hook["matcher"], "execute_bash")
        self.assertIn("guard.py", hook["command"])


class CheckCommandTests(unittest.TestCase):
    def make_copy(self) -> Path:
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        shutil.copytree(ROOT, tmp / "repo", ignore=shutil.ignore_patterns(".git", "__pycache__"))
        return tmp / "repo"

    def test_check_passes(self):
        r = run_sync(ROOT, "check")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("OK", r.stdout)

    def test_check_fails_on_stale_file(self):
        repo = self.make_copy()
        (repo / "CLAUDE.md").write_text("edited by hand\n", encoding="utf-8")
        r = run_sync(repo, "check")
        self.assertEqual(r.returncode, 1)
        self.assertIn("CLAUDE.md is stale", r.stdout)

    def test_check_fails_on_missing_file(self):
        repo = self.make_copy()
        (repo / ".kiro" / "agents" / "guarded.json").unlink()
        r = run_sync(repo, "check")
        self.assertEqual(r.returncode, 1)
        self.assertIn("missing", r.stdout)

    def test_check_fails_when_rule_stops_matching_a_deny_probe(self):
        repo = self.make_copy()
        g = json.loads((repo / "guardrails.json").read_text(encoding="utf-8"))
        g["deny"] = g["deny"][1:]  # drops the force-push rule
        (repo / "guardrails.json").write_text(json.dumps(g), encoding="utf-8")
        r = run_sync(repo, "check")
        self.assertEqual(r.returncode, 1)
        self.assertIn("not denied (should be)", r.stdout)

    def test_check_fails_on_broken_rules_file(self):
        repo = self.make_copy()
        (repo / "guardrails.json").write_text("{ broken", encoding="utf-8")
        r = run_sync(repo, "check")
        self.assertEqual(r.returncode, 1)
        self.assertIn("FAIL", r.stdout)

    def test_sync_regenerates_stale_file(self):
        repo = self.make_copy()
        (repo / "GEMINI.md").write_text("edited by hand\n", encoding="utf-8")
        self.assertEqual(run_sync(repo).returncode, 0)
        self.assertEqual(run_sync(repo, "check").returncode, 0)

    def test_unknown_argument_fails(self):
        self.assertEqual(run_sync(ROOT, "bogus").returncode, 1)


if __name__ == "__main__":
    unittest.main()
