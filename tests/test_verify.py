"""Tests for `stignore-from-gitignore verify FOLDER_ID REPO`.

Each test drives the real launcher against a real throwaway Syncthing
(`syncthing serve --home TMP --no-browser`), not a fake API. The expected
numbers come from the scenario and from the files the test creates.
"""

import http.server
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir)
LAUNCHER = os.path.join(ROOT, "stignore-from-gitignore")
FOLDER = "verify-test"


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def git(repo, *args):
    subprocess.run(
        ["git", "-C", repo, "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
        check=True,
        capture_output=True,
    )


class VerifyBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.home = os.path.join(self.tmp, "home")
        self.repo = os.path.join(self.tmp, "repo")
        os.makedirs(self.repo)
        self.env = dict(os.environ, STHOMEDIR=self.home, STNODEFAULTFOLDER="1")
        subprocess.run(
            ["syncthing", "generate", "--home", self.home],
            check=True, capture_output=True, env=self.env,
        )
        self.port = free_port()
        self.addr = f"127.0.0.1:{self.port}"
        cfg = os.path.join(self.home, "config.xml")
        with open(cfg, encoding="utf-8") as f:
            xml = f.read()
        xml = re.sub(r"(<gui[^>]*>\s*<address>)[^<]*(</address>)", rf"\g<1>{self.addr}\g<2>", xml)
        with open(cfg, "w", encoding="utf-8") as f:
            f.write(xml)
        self.key = re.search(r"<apikey>([^<]+)</apikey>", xml).group(1)
        self.proc = subprocess.Popen(
            ["syncthing", "serve", "--home", self.home, "--no-browser"],
            env=self.env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        self.addCleanup(self._stop)
        self._wait_up()
        self.api("PATCH", "/rest/config/options", {
            "globalAnnounceEnabled": False, "localAnnounceEnabled": False,
            "relaysEnabled": False, "natEnabled": False, "urAccepted": -1,
            "listenAddresses": ["tcp://127.0.0.1:0"],
        })

    def _stop(self):
        self.proc.terminate()
        try:
            self.proc.wait(10)
        except subprocess.TimeoutExpired:
            self.proc.kill()

    def api(self, method, path, body=None):
        req = urllib.request.Request(
            f"http://{self.addr}{path}", method=method,
            data=None if body is None else json.dumps(body).encode(),
            headers={"X-API-Key": self.key},
        )
        with urllib.request.urlopen(req, timeout=10) as r:
            data = r.read()
            return json.loads(data) if data.strip() else None

    def _wait_up(self):
        for _ in range(60):
            try:
                self.api("GET", "/rest/system/ping")
                return
            except Exception:
                time.sleep(0.5)
        self.fail("throwaway syncthing did not start")

    def write(self, rel, text=""):
        p = os.path.join(self.repo, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)

    def make_repo(self):
        git(self.repo, "init")
        self.write(".gitignore", "*.log\ndraft.txt\n")
        self.write("tracked.txt", "t")
        git(self.repo, "add", ".gitignore", "tracked.txt")
        git(self.repo, "commit", "-m", "init")
        self.write("draft.txt", "ignored one")
        self.write("sub/run.log", "ignored two")
        self.write("untracked.txt", "u")

    def add_folder(self):
        os.makedirs(os.path.join(self.repo, ".stfolder"), exist_ok=True)
        self.api("POST", "/rest/config/folders", {
            "id": FOLDER, "path": self.repo, "type": "sendreceive",
            "fsWatcherEnabled": False, "rescanIntervalS": 3600,
        })

    def generated_stignore(self):
        subprocess.run([sys.executable, LAUNCHER, self.repo], check=True, capture_output=True)

    def verify(self):
        return subprocess.run(
            [sys.executable, LAUNCHER, "verify", FOLDER, self.repo],
            capture_output=True, text=True, env=self.env, timeout=180,
        )

    @staticmethod
    def count(out, label):
        m = re.search(rf"^{re.escape(label)}: (\d+)$", out, re.M | re.I)
        assert m, f"no line '{label}: N' in output:\n{out}"
        return int(m.group(1))


class VerifyTest(VerifyBase):
    def test_clean_folder_prints_three_zero_counts_and_exits_0(self):
        self.make_repo()
        self.generated_stignore()
        self.add_folder()
        r = self.verify()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.count(r.stdout, "TRACKED FILES SYNCED"), 0)
        self.assertEqual(self.count(r.stdout, "untracked (not ignored) synced"), 0)
        self.assertEqual(self.count(r.stdout, "ignored but NOT synced"), 0)
        self.assertNotIn("unknown to git", r.stdout)

    def test_tracked_and_untracked_files_indexed_fail_with_counts_and_names(self):
        self.make_repo()
        # No generated .stignore: Syncthing indexes everything.
        self.add_folder()
        r = self.verify()
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        # tracked.txt and .gitignore are tracked.
        self.assertEqual(self.count(r.stdout, "TRACKED FILES SYNCED"), 2)
        self.assertIn("tracked.txt", r.stdout)
        self.assertEqual(self.count(r.stdout, "untracked (not ignored) synced"), 1)
        self.assertIn("untracked.txt", r.stdout)

    def test_ignored_files_not_indexed_fail(self):
        self.make_repo()
        self.generated_stignore()
        # Hide one git-ignored file from Syncthing.
        with open(os.path.join(self.repo, ".stignore"), encoding="utf-8") as f:
            body = f.read()
        with open(os.path.join(self.repo, ".stignore"), "w", encoding="utf-8") as f:
            f.write("draft.txt\n" + body)
        self.add_folder()
        r = self.verify()
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.count(r.stdout, "ignored but NOT synced"), 1)
        self.assertIn("draft.txt", r.stdout)


    def test_git_ignored_file_under_node_modules_is_not_listed_and_exits_0(self):
        self.make_repo()
        # Ignore node_modules/ in git; the generator never syncs it.
        with open(os.path.join(self.repo, ".gitignore"), "a", encoding="utf-8") as f:
            f.write("node_modules/\n")
        git(self.repo, "add", ".gitignore")
        git(self.repo, "commit", "-m", "ignore node_modules")
        self.write("node_modules/pkg/index.js", "x")
        self.generated_stignore()
        self.add_folder()
        r = self.verify()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.count(r.stdout, "ignored but NOT synced"), 0)
        self.assertNotIn("node_modules", r.stdout)
    def test_git_ignored_office_lock_files_are_not_listed_and_exit_0(self):
        self.make_repo()
        with open(os.path.join(self.repo, ".gitignore"), "a", encoding="utf-8") as f:
            f.write("~$report.docx\n.~lock.notes.odt#\n")
        git(self.repo, "add", ".gitignore")
        git(self.repo, "commit", "-m", "ignore lock files")
        self.write("~$report.docx", "x")
        self.write(".~lock.notes.odt#", "x")
        self.generated_stignore()
        self.add_folder()
        r = self.verify()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.count(r.stdout, "ignored but NOT synced"), 0)
        self.assertNotIn("report.docx", r.stdout)
        self.assertNotIn("notes.odt", r.stdout)

    def test_verify_sees_files_added_after_the_last_scan(self):
        self.make_repo()
        self.add_folder()  # no generated .stignore: everything is indexed
        for _ in range(120):
            if self.api("GET", f"/rest/db/status?folder={FOLDER}")["state"] == "idle":
                break
            time.sleep(0.5)
        else:
            self.fail("initial scan did not finish")
        # Watcher is off, so only the rescan verify asks for can see this file.
        self.write("late.txt", "added after the scan")
        r = self.verify()
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.count(r.stdout, "untracked (not ignored) synced"), 2)
        self.assertIn("late.txt", r.stdout)


class VerifyTimeoutTest(unittest.TestCase):
    """A real Syncthing can not be held non-idle, so this one uses a fake
    that accepts the rescan and then always reports `scanning`."""

    def test_folder_never_idle_says_so_and_exits_nonzero(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        home = os.path.join(tmp, "home")
        repo = os.path.join(tmp, "repo")
        os.makedirs(repo)
        env = dict(os.environ, STHOMEDIR=home, STNODEFAULTFOLDER="1")
        subprocess.run(["syncthing", "generate", "--home", home],
                       check=True, capture_output=True, env=env)
        git(repo, "init")
        seen = []

        class Handler(http.server.BaseHTTPRequestHandler):
            def _send(self, body):
                data = json.dumps(body).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_POST(self):
                seen.append(("POST", self.path))
                self._send({})

            def do_GET(self):
                seen.append(("GET", self.path))
                self._send({"state": "scanning"})

            def log_message(self, *a):
                pass

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        cfg = os.path.join(home, "config.xml")
        with open(cfg, encoding="utf-8") as f:
            xml = f.read()
        xml = re.sub(r"(<gui[^>]*>\s*<address>)[^<]*(</address>)",
                     rf"\g<1>127.0.0.1:{server.server_address[1]}\g<2>", xml)
        with open(cfg, "w", encoding="utf-8") as f:
            f.write(xml)

        start = time.time()
        r = subprocess.run(
            [sys.executable, LAUNCHER, "verify", FOLDER, repo, "--timeout", "1"],
            capture_output=True, text=True, env=env, timeout=60,
        )
        elapsed = time.time() - start
        out = (r.stdout + r.stderr).lower()
        self.assertTrue(any(m == "POST" and "/rest/db/scan" in p for m, p in seen),
                        f"no rescan asked: {seen}")
        self.assertNotEqual(r.returncode, 0, out)
        self.assertRegex(out, r"timed out|timeout|did not become idle")
        self.assertNotIn("traceback", out)
        self.assertLess(elapsed, 30, "--timeout 1 was not honoured")


class VerifyUsageTest(unittest.TestCase):
    def test_missing_arguments_exit_nonzero_without_traceback(self):
        r = subprocess.run(
            [sys.executable, LAUNCHER, "verify"], capture_output=True, text=True,
        )
        self.assertNotEqual(r.returncode, 0)
        self.assertNotIn("Traceback", r.stderr)
        self.assertNotIn("skipped", r.stderr)


# Watch on the first green run: the clean test prints three lists with counts
# 0/0/0 and exits 0; the others each flip exactly one list and exit non-zero.
