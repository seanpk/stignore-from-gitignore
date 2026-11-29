# stignore-from-gitignore

Git keeps a repo's tracked files in sync between machines. It does not carry the files a repo ignores: drafts, meeting transcripts, handoff notes, local credentials, the scratch work an agent leaves behind. In a repo that holds writing rather than code, those are often worth having on every machine you work from.

This tool writes a Syncthing ignore file from git's own ignore rules, so Syncthing carries exactly the files git ignores and leaves every tracked file to git. It is for one person's own machines, not for sharing a repo between people.

## How it works

The rules come from the same places git reads them:

- every `.gitignore` in the repo, committed or not yet, deepest first
- `.git/info/exclude`
- the global excludes file (`core.excludesFile`, or `~/.config/git/ignore`)

Git and Syncthing read their rules in opposite ways. In git, the last matching rule wins, and a match means "ignore". In Syncthing, the first matching rule wins, and a `!` means "sync". So the tool writes git's rules in reverse order with their meaning flipped, and ends with a single `*`, which leaves everything else to git.

A `.gitignore` holding

```
*.log
!keep.log
```

becomes, after the never-synced paths below:

```
keep.log
!*.log
!*.log/**

*
```

`keep.log` is checked first and excluded, because git tracks it. Every other `.log` file is synced, and so is anything inside a folder that ends in `.log`. Everything else falls through to `*` and stays with git.

A few paths are never synced, whatever git says: `.git`, `.claude/worktrees`, `.xv/worktrees`, `node_modules`, Python caches and `.venv`, `.DS_Store`, Office lock files, and Syncthing's own files. Those are rebuilt on each machine, or belong to one machine.

## Your own lines

The generated rules go in `.stignore-git`. Your `.stignore` keeps your own lines and includes the generated file at its end:

```
big-video.mp4
#include .stignore-git
```

Your lines come first, so they win. The first run sets this up: a `.stignore` this tool wrote before is replaced, and a hand-written one gets the `#include` line appended. The tool also adds `/.stignore-git` to `.git/info/exclude` when nothing else ignores it, so it does not show up in `git status`.

## Traps

**A `*` above the include syncs nothing.** Syncthing stops at the first match, so a line that matches every path, such as `*` or `(?d)*`, above `#include .stignore-git` hides every generated rule. A `!*` there is worse: it syncs everything, tracked files included. The tool warns about both.

**Tracked files that an ignore rule matches.** Git keeps tracking a file after a rule starts to match it. The tool lists each one as its own exclude, so Syncthing leaves it alone.

**A `.gitignore` that is not committed yet.** Git applies it, so the tool reads it too.

**Agent worktrees.** Coding agents make full checkouts under `.claude/worktrees` and `.xv/worktrees`. Each one holds its own `.git`. They are never synced.

**Keeping a repo in Nextcloud instead.** It syncs `.git` as plain files, which can corrupt the repo, and it strips the executable bit from scripts. That is the reason for splitting the work: git for tracked files, Syncthing for the rest.

## Install

You need Python 3 (standard library only), git, and Syncthing. Clone the repo and put the launcher on your `PATH`:

```
git clone https://github.com/seanpk/stignore-from-gitignore.git
ln -s "$PWD/stignore-from-gitignore/stignore-from-gitignore" ~/bin/
```

List your repos in `~/.config/stignore-from-gitignore/repos`, one per line, each with its Syncthing folder ID if you want to verify it:

```
~/Work/notes          notes-folder-id
"~/Work/with space"   another-folder-id
```

Then:

```
stignore-from-gitignore --all      # write the rules for every listed repo
stignore-from-gitignore install    # keep them current
```

On Linux, `install` writes and enables three systemd user units. A path unit reruns the tool when a repo's top-level `.gitignore`, its `.git/info/exclude`, the excludes file git uses for it (`core.excludesFile`) or the repo list changes. A timer reruns it hourly, which catches subfolder `.gitignore` files and newly tracked files. Run `install` again after you change the list, or a repo's `core.excludesFile`. Other platforms have no `install` yet: run `stignore-from-gitignore --all` from your own scheduler.

For one repo, without the list:

```
stignore-from-gitignore ~/Work/notes            # write the rules
stignore-from-gitignore --stdout ~/Work/notes   # print them instead
```

## Verify

```
stignore-from-gitignore verify notes-folder-id ~/Work/notes
stignore-from-gitignore verify --all
```

`verify` asks Syncthing to rescan the folder, waits for that scan to finish, and compares Syncthing's index with git:

```
TRACKED FILES SYNCED: 0
untracked (not ignored) synced: 0
ignored but NOT synced: 0
```

All three should be 0, and then it exits 0. It gets the API key and address from `syncthing cli`, so it needs a running Syncthing on the same machine with its GUI on plain HTTP. `--timeout SECONDS` (120 by default) bounds the wait.

## Known limits

- No test covers character classes (`[abc]`) or escapes in ignore patterns yet.
- A re-include git cannot apply (a file inside a folder that is already excluded) stays unsynced. That is the safe direction.
- A negated folder rule such as `!/out/keep/` keeps that folder with git. The tool pins each tracked file inside it, so a file committed there syncs until the next run. A new file there that git does not ignore is synced too. `verify` lists both.
- Changes to a `.gitignore` in a subfolder are picked up by the hourly timer, not at once.
- `install` supports Linux with systemd only.

## Prior art

Every tool I found goes the other way: it makes Syncthing skip what git ignores, so code syncs and build output does not. This one makes Syncthing carry only what git ignores.

- [axos88/synchub](https://github.com/axos88/synchub) translates `.gitignore` into Syncthing patterns carefully, in the opposite direction, as part of a hub for a whole Syncthing cluster.
- [117503445/syncthing-code](https://github.com/117503445/syncthing-code) also goes the opposite way, and runs as a Docker or root service.
- [ethancharles02/syncthing_gitignore](https://github.com/ethancharles02/syncthing_gitignore) is a fork of Syncthing that reads `.gitignore` itself.
- [jupblb's write-up](https://jupblb.prose.sh/stignore) is a script for the opposite direction.
- The Syncthing forum thread [".gitignore -> .stignore"](https://forum.syncthing.net/t/gitignore-stignore/5746) lists the differences between the two formats that this tool works around.

## Tests

```
python3 -m unittest discover -s tests
```

Most tests start a real throwaway Syncthing, so `syncthing` must be on your `PATH`. A few use a fake one, only for what a real Syncthing cannot be made to show, such as a scan that never ends.
