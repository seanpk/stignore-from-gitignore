"""Every call `verify` makes to Syncthing counts against --timeout.

A real Syncthing can not be made to sit on one request, so this file has its
own small fake. It serves only what `syncthing cli` needs to hand verify the
API key and address, and sits on the one call a test names. Every setting the
result depends on is set here: the hang predicate, the --timeout value, the
fake's home. It does not touch FakeBase in test_verify.py.
"""

import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.parse

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir)
LAUNCHER = os.path.join(ROOT, "stignore-from-gitignore")
FOLDER = "verify-test"
HANG_SECONDS = 40
TIMEOUT_ARG = "2"


class HangingSyncthing(unittest.TestCase):
    def start_fake(self, hang):
        """hang(method, path) -> True makes the fake sit on that call."""
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        home = os.path.join(tmp, "home")
        self.repo = os.path.join(tmp, "repo")
        os.makedirs(self.repo)
        self.env = dict(os.environ, STHOMEDIR=home, STNODEFAULTFOLDER="1")
        subprocess.run(["syncthing", "generate", "--home", home],
                       check=True, capture_output=True, env=self.env)
        subprocess.run(["git", "-C", self.repo, "init"],
                       check=True, capture_output=True)
        # One tracked file, so verify has a path to ask /rest/db/file about.
        with open(os.path.join(self.repo, "tracked.txt"), "w") as f:
            f.write("t")
        subprocess.run(["git", "-C", self.repo, "add", "tracked.txt"],
                       check=True, capture_output=True)
        scanned = []
        events = [
            {"id": 1, "data": {"folder": FOLDER, "to": "scanning"}},
            {"id": 2, "data": {"folder": FOLDER, "to": "idle"}},
        ]
        self.seen = []
        seen = self.seen
        cfg = os.path.join(home, "config.xml")
        with open(cfg, encoding="utf-8") as f:
            xml = f.read()
        key = re.search(r"<apikey>([^<]+)</apikey>", xml).group(1)
        box = []
        stop = threading.Event()
        self.addCleanup(stop.set)

        class Handler(http.server.BaseHTTPRequestHandler):
            def _send(self, body):
                data = json.dumps(body).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def _maybe_hang(self, method):
                seen.append((method, self.path))
                if hang(method, self.path):
                    stop.wait(HANG_SECONDS)

            def do_POST(self):
                self._maybe_hang("POST")
                if "/rest/db/scan" in self.path:
                    scanned.append(1)
                self._send({})

            def do_GET(self):
                self._maybe_hang("GET")
                path = self.path.split("?")[0]
                if path.startswith(("/rest/config", "/rest/system/config")):
                    addr = "127.0.0.1:%d" % box[0].server_address[1]
                    gui = {"enabled": True, "address": addr, "apikey": key,
                           "useTLS": False}
                    self._send({"version": 37, "gui": gui, "folders": [],
                                "devices": [], "options": {}})
                elif path == "/rest/events":
                    q = urllib.parse.parse_qs(self.path.partition("?")[2])
                    since = int(q.get("since", ["0"])[0])
                    self._send([e for e in events
                                if scanned and e["id"] > since])
                elif path == "/rest/db/file":
                    self._send({"local": {"modifiedBy": "ABC"}})
                elif path == "/rest/db/status":
                    self._send({"state": "idle",
                                "stateChanged": time.strftime(
                                    "%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
                else:
                    self._send({})

            def log_message(self, *a):
                pass

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        server.daemon_threads = True
        box.append(server)
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        xml = re.sub(r"(<gui[^>]*>\s*<address>)[^<]*(</address>)",
                     rf"\g<1>127.0.0.1:{server.server_address[1]}\g<2>", xml)
        with open(cfg, "w", encoding="utf-8") as f:
            f.write(xml)

    def run_bounded(self):
        start = time.time()
        try:
            r = subprocess.run(
                [sys.executable, LAUNCHER, "verify", FOLDER, self.repo,
                 "--timeout", TIMEOUT_ARG],
                capture_output=True, text=True, env=self.env, timeout=20,
            )
        except subprocess.TimeoutExpired:
            self.fail("verify --timeout 2 was still waiting after 20 seconds")
        elapsed = time.time() - start
        out = (r.stdout + r.stderr).lower()
        self.assertNotEqual(r.returncode, 0, out)
        self.assertRegex(out, r"timed out|timeout|did not become idle")
        self.assertNotIn("traceback", out)
        self.assertLess(elapsed, 15)


class VerifyEveryCallTimeoutTest(HangingSyncthing):
    def test_a_rescan_request_that_never_answers_times_out(self):
        self.start_fake(lambda m, p: m == "POST" and "/rest/db/scan" in p)
        self.run_bounded()

    def test_an_events_call_that_never_answers_times_out(self):
        self.start_fake(lambda m, p: m == "GET" and p.startswith("/rest/events"))
        self.run_bounded()

    def test_a_db_file_call_that_never_answers_times_out(self):
        # The rescan wait finishes at once; the index read then sits.
        self.start_fake(lambda m, p: m == "GET" and p.startswith("/rest/db/file"))
        self.run_bounded()

    def test_a_syncthing_cli_call_that_never_answers_times_out(self):
        # The credentials come from `syncthing cli`, which asks the config.
        self.start_fake(lambda m, p: m == "GET" and p.startswith(
            ("/rest/config", "/rest/system/config")))
        self.run_bounded()


# Watch on the first green run: each test ends in about two seconds with a
# timeout message and a non-zero exit, never the 20-second guard.
