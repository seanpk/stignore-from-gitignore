---
status: checked
checked_by: Sean
generated_by: outsider read
date: 2026-11-27
---

# The shared operating picture

## What an outsider sees
A small Python command-line tool that writes a Syncthing `.stignore` for a git repo so that Syncthing syncs exactly what git ignores (drafts, caches, credentials, agent transcripts) and leaves tracked files to git. It reads git's own ignore sources and inverts them: git is last-match-wins and "ignored" means skip; Syncthing is first-match-wins and `!` means sync. It is meant to be rerun by whatever `install` sets up on the platform; on Linux, systemd units.

## Users
Sean, on two of his own machines, for two of his repos.
After the repo is public: other people who match the pitch.

From the outsider read:
- A developer running it by hand or from automation, on one or more repos (seen in the code: `REPO...` arguments, `--stdout`).
- A Syncthing daemon, which consumes the output (seen in the code).
- Agent tooling that creates worktrees under `.claude/worktrees` and `.xv/worktrees` (seen in the code: these are hard-excluded).
- No roles or accounts.
- `verify` is a client of the local Syncthing REST API; the tool serves no network surface.

## The shape
One module, `stignore_from_gitignore.py`, with no edges to other modules and no tables. `stignore-from-gitignore` is a launcher meant to be symlinked into `~/bin`. The boundary output lists "surface paths" such as `/.claude/worktrees`, but these are ignore patterns, not routes.

Flow: `main` → `render` → `sources` (tracked and untracked-but-not-ignored `.gitignore` files, deepest first; `.git/info/exclude`; the excludes file git uses for the repo, from `core.excludesFile` at any config level or git's default) → `translate` per line → `.stignore-git`, which the repo's `.stignore` includes.
The output has a fixed header, then `HARD_EXCLUDES`, then tracked files that match an ignore rule ("pinned"), then the translated rules, then a final `*`.
A negated folder rule with no wildcard (`!docs/`) gives no rule of its own; the tracked files inside the folder are pinned instead.
It shells out to `git`.
It reads a repo list at `$XDG_CONFIG_HOME/stignore-from-gitignore/repos`: one repo per line, with an optional Syncthing folder ID.
On Linux, `install` writes a service, a path unit and an hourly timer to `$XDG_CONFIG_HOME/systemd/user` and turns them on with `systemctl --user`.
The path unit watches each repo's top-level `.gitignore`, its `.git/info/exclude` and the excludes file git uses for it, and the repo list.
It holds the paths as they were at install, so a change to a repo's `core.excludesFile` needs `install` again.
The first write adds `/.stignore-git` to `.git/info/exclude` unless git already ignores it.
When a `.stignore` line above the include matches every path, with any `!`, `(?d)` or `(?i)` prefix, the tool warns, and for a `!` line it says tracked files are synced too.
The file is written atomically (`.tmp` then replace) and only when its content changed.
`verify FOLDER_ID REPO [--timeout SECONDS]` and `verify --all` also run `syncthing cli` for the GUI API key and address.
It never reads Syncthing's `config.xml`.
It calls Syncthing's REST API over HTTP (`/rest/db/scan`, `/rest/events`, `/rest/db/file`).
It reads the index only after a `StateChanged` event shows the folder go from scanning to idle after its rescan request.

## Names
- "git ignores" = "Syncthing syncs": the tool flips the meaning of each rule.
- "pinned" (variable `pinned`) = "tracked but ignored", described in the output as "Tracked although an ignore rule matches them".
- `HARD_EXCLUDES` = "Never synced".
  `(?d)` marks entries Syncthing may delete along with a directory.
  `verify` uses the same list, globs included, for the paths it does not expect Syncthing to hold.
- "base" = the directory that holds an ignore file, relative to the repo root.

## Where the code and the docs disagree
Settled with Sean at init:
- A git worktree, where `.git` is a file, is skipped as "not a git repo here".
  Open: decide when someone hits it.
  Agent worktrees live inside the repo and are never synced, so no one hits it today.

## Questions still open
- Should worktrees or submodules, where `.git` is a file, be supported? (See above.)
- Not covered by tests yet: the global excludes file and `.git/info/exclude` as rule sources, and escaping.

## Vision
A small public tool.
You list your repos in one config file.
`install` sets up whatever keeps each `.stignore` current on your platform.
On Linux that is systemd units.
macOS and Windows get their own mechanism, built by whoever first adopts it there.
`verify` checks a repo against Syncthing's index.
Your own `.stignore` lines survive, because the generated rules go in `.stignore-git`.
Later, maybe: watch Syncthing's event stream instead of checking hourly.

## Decisions that bind
1. Python 3, standard library only.
   Source: HANDOFF plan, step 2.
1. Build our own tool; do not fork or extend synchub.
   Source: HANDOFF, prior art.
1. Translate git's ignore rules into Syncthing rules; do not list each ignored file.
   A file list goes stale each time a new file appears.
   Source: Sean, at init.
1. Tracked files that an ignore rule matches, and tracked files inside a folder that a named negated folder rule keeps, get explicit exclude lines.
   Source: HANDOFF.
1. Re-includes that git can not apply stay unsynced.
   That is the safe direction.
   Source: HANDOFF, known limits.
1. The user's own `.stignore` lines come first and win.
   Generated rules go in `.stignore-git`, pulled in by `#include`.
   Source: HANDOFF, borrowed item 1.
1. Tests run a real throwaway Syncthing and compare its index with `git ls-files`.
   A test may use a fake Syncthing only for a behavior a real one can not be made to show, such as a rescan that never ends.
   Source: HANDOFF plan, step 4.
1. Nothing goes out under Sean's name without asking him first.
   Source: HANDOFF.

## In motion
- Nothing.

## Runtime budgets
- A run over one repo finishes in a few seconds, so an hourly timer or a path trigger costs nothing you notice.
- The test suite, with a throwaway Syncthing, runs in under a minute.
