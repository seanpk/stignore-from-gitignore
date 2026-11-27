---
action: sighting
shared_repo: seanpk/xv-agents
issue: 76
entry_file: learnings.md
entry: 2026-11-27: Init on a repo with no code or git
status: posted
drafted: 2026-11-27
approved_by: Sean
posted: 2026-11-27
ref: "seanpk/xv-agents#76"
url: "https://github.com/seanpk/xv-agents/issues/76#issuecomment-7229294037"
---

### Sighting: stignore-from-gitignore · 2026-11-27 · id 64cc3b5f
Lets one person share the files git ignores in a workspace across their own machines with Syncthing, while git keeps everything else.

- Rule here: xv-init finds no git repo or no test suite -> scaffold first: the seed code, one passing test, a first commit; then run xv init
- Kind: brief
- Applies to: any
- Example: The folder held only seed files and a handoff: no git, no code, no tests. The agent made a git repo, moved the seed script in, wrote 10 unit tests and committed, before xv init. The brief has no step for this; the person called it the build-to-find-out pattern. Init took about 3 h 17 min from xv init to the checked picture, including time away.
- Local entry: `.xv/learnings.md`: 2026-11-27: Init on a repo with no code or git

🤖 Claude on behalf of Sean
