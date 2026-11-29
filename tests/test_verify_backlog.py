"""`verify --all` and the real-Syncthing trap tests.

Each test drives the real launcher against a real throwaway Syncthing, using
the helpers in test_verify.py (VerifyBase) without changing them. Expected
sets come from what git ignores and tracks in each scenario, written out here.
"""

import os
import subprocess
import sys
import unittest
import urllib.error
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_verify as tv  # noqa: E402  (module import: no base-class tests collected)

LAUNCHER = tv.LAUNCHER
FOLDER = tv.FOLDER
git = tv.git


class VerifyAllTest(tv.VerifyBase):
    """`verify --all` reads the repo list: `PATH [FOLDER_ID]` per line."""

    def setUp(self):
        super().setUp()
        self.cfg_home = os.path.join(self.tmp, "cfghome")
        self.env.update(HOME=self.cfg_home,
                        XDG_CONFIG_HOME=os.path.join(self.cfg_home, ".config"))
        self.other = os.path.join(self.tmp, "other")
        os.makedirs(self.other)
        git(self.other, "init")
        with open(os.path.join(self.other, "tracked.txt"), "w", encoding="utf-8") as f:
            f.write("t")
        git(self.other, "add", "tracked.txt")
        git(self.other, "commit", "-m", "init")

    def write_list(self, *lines):
        d = os.path.join(self.cfg_home, ".config", "stignore-from-gitignore")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "repos"), "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")

    def verify_all(self):
        return subprocess.run(
            [sys.executable, LAUNCHER, "verify", "--all"],
            capture_output=True, text=True, env=self.env, timeout=180,
        )

    def test_checks_a_listed_repo_with_a_folder_id(self):
        self.make_repo()
        # No generated rules: Syncthing indexes tracked.txt, so the check fails.
        self.add_folder()
        self.write_list(f"{self.repo} {FOLDER}")
        r = self.verify_all()
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.count(r.stdout, "TRACKED FILES SYNCED"), 2)
        self.assertIn("tracked.txt", r.stdout)

    def test_skips_a_repo_with_no_folder_id_and_says_so(self):
        self.make_repo()
        self.generated_stignore()
        self.add_folder()
        self.write_list(f"{self.repo} {FOLDER}", self.other)
        r = self.verify_all()
        out = r.stdout + r.stderr
        self.assertEqual(r.returncode, 0, out)
        self.assertEqual(self.count(r.stdout, "TRACKED FILES SYNCED"), 0)
        skipped = [l for l in out.splitlines()
                   if "skip" in l.lower() and self.other in l]
        self.assertEqual(len(skipped), 1, out)
        self.assertNotIn("Traceback", out)


class SyncedTrapTest(tv.VerifyBase):
    """On a real Syncthing: which files end up in the index."""

    def indexed(self, path):
        q = urllib.parse.quote
        try:
            info = self.api("GET", f"/rest/db/file?folder={FOLDER}&file={q(path)}")
        except urllib.error.HTTPError:
            return False
        loc = (info or {}).get("local") or {}
        return (bool(loc.get("modifiedBy")) and not loc.get("deleted")
                and not loc.get("ignored") and not loc.get("invalid"))

    def last_event(self):
        ev = self.api("GET", "/rest/events?events=StateChanged&limit=1&timeout=1")
        return ev[-1]["id"] if ev else 0

    def sync_and_wait(self):
        """Generate the rules, add the folder, wait for its first full scan."""
        self.generated_stignore()
        since = self.last_event()
        self.add_folder()
        scanned = False
        for _ in range(120):
            for ev in self.api(
                    "GET", f"/rest/events?events=StateChanged&timeout=1&since={since}") or []:
                since = ev["id"]
                data = ev.get("data") or {}
                if data.get("folder") != FOLDER:
                    continue
                scanned = scanned or data.get("to") == "scanning"
                if scanned and data.get("to") == "idle":
                    return
        self.fail("the first scan did not finish")

    def commit(self, *paths, force=False):
        git(self.repo, "add", *(["-f"] if force else []), *paths)
        git(self.repo, "commit", "-m", "c")

    def expect(self, synced=(), not_synced=()):
        self.sync_and_wait()
        for p in synced:
            self.assertTrue(self.indexed(p), f"{p} should be synced")
        for p in not_synced:
            self.assertFalse(self.indexed(p), f"{p} should not be synced")

    def start_repo(self):
        git(self.repo, "init")

    def test_tracked_file_that_an_ignore_rule_matches_is_not_synced(self):
        self.start_repo()
        self.write(".gitignore", "*.log\n")
        self.write("kept.log", "tracked")
        self.write("other.log", "ignored")
        self.write("sub/deep.log", "ignored")
        self.commit(".gitignore")
        self.commit("kept.log", force=True)
        self.expect(synced=["other.log", "sub/deep.log"],
                    not_synced=["kept.log", ".gitignore"])

    def test_uncommitted_subfolder_gitignore_still_syncs_what_it_ignores(self):
        self.start_repo()
        self.write("README.md", "t")
        self.commit("README.md")
        self.write("sub/.gitignore", "notes\n")  # not committed
        self.write("sub/notes", "ignored")
        self.write("sub/deep/notes", "ignored")
        self.write("sub/other.txt", "untracked, not ignored")
        self.write("notes", "outside sub: not ignored")
        self.expect(synced=["sub/notes", "sub/deep/notes"],
                    not_synced=["sub/other.txt", "notes", "README.md"])

    def test_tracked_file_in_a_folder_kept_by_a_negated_rule_is_not_synced(self):
        self.start_repo()
        self.write(".gitignore", "/out/*\n!/out/keep/\n")
        self.write("out/keep/tracked.txt", "tracked")
        self.write("out/other/junk.txt", "ignored")
        self.write("out/top.txt", "ignored")
        self.commit(".gitignore", "out/keep/tracked.txt")
        self.expect(synced=["out/other/junk.txt", "out/top.txt"],
                    not_synced=["out/keep/tracked.txt"])

    def test_allow_list_gitignore_syncs_what_it_ignores_and_not_what_it_tracks(self):
        self.start_repo()
        self.write(".gitignore", "*\n!*/\n!*.md\n")
        self.write("README.md", "tracked, not ignored")
        self.write("tracked.txt", "tracked, ignored")
        self.write("notes.txt", "ignored")
        self.write("docs/deep/a.txt", "ignored")
        self.write("draft.md", "untracked, not ignored")
        self.commit(".gitignore", "README.md", "tracked.txt", force=True)
        self.expect(synced=["notes.txt", "docs/deep/a.txt"],
                    not_synced=["README.md", "tracked.txt", ".gitignore", "draft.md"])

    def test_ignored_file_in_a_folder_kept_by_a_named_negated_rule_is_synced(self):
        self.start_repo()
        self.write(".gitignore", "*\n!docs/\n!*.md\n")
        self.write("docs/a.md", "tracked, not ignored")
        self.write("docs/x.txt", "untracked, ignored")
        self.commit(".gitignore", "docs/a.md", force=True)
        self.expect(synced=["docs/x.txt"],
                    not_synced=["docs/a.md", ".gitignore"])

    def test_double_star_in_the_middle_matches_zero_or_more_folders(self):
        self.start_repo()
        self.write(".gitignore", "a/**/b.txt\n")
        self.commit(".gitignore")
        for p in ("a/b.txt", "a/x/b.txt", "a/x/y/b.txt", "a/x/c.txt", "x/a/b.txt"):
            self.write(p, "x")
        self.expect(synced=["a/b.txt", "a/x/b.txt", "a/x/y/b.txt"],
                    not_synced=["a/x/c.txt", "x/a/b.txt"])

    def test_rooted_pattern_matches_only_at_the_top_unrooted_at_any_depth(self):
        self.start_repo()
        self.write(".gitignore", "/top.txt\nanywhere.txt\n")
        self.commit(".gitignore")
        for p in ("top.txt", "sub/top.txt", "anywhere.txt", "sub/deep/anywhere.txt"):
            self.write(p, "x")
        self.expect(synced=["top.txt", "anywhere.txt", "sub/deep/anywhere.txt"],
                    not_synced=["sub/top.txt"])

    def test_agent_worktrees_are_never_synced_even_when_git_ignores_them(self):
        self.start_repo()
        self.write(".gitignore", ".claude/\n.xv/\n")
        self.commit(".gitignore")
        self.write(".claude/worktrees/w1/file.txt", "x")
        self.write(".xv/worktrees/w2/file.txt", "x")
        self.write(".claude/settings.local.json", "ignored, not a worktree")
        self.write(".xv/notes.md", "ignored, not a worktree")
        self.expect(synced=[".claude/settings.local.json", ".xv/notes.md"],
                    not_synced=[".claude/worktrees/w1/file.txt",
                                ".xv/worktrees/w2/file.txt"])


# Watch on the first green run: each SyncedTrapTest names the files it expects
# in Syncthing's index; read those lists and ask whether a case nobody wrote
# down (a symlink, a unicode name) would differ.
