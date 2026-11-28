---
status: written
---

# The pitch

stignore-from-gitignore lets one person share the files git ignores in a workspace across their own machines with Syncthing, while git keeps everything else.

The people's statement of what the system is for. An agent may tidy it; it may not write it. It changes when a second person agrees, and the change is written down in `.xv/decisions/`.

## The page

### Why it exists

When git is used as a sync mechanism for a non-code workspace, it makes sense that some kinds of input and output files are .gitignored.
At the same time, those files are worth sharing across a single person's machines.

### Who uses it

Anyone with a git repo that ignores files that give useful context for work in the repo, when that work continues on different computers.

### Who it is not for, and what it will never do

- It is not for sharing between different people, such as a team.
  It is for one person's own machines.
- It never syncs tracked files.
  Git owns them.
- It never syncs `.git`, worktrees, or machine-specific files, such as `node_modules`, Python caches, `.venv`, `.DS_Store`, and Office lock files.
- It is not a hub for a whole Syncthing cluster.
