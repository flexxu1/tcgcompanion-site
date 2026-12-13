import datetime
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
POLICY = os.path.join(REPO, "privacy-policy.html")
EXTENSION = os.environ.get("TCGC_EXTENSION_REPO") or os.path.expanduser("~/migration/projects/tcgplayer-companion")
HAVE_EXTENSION = os.path.isdir(os.path.join(EXTENSION, "share", "api", "src"))


def _verified_day():
    with open(POLICY, encoding="utf-8") as handle:
        found = re.search(r"Last verified against the extension source on (\d{1,2} \w+ \d{4})", handle.read())
    if not found:
        return datetime.date.today().isoformat()
    return datetime.datetime.strptime(found.group(1), "%d %B %Y").date().isoformat()


TODAY = _verified_day()
SHIPPED = ["background", "content-scripts", "dashboard", "lib", "options"]
SERVICE_FILES = ["lib/social-config.js", "share/api/src/social.js", "share/api/src/social-store.js", "share/api/src/feed.js", "share/api/src/list.js", "background/share-transport.js", "manifest.json"]


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="policy-tests-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.count = 0

    def policy_text(self):
        with open(POLICY, encoding="utf-8") as handle:
            return handle.read()

    def variant(self, old, new, count=1):
        text = self.policy_text()
        self.assertIn(old, text, "the planted edit would change nothing")
        return self.write(text.replace(old, new, count))

    def inject(self, h2, sentence):
        text = self.policy_text()
        pattern = re.compile(r"(<h2>" + re.escape(h2) + r"</h2>\s*<p>\s*)")
        self.assertTrue(pattern.search(text), "section not found")
        return self.write(pattern.sub(lambda m: m.group(1) + sentence + " ", text, count=1))

    def write(self, text):
        self.count += 1
        path = os.path.join(self.tmp, f"policy-{self.count}.html")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        return path

    def run_script(self, script, *args, env=None):
        full = dict(os.environ, POLICY_LINT_TODAY=TODAY, TCGC_EXTENSION_REPO=EXTENSION)
        full.update(env or {})
        done = subprocess.run([sys.executable, os.path.join(REPO, "scripts", script), *args], capture_output=True, text=True, env=full, cwd=self.tmp)
        return done.returncode, done.stdout + done.stderr

    def lint(self, policy, *args, env=None):
        return self.run_script("policy-lint.py", "--policy", policy, *args, env=env)

    def sync(self, policy, *args, env=None):
        return self.run_script("policy-code-sync.py", "--policy", policy, *args, env=env)

    def fails(self, result, pattern):
        code, output = result
        self.assertEqual(code, 1, output)
        self.assertRegex(output, pattern)

    def passes(self, result):
        code, output = result
        self.assertEqual(code, 0, output)

    def config_copy(self, **edits):
        import json
        target = os.path.join(self.tmp, "config")
        os.makedirs(target, exist_ok=True)
        for name in ["policy-phrases.json", "policy-data-items.json", "policy-claims.json", "policy-code-sync-baseline.json"]:
            with open(os.path.join(REPO, name), encoding="utf-8") as handle:
                data = json.load(handle)
            if name in edits:
                data = edits[name](data)
            with open(os.path.join(target, name), "w", encoding="utf-8") as handle:
                json.dump(data, handle)
        return target

    def extension_copy(self):
        target = os.path.join(self.tmp, "extension")
        for rel in SERVICE_FILES:
            os.makedirs(os.path.dirname(os.path.join(target, rel)), exist_ok=True)
            shutil.copy(os.path.join(EXTENSION, rel), os.path.join(target, rel))
        for directory in SHIPPED:
            for dirpath, dirnames, filenames in os.walk(os.path.join(EXTENSION, directory)):
                dirnames[:] = [d for d in dirnames if d != "vendor"]
                for name in filenames:
                    if name.endswith((".js", ".mjs")):
                        source = os.path.join(dirpath, name)
                        dest = os.path.join(target, os.path.relpath(source, EXTENSION))
                        os.makedirs(os.path.dirname(dest), exist_ok=True)
                        shutil.copy(source, dest)
        return target

    def edit_extension(self, repo, rel, old, new):
        path = os.path.join(repo, rel)
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
        self.assertIn(old, text, "the planted edit would change nothing")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text.replace(old, new, 1))
