"""The generator against a real throwaway Syncthing, one test per known trap.

Each test builds a small repo, generates the rules, lets Syncthing scan the
folder, and runs verify. verify exiting 0 means Syncthing holds exactly the
files git ignores (less the never-synced ones) and no file git owns.
"""

import os
import subprocess
import sys
import unittest
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_verify import FOLDER, LAUNCHER, VerifyBase, git  # noqa: E402


class TrapTest(VerifyBase):
    def setUp(self):
        super().setUp()
        git(self.repo, "init")

    def commit(self, *paths):
        git(self.repo, "add", "-f", *paths)
        git(self.repo, "commit", "-m", "c")

    def files(self, *paths):
        for p in paths:
            self.write(p, p)

    def assert_clean(self):
        subprocess.run([sys.executable, LAUNCHER, self.repo], check=True,
                       capture_output=True, env=self.env)
        self.add_folder()
        r = self.verify()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r

    def indexed(self, path):
        q = urllib.parse.quote
        try:
            info = self.api("GET", f"/rest/db/file?folder={q(FOLDER)}&file={q(path)}")
        except Exception:
            return False
        loc = info.get("local") or {}
        return bool(loc.get("modifiedBy")) and not loc.get("ignored") \
            and not loc.get("deleted") and not loc.get("invalid")

    def test_a_tracked_file_an_ignore_rule_matches_stays_with_git(self):
        self.write(".gitignore", "*.log\n")
        self.files("kept.log", "loose.log")
        self.commit(".gitignore", "kept.log")
        self.assert_clean()
        self.assertFalse(self.indexed("kept.log"))
        self.assertTrue(self.indexed("loose.log"))

    def test_an_uncommitted_subfolder_gitignore_counts(self):
        self.write(".gitignore", "")
        self.commit(".gitignore")
        self.write("sub/.gitignore", "notes.txt\n")
        self.files("sub/notes.txt", "sub/other.txt")
        self.assert_clean()
        self.assertTrue(self.indexed("sub/notes.txt"))

    def test_a_negated_directory_only_rule(self):
        self.write(".gitignore", "/out/*\n!/out/keep/\n")
        self.files("out/junk.txt", "out/keep/file.txt")
        self.commit(".gitignore", "out/keep/file.txt")
        self.assert_clean()
        self.assertTrue(self.indexed("out/junk.txt"))
        self.assertFalse(self.indexed("out/keep/file.txt"))

    def test_an_allow_list_gitignore(self):
        self.write(".gitignore", "*\n!*/\n!*.md\n!.gitignore\n")
        self.files("notes.md", "sub/more.md", "scratch.txt", "sub/data.csv")
        self.commit(".gitignore", "notes.md", "sub/more.md")
        self.assert_clean()
        self.assertTrue(self.indexed("scratch.txt"))
        self.assertTrue(self.indexed("sub/data.csv"))
        self.assertFalse(self.indexed("sub/more.md"))

    def test_double_star_in_the_middle_matches_zero_or_more_folders(self):
        self.write(".gitignore", "docs/**/draft.md\n")
        self.files("docs/draft.md", "docs/a/b/draft.md", "docs/a/final.md")
        self.commit(".gitignore", "docs/a/final.md")
        self.assert_clean()
        self.assertTrue(self.indexed("docs/draft.md"))
        self.assertTrue(self.indexed("docs/a/b/draft.md"))

    def test_rooted_and_unrooted_patterns(self):
        self.write(".gitignore", "/top.txt\nany.txt\n")
        self.files("top.txt", "sub/top.txt", "any.txt", "sub/deep/any.txt")
        self.commit(".gitignore", "sub/top.txt")
        self.assert_clean()
        self.assertTrue(self.indexed("top.txt"))
        self.assertFalse(self.indexed("sub/top.txt"))
        self.assertTrue(self.indexed("sub/deep/any.txt"))

    def test_agent_worktrees_are_never_synced(self):
        self.write(".gitignore", ".claude/worktrees/\n.xv/worktrees/\n")
        self.files(".claude/worktrees/a/file.txt", ".xv/worktrees/b/file.txt")
        self.commit(".gitignore")
        self.assert_clean()
        self.assertFalse(self.indexed(".claude/worktrees/a/file.txt"))
        self.assertFalse(self.indexed(".xv/worktrees/b/file.txt"))

    def test_a_hand_written_star_above_the_include_syncs_nothing(self):
        self.write(".gitignore", "draft.txt\n")
        self.files("draft.txt")
        self.commit(".gitignore")
        self.write(".stignore", "*\n#include .stignore-git\n")
        r = subprocess.run([sys.executable, LAUNCHER, self.repo],
                           capture_output=True, text=True, env=self.env)
        self.assertIn("nothing in the repo is synced", r.stderr)
        self.add_folder()
        v = self.verify()
        self.assertNotEqual(v.returncode, 0, v.stdout)
        self.assertEqual(self.count(v.stdout, "ignored but NOT synced"), 1)
        self.assertFalse(self.indexed("draft.txt"))


if __name__ == "__main__":
    unittest.main()
