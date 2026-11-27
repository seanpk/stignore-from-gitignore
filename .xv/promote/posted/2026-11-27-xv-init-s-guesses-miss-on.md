---
action: new
shared_repo: seanpk/xv-agents
title: "Learning: xv init's guesses on a small Python repo: the unittest command and 0 modules"
entry_file: learnings.md
entry: "2026-11-27: xv init's guesses miss on a small Python repo"
status: posted
drafted: 2026-11-27
approved_by: Sean
posted: 2026-11-27
ref: "seanpk/xv-agents#219"
url: https://github.com/seanpk/xv-agents/issues/219
---

## The rule

xv init guesses on a Python repo -> add '-t .' to a unittest command only when the tests folder is a package; count an executable script with a Python shebang as a module, or say why modules is 0

## Kind

check

## Applies to

python

## Sightings

### Sighting: stignore-from-gitignore · 2026-11-27 · id 64cc3b5f
Lets one person share the files git ignores in a workspace across their own machines with Syncthing, while git keeps everything else.

- Rule here: xv init guesses on a Python repo -> add '-t .' to a unittest command only when the tests folder is a package; count an executable script with a Python shebang as a module, or say why modules is 0
- Kind: check
- Applies to: python
- Example: On a repo with one executable script (no .py ending) and a tests/ folder without __init__.py: the guessed 'python3 -m unittest discover -s tests -t .' failed its own trial run with 'Start directory is not importable', and modules came back 0 with no reason. Dropping '-t .' made the suite pass; moving the code into a .py module behind a launcher gave 1 module. Init took about 3 h 17 min from xv init to the checked picture, including time away.
- Local entry: `.xv/learnings.md`: 2026-11-27: xv init's guesses miss on a small Python repo

🤖 Claude on behalf of Sean
