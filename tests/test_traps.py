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
