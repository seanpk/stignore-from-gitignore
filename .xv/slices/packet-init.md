# Packet: init

Places where the outsider read of the code and the pitch disagree, for a person to decide.
Not resolved here.

## Raised

1. The code withholds more git-ignored files than the pitch's "never" list names.
   The pitch says the tool shares the files git ignores, and never syncs `.git`, agent worktrees, or `node_modules`.
   The code's `HARD_EXCLUDES` also never syncs `__pycache__`, `*.pyc`, `.venv`, `.DS_Store`, Office lock files (`.~lock.*#`, `~$*`), and Syncthing's own files.
   Settled 2026-11-27 by Sean: the pitch now says machine-specific files, with these as examples. See `.xv/decisions/2026-11-27-pitch-never-synced.md`.
   It was: settle it either way: widen the pitch's list to "rebuildable caches and machine-bound files", or let a slice narrow `HARD_EXCLUDES`.

## Noted, not raised

None.
