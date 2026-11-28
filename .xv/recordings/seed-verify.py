#!/usr/bin/env python3
"""Compare a Syncthing folder's local index with git's ignored/tracked sets.

usage: verify.py FOLDER_ID REPO
"""
import json, subprocess, sys, time, urllib.request, urllib.parse

folder, repo = sys.argv[1], sys.argv[2]
key = subprocess.check_output(["syncthing", "cli", "config", "gui", "apikey", "get"], text=True).strip()
addr = subprocess.check_output(["syncthing", "cli", "config", "gui", "raw-address", "get"], text=True).strip()

def api(path, method="GET"):
    req = urllib.request.Request(f"http://{addr}{path}", method=method, headers={"X-API-Key": key})
    with urllib.request.urlopen(req) as r:
        body = r.read()
        return json.loads(body) if body.strip() else None

q = urllib.parse.quote(folder)
api(f"/rest/db/scan?folder={q}", "POST")
for _ in range(120):
    if api(f"/rest/db/status?folder={q}")["state"] == "idle":
        break
    time.sleep(1)

def indexed(p):
    try:
        d = api(f"/rest/db/file?folder={q}&file={urllib.parse.quote(p)}")
    except urllib.error.HTTPError:
        return False
    loc = d.get("local") or {}
    return bool(loc) and bool(loc.get("modifiedBy")) and not loc.get("deleted") and not loc.get("ignored") and not loc.get("invalid")

def git(*a):
    return {p for p in subprocess.check_output(["git", "-C", repo, *a], text=True).split("\0") if p}

ignored = git("ls-files", "-z", "--others", "--ignored", "--exclude-standard")
tracked = git("ls-files", "-z")
untracked = git("ls-files", "-z", "--others", "--exclude-standard")

hard = lambda p: any(s in ("/" + p + "/") for s in ("/.git/", "/node_modules/", "/__pycache__/", "/.venv/", "/.stfolder/")) \
    or p.startswith(".claude/worktrees/") or p.endswith(".pyc") or p.endswith("/.stignore") or p == ".stignore"

import urllib.error
expected = {p for p in ignored if not hard(p)}
files = {p for p in ignored | tracked | untracked if indexed(p)}
status = api(f"/rest/db/status?folder={q}")
print(f"syncthing localFiles: {status['localFiles']}  matched paths: {len(files)}  git-ignored (minus hard excludes): {len(expected)}")
bad_tracked = sorted(files & tracked)
bad_untracked = sorted(files & untracked)
missing = sorted(expected - files)
extra = sorted(files - expected - tracked - untracked)
for name, lst in [("TRACKED FILES SYNCED", bad_tracked), ("untracked (not ignored) synced", bad_untracked),
                  ("ignored but NOT synced", missing), ("synced, unknown to git", extra)]:
    print(f"{name}: {len(lst)}")
    for p in lst[:15]:
        print("   ", p)
