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
import urllib.parse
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


def state(i, to):
    return {"id": i, "type": "StateChanged",
            "data": {"folder": FOLDER, "from": "idle", "to": to}}


def now_iso():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


class FakeBase(unittest.TestCase):
    """A fake Syncthing, only for what a real one can not be made to show.

    It serves what `syncthing cli config gui ... get` needs (the config over
    REST), so verify gets its API key and address from `syncthing cli` and
    never has to read config.xml. config.xml in the home only points the
    cli at the fake.
    """

    cli_ok = True
    post_delay = 0  # seconds the fake holds the rescan request open

    def start_fake(self, events_fn, status_fn=lambda posted: {"state": "idle"}):
        """events_fn(posted) -> every StateChanged event so far, oldest first;
        posted is True once the rescan has been asked for."""
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        home = os.path.join(tmp, "home")
        self.repo = os.path.join(tmp, "repo")
        os.makedirs(self.repo)
        self.env = dict(os.environ, STHOMEDIR=home, STNODEFAULTFOLDER="1")
        subprocess.run(["syncthing", "generate", "--home", home],
                       check=True, capture_output=True, env=self.env)
        git(self.repo, "init")
        self.seen = []
        seen, cli_ok = self.seen, self.cli_ok
        posted = {}
        post_delay = self.post_delay
        cfg = os.path.join(home, "config.xml")
        with open(cfg, encoding="utf-8") as f:
            xml = f.read()
        key = re.search(r"<apikey>([^<]+)</apikey>", xml).group(1)
        server_box = []

        class Handler(http.server.BaseHTTPRequestHandler):
            def _send(self, body, code=200):
                data = json.dumps(body).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_POST(self):
                seen.append(("POST", self.path))
                if self.path.startswith("/rest/db/scan"):
                    time.sleep(post_delay)
                    posted["at"] = time.time()
                self._send({})

            def do_GET(self):
                seen.append(("GET", self.path))
                path = self.path.split("?")[0]
                if path.startswith(("/rest/config", "/rest/system/config")):
                    if not cli_ok:
                        self._send({"error": "no config"}, 500)
                        return
                    addr = "127.0.0.1:%d" % server_box[0].server_address[1]
                    gui = {"enabled": True, "address": addr, "apikey": key,
                           "useTLS": False}
                    self._send({"version": 37, "gui": gui, "folders": [],
                                "devices": [], "options": {}})
                elif path == "/rest/events":
                    q = urllib.parse.parse_qs(self.path.partition("?")[2])
                    evs = events_fn("at" in posted)
                    if "since" in q:
                        evs = [e for e in evs if e["id"] > int(q["since"][0])]
                    if "limit" in q:
                        evs = evs[-int(q["limit"][0]):]
                    if not evs:
                        time.sleep(0.2)  # a long poll that ends empty
                    self._send(evs)
                elif path == "/rest/db/status":
                    self._send(status_fn(posted.get("at")))
                else:
                    self._send({})

            def log_message(self, *a):
                pass

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        server_box.append(server)
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        xml = re.sub(r"(<gui[^>]*>\s*<address>)[^<]*(</address>)",
                     rf"\g<1>127.0.0.1:{server.server_address[1]}\g<2>", xml)
        with open(cfg, "w", encoding="utf-8") as f:
            f.write(xml)

    def run_verify(self, *extra, timeout=60):
        start = time.time()
        r = subprocess.run(
            [sys.executable, LAUNCHER, "verify", FOLDER, self.repo, *extra],
            capture_output=True, text=True, env=self.env, timeout=timeout,
        )
        self.elapsed = time.time() - start
        return r, (r.stdout + r.stderr).lower()

    def scans_asked(self):
        return [p for m, p in self.seen if m == "POST" and "/rest/db/scan" in p]


class VerifyTimeoutTest(FakeBase):
    """A real Syncthing can not be held non-idle, so this one uses a fake
    that accepts the rescan and then always reports `scanning`."""

    def test_folder_never_idle_says_so_and_exits_nonzero(self):
        self.start_fake(lambda posted: [state(1, "idle")] + (
            [state(2, "scanning")] if posted else []))
        r, out = self.run_verify("--timeout", "1")
        self.assertTrue(self.scans_asked(), f"no rescan asked: {self.seen}")
        self.assertNotEqual(r.returncode, 0, out)
        self.assertRegex(out, r"timed out|timeout|did not become idle")
        self.assertNotIn("traceback", out)
        self.assertLess(self.elapsed, 30, "--timeout 1 was not honoured")


class VerifyStaleIdleTest(FakeBase):
    """The fake takes the rescan request and never runs it: it keeps showing
    the idle state it had long before the request."""

    def test_idle_from_before_the_rescan_is_not_accepted(self):
        # A whole scan, scanning then idle, from before the request.
        self.start_fake(lambda posted: [state(1, "scanning"), state(2, "idle")])
        r, out = self.run_verify("--timeout", "2")
        self.assertTrue(self.scans_asked(), f"no rescan asked: {self.seen}")
        self.assertNotEqual(r.returncode, 0, out)
        self.assertRegex(out, r"timed out|timeout|did not become idle")
        self.assertNotIn("traceback", out)
        self.assertLess(self.elapsed, 30)


class VerifyHeldRescanTest(FakeBase):
    """The fake holds the rescan request open, as Syncthing may while it
    scans. --timeout bounds that wait too."""

    post_delay = 15

    def test_rescan_request_held_open_times_out(self):
        self.start_fake(lambda posted: [])
        r, out = self.run_verify("--timeout", "1")
        self.assertNotEqual(r.returncode, 0, out)
        self.assertRegex(out, r"timed out")
        self.assertNotIn("traceback", out)
        self.assertLess(self.elapsed, 8, "--timeout did not bound the rescan request")


class VerifyEventsTest(FakeBase):
    """The scan the request started ends in idle: verify accepts it."""

    def test_scan_after_the_request_is_accepted(self):
        self.start_fake(lambda posted: [state(1, "idle")] + (
            [state(2, "scanning"), state(3, "idle")] if posted else []))
        r, out = self.run_verify("--timeout", "5")
        self.assertNotIn("timed out", out)
        self.assertNotIn("traceback", out)
        self.assertRegex(out, r"tracked files synced: 0")


class VerifyNoConfigFallbackTest(FakeBase):
    """When `syncthing cli` can not answer, verify stops. config.xml in the
    home holds a good key and the fake's address, and must not be used."""

    cli_ok = False

    def test_cli_failure_stops_verify_without_reading_config_xml(self):
        self.start_fake(lambda posted: [])
        r, out = self.run_verify()
        self.assertNotEqual(r.returncode, 0, out)
        self.assertIn("syncthing cli", out)
        self.assertNotIn("traceback", out)
        self.assertEqual(self.scans_asked(), [],
                         "verify talked to the address it found in config.xml")


class VerifyTimeoutValueTest(unittest.TestCase):
    def run_with(self, value):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        repo = os.path.join(tmp, "repo")
        os.makedirs(repo)
        git(repo, "init")
        # An empty home: `syncthing cli` finds nothing to talk to, so a value
        # that is accepted ends in some other error, never in a clean refusal.
        env = dict(os.environ, STHOMEDIR=os.path.join(tmp, "home"),
                   STNODEFAULTFOLDER="1")
        try:
            r = subprocess.run(
                [sys.executable, LAUNCHER, "verify", FOLDER, repo, "--timeout", value],
                capture_output=True, text=True, env=env, timeout=30,
            )
        except subprocess.TimeoutExpired:
            self.fail(f"--timeout {value} made verify hang")
        return r, (r.stdout + r.stderr)

    def test_timeout_refuses_nan_inf_zero_and_negative(self):
        for value in ("nan", "inf", "-inf", "0", "-1", "-5.5"):
            with self.subTest(value=value):
                r, out = self.run_with(value)
                self.assertNotEqual(r.returncode, 0, out)
                self.assertIn("--timeout", out)
                self.assertRegex(out.lower(), r"positive")
                self.assertNotIn("Traceback", out)


class VerifyUsageTest(unittest.TestCase):
    def test_missing_arguments_exit_nonzero_without_traceback(self):
        r = subprocess.run(
            [sys.executable, LAUNCHER, "verify"], capture_output=True, text=True,
        )
        self.assertNotEqual(r.returncode, 0)
        self.assertNotIn("Traceback", r.stderr)
        self.assertNotIn("skipped", r.stderr)

    def test_usage_text_lists_verify(self):
        r = subprocess.run([sys.executable, LAUNCHER], capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("verify FOLDER_ID REPO [--timeout SECONDS]", r.stderr)


# Watch on the first green run: the clean test prints three lists with counts
# 0/0/0 and exits 0; the others each flip exactly one list and exit non-zero.
