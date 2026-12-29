import os
import shutil
import subprocess
import sys
import tempfile
import unittest

CHECK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "check_stamp.py")
SKILL = ".agents/skills/grill-async"


class PullRequest(unittest.TestCase):
    """A repo whose main holds the skill at stamp 2026-12-29a, and a branch for the pull request."""

    def setUp(self):
        self.repo = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.repo, ignore_errors=True)
        self.git("init", "-q", "-b", "main")
        self.write(f"{SKILL}/board.sh", 'set -euo pipefail\nSTAMP="2026-12-29a"\n')
        self.write(f"{SKILL}/SKILL.md", "# The skill\n\nVersion stamp: `2026-12-29a`\n\nA rule.\n")
        self.write(f"{SKILL}/agents/openai.yaml", "name: grill-async\n")
        self.write("README.md", "Home\n")
        self.commit()
        self.git("checkout", "-q", "-b", "change")

    def git(self, *args):
        subprocess.run(["git", "-c", "user.name=test", "-c", "user.email=test@example.com", *args],
                       cwd=self.repo, check=True, capture_output=True)

    def write(self, path, text):
        full = os.path.join(self.repo, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w") as file:
            file.write(text)

    def edit(self, path, old, new):
        with open(os.path.join(self.repo, path)) as file:
            self.write(path, file.read().replace(old, new))

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "change")

    def raise_stamp(self, *paths):
        for path in paths:
            self.edit(f"{SKILL}/{path}", "2026-12-29a", "2026-12-30a")

    def check(self):
        done = subprocess.run([sys.executable, CHECK, "main"], cwd=self.repo, capture_output=True, text=True)
        return done.returncode, done.stdout + done.stderr

    def test_fails_when_a_skill_file_changed_and_the_stamp_did_not(self):
        self.edit(f"{SKILL}/SKILL.md", "A rule.", "Another rule.")
        self.commit()
        code, out = self.check()
        self.assertEqual(code, 1, out)
        self.assertIn(f"{SKILL}/SKILL.md", out)
        self.assertIn("Raise the version stamp", out)

    def test_fails_for_a_new_or_removed_skill_file_too(self):
        self.write(f"{SKILL}/notes.md", "new\n")
        self.assertEqual(self.check()[0], 1)
        self.commit()
        self.assertEqual(self.check()[0], 1)
        self.git("rm", "-q", f"{SKILL}/notes.md", f"{SKILL}/agents/openai.yaml")
        self.commit()
        code, out = self.check()
        self.assertEqual(code, 1, out)
        self.assertIn(f"{SKILL}/agents/openai.yaml", out)

    def test_passes_when_the_stamp_was_raised_with_the_change(self):
        self.edit(f"{SKILL}/SKILL.md", "A rule.", "Another rule.")
        self.raise_stamp("SKILL.md", "board.sh")
        self.commit()
        code, out = self.check()
        self.assertEqual(code, 0, out)

    def test_passes_when_no_skill_file_changed(self):
        self.write("README.md", "Home, again\n")
        self.write("scripts/grill-async/test_board.py", "import unittest\n")
        self.commit()
        code, out = self.check()
        self.assertEqual(code, 0, out)

    def test_passes_when_main_moved_on_without_this_branch(self):
        self.git("checkout", "-q", "main")
        self.edit(f"{SKILL}/SKILL.md", "A rule.", "Main's rule.")
        self.raise_stamp("SKILL.md", "board.sh")
        self.commit()
        self.git("checkout", "-q", "change")
        self.write("README.md", "Home, again\n")
        self.commit()
        code, out = self.check()
        self.assertEqual(code, 0, out)

    def test_fails_when_the_skill_text_and_the_script_carry_different_stamps(self):
        self.raise_stamp("board.sh")
        self.commit()
        code, out = self.check()
        self.assertEqual(code, 1, out)
        self.assertIn("2026-12-29a", out)
        self.assertIn("2026-12-30a", out)

    def test_passes_when_main_has_no_stamp_yet(self):
        self.git("checkout", "-q", "main")
        self.edit(f"{SKILL}/board.sh", 'STAMP="2026-12-29a"\n', "")
        self.edit(f"{SKILL}/SKILL.md", "Version stamp: `2026-12-29a`\n", "")
        self.commit()
        self.git("checkout", "-q", "-B", "change")
        self.write(f"{SKILL}/board.sh", 'STAMP="2026-12-29a"\n')
        self.edit(f"{SKILL}/SKILL.md", "A rule.", "Version stamp: `2026-12-29a`")
        self.commit()
        code, out = self.check()
        self.assertEqual(code, 0, out)


if __name__ == "__main__":
    unittest.main()
