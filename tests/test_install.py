"""Tests for the repo list, --all, verify --all and install.

Each test points XDG_CONFIG_HOME at a temporary folder and installs with
--unit-dir and --no-enable, so nothing touches the real systemd.
"""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir)
LAUNCHER = os.path.join(ROOT, "stignore-from-gitignore")
sys.path.insert(0, ROOT)
import stignore_from_gitignore as sfg  # noqa: E402


def git(repo, *args):
    subprocess.run(["git", "-C", repo, *args], check=True, capture_output=True,
                   env=dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull))


class ListBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.config = os.path.join(self.tmp, "config")
        self.env = dict(os.environ, XDG_CONFIG_HOME=self.config,
                        GIT_CONFIG_GLOBAL=os.devnull)

    def repo(self, name, gitignore="*.log\n"):
        path = os.path.join(self.tmp, name)
        os.makedirs(path)
        git(path, "init", "-q")
        with open(os.path.join(path, ".gitignore"), "w") as f:
            f.write(gitignore)
        return path

    def write_list(self, text):
        d = os.path.join(self.config, "stignore-from-gitignore")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "repos"), "w") as f:
            f.write(text)

    def run_tool(self, *args):
        r = subprocess.run([sys.executable, LAUNCHER, *args], capture_output=True,
                           text=True, env=self.env, timeout=60)
        return r, r.stdout + r.stderr


class RepoListTest(ListBase):
    def test_parses_comments_quotes_and_folder_ids(self):
        self.write_list('# mine\n\n~/notes  notes-id\n"/tmp/with space"\n')
        with mock.patch.dict(os.environ, XDG_CONFIG_HOME=self.config):
            got = sfg.read_repo_list()
        self.assertEqual(got, [(os.path.expanduser("~/notes"), "notes-id"),
                               ("/tmp/with space", None)])

    def test_a_line_with_three_words_is_refused(self):
        self.write_list("/a b c\n")
        r, out = self.run_tool("--all")
        self.assertEqual(r.returncode, 2, out)
        self.assertIn("expected REPO [FOLDER_ID]", out)
        self.assertNotIn("Traceback", out)

    def test_all_with_no_list_says_where_the_list_goes(self):
        r, out = self.run_tool("--all")
        self.assertEqual(r.returncode, 2, out)
        self.assertIn(os.path.join(self.config, "stignore-from-gitignore", "repos"), out)

    def test_all_writes_every_listed_repo(self):
        a, b = self.repo("a"), self.repo("b", "drafts/\n")
        self.write_list(f"{a} a-id\n{b}\n")
        r, out = self.run_tool("--all")
        self.assertEqual(r.returncode, 0, out)
        for repo, rule in ((a, "!*.log"), (b, "!drafts")):
            with open(os.path.join(repo, ".stignore-git")) as f:
                self.assertIn(rule, f.read().splitlines())

    def test_verify_all_skips_a_repo_with_no_folder_id(self):
        a = self.repo("a")
        self.write_list(f"{a}\n")
        r, out = self.run_tool("verify", "--all")
        self.assertEqual(r.returncode, 0, out)
        self.assertIn("no folder ID", out)


class InstallTest(ListBase):
    def install(self):
        units = os.path.join(self.tmp, "units")
        r, out = self.run_tool("install", "--unit-dir", units, "--no-enable")
        return r, out, units

    def read(self, units, name):
        with open(os.path.join(units, name)) as f:
            return f.read()

    def test_writes_service_path_and_timer_for_the_listed_repos(self):
        a, b = self.repo("a"), self.repo("b")
        self.write_list(f"{a} a-id\n{b} b-id\n")
        r, out, units = self.install()
        self.assertEqual(r.returncode, 0, out)
        service = self.read(units, "stignore-from-gitignore.service")
        self.assertRegex(service, r"ExecStart=\S*stignore-from-gitignore --all\n")
        path = self.read(units, "stignore-from-gitignore.path")
        for repo in (a, b):
            self.assertIn(f"PathChanged={repo}/.gitignore\n", path)
            self.assertIn(f"PathChanged={repo}/.git/info/exclude\n", path)
        self.assertIn(f"PathChanged={self.config}/stignore-from-gitignore/repos\n", path)
        timer = self.read(units, "stignore-from-gitignore.timer")
        self.assertIn("OnCalendar=hourly", timer)

    def test_the_service_runs_the_repo_copy_of_the_launcher(self):
        self.write_list(f"{self.repo('a')}\n")
        r, out, units = self.install()
        service = self.read(units, "stignore-from-gitignore.service")
        self.assertIn(os.path.realpath(LAUNCHER), service)

    def test_install_with_no_list_writes_nothing(self):
        r, out, units = self.install()
        self.assertEqual(r.returncode, 2, out)
        self.assertFalse(os.path.exists(units))

    def test_install_again_rewrites_the_path_unit_for_a_new_repo(self):
        a = self.repo("a")
        self.write_list(f"{a}\n")
        self.install()
        b = self.repo("b")
        self.write_list(f"{a}\n{b}\n")
        r, out, units = self.install()
        self.assertIn("stignore-from-gitignore.path", out)
        self.assertIn(f"PathChanged={b}/.gitignore\n",
                      self.read(units, "stignore-from-gitignore.path"))


if __name__ == "__main__":
    unittest.main()
