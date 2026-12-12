import os
import subprocess
import tempfile
import unittest
from pathlib import Path

INSTALL = Path(__file__).resolve().parent.parent / "scripts" / "install-hooks.sh"
LINE = 'sh "$(git rev-parse --show-toplevel)/scripts/pre-commit-policy.sh" || exit 1'


class InstallHooks(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name) / "repo"
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        self.hook = self.repo / ".git" / "hooks" / "pre-commit"
        self.hook.parent.mkdir(parents=True, exist_ok=True)

    def install(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        return subprocess.run(["sh", str(INSTALL)], cwd=str(self.repo), capture_output=True, text=True, env=env)

    def test_review_gate_hook_is_left_byte_identical(self):
        body = '#!/bin/sh\nexec python3 "/x/scripts/review_commit_gate.py" --pre-commit --repo "$(git rev-parse --show-toplevel)"\n'
        self.hook.write_text(body)
        r = self.install()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.hook.read_text(), body)
        self.assertIn("review gate", r.stdout)

    def test_no_hook_gets_the_standalone_policy_hook(self):
        r = self.install()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(LINE, self.hook.read_text())
        self.assertTrue(os.access(self.hook, os.X_OK))

    def test_foreign_hook_gets_the_policy_line_before_exec(self):
        self.hook.write_text("#!/bin/sh\nexec true\n")
        r = self.install()
        self.assertEqual(r.returncode, 0, r.stderr)
        lines = self.hook.read_text().splitlines()
        self.assertLess(lines.index(LINE), lines.index("exec true"))


if __name__ == "__main__":
    unittest.main()
