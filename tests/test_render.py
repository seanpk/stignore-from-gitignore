"""Unit tests for the .stignore translation. No Syncthing needed."""

import importlib.machinery
import importlib.util
import os
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, os.pardir, "stignore-from-gitignore")

_loader = importlib.machinery.SourceFileLoader("sfg", SCRIPT)
_spec = importlib.util.spec_from_loader("sfg", _loader)
sfg = importlib.util.module_from_spec(_spec)
_loader.exec_module(sfg)


class TranslateTest(unittest.TestCase):
    def test_comment_and_blank_give_nothing(self):
        self.assertEqual(sfg.translate("# note", ""), [])
        self.assertEqual(sfg.translate("   ", ""), [])

    def test_unrooted_root_pattern_is_flipped_to_sync(self):
        self.assertEqual(sfg.translate("*.log", ""), ["!*.log", "!*.log/**"])

    def test_negation_becomes_exclude(self):
        self.assertEqual(sfg.translate("!keep.log", ""), ["keep.log"])

    def test_negated_directory_only_rule_is_dropped(self):
        self.assertEqual(sfg.translate("!dir/", ""), [])

    def test_rooted_pattern_in_subfolder(self):
        self.assertEqual(
            sfg.translate("/out", "sub"), ["!/sub/out", "!/sub/out/**"]
        )

    def test_unrooted_pattern_in_subfolder_matches_any_depth(self):
        # translate may repeat a line; render drops repeats.
        self.assertEqual(
            list(dict.fromkeys(sfg.translate("tmp", "sub"))),
            ["!/sub/tmp", "!/sub/tmp/**", "!/sub/**/tmp", "!/sub/**/tmp/**"],
        )

    def test_double_star_in_middle_also_matches_zero_dirs(self):
        self.assertEqual(sfg.expand_double_star("/a/**/b"), ["/a/b", "/a/**/b"])


class RenderTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = self.tmp.name
        env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull)
        self.git = lambda *a: subprocess.run(
            ["git", "-C", self.repo, *a], check=True, capture_output=True, env=env
        )
        self.git("init", "-q")

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, path, text):
        full = os.path.join(self.repo, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as f:
            f.write(text)

    def test_ends_with_star_and_starts_with_hard_excludes(self):
        self.write(".gitignore", "*.log\n")
        lines = sfg.render(self.repo).splitlines()
        self.assertEqual(lines[-1], "*")
        self.assertLess(lines.index(".git"), lines.index("!*.log"))

    def test_tracked_but_ignored_file_is_pinned_out(self):
        self.write(".gitignore", "*.log\n")
        self.write("kept.log", "x")
        self.git("add", "-f", "kept.log", ".gitignore")
        text = sfg.render(self.repo)
        self.assertIn("/kept.log", text.splitlines())

    def test_uncommitted_subfolder_gitignore_is_read(self):
        self.write("sub/.gitignore", "notes\n")
        self.assertIn("!/sub/notes", sfg.render(self.repo).splitlines())


if __name__ == "__main__":
    unittest.main()
