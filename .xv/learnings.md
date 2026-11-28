# Learnings

Judgement rules no check can hold, waiting for a second sighting. Agents do not read Open while working; it is evidence, not rules. When an entry has been seen twice, the watch puts its promotion in front of the person who set the work going: into `standards.md` or `rules.md`, with a line in Promoted. Do not promote from one sighting. An entry seen in two repos is a candidate for the shared skills (`xv promote`).

Open entries, newest first:

```
### <date>: <the pattern, named>
- added: <date> by <name>
- from: <slice id>, <the moment in the record>
- miss: <what went wrong>
- said: "<the words, verbatim>"
- rule: <condition> -> <behaviour>, with no project facts in it
- seen: [<repo>@<date>]
```

An entry with three or more sightings that still splits people is marked `(watch)` and waits for a third that settles it.

## Open

### 2026-11-27: The watch refused to run a merge the person had decided
- added: 2026-11-27 by Sean
- from: 2026-11-27-verify, after close
- miss: Sean said "merge". The watch refused, citing its may-not line "Merge, approve, or push to the main line", and handed him the command to run himself.
- said: "no. you can merge when I say so. the rule is that a person decides. it doesn't say how that decision is caried out. so merge."
- rule: a person decides to merge or push -> the watch runs the command on their word; it never merges on its own judgment
- seen: [stignore-from-gitignore@2026-11-27]
- shared: seanpk/xv-agents#227

### 2026-11-27: Init's picture draft holds forced facts and details that go stale
- added: 2026-11-27 by Sean
- from: init, picture walkthrough and question 5 (decisions that bind)
- miss: The outsider read called the tool "single-file", which goes stale at the first refactor. The drafted decisions listed "reverse git's rules and flip their meaning", a fact the tools force, and missed the real choice next to it.
- said: "I don't think it is helpful to say that it is a single-file python tool - that will break as soon as there's a refactor." / "3 seems more like something learned than a decision - it is a fact not a decision. is that right?"
- rule: drafting the picture -> keep layout details to the generated shape, and list as decisions only choices that had a real alternative; a fact the tools force goes in the shape
- seen: [stignore-from-gitignore@2026-11-27]
- shared: seanpk/xv-agents#218

### 2026-11-27: Init's promote settings: where they go, and who drafted
- added: 2026-11-27 by Sean
- from: init, step 5 (sharing)
- miss: The person could not tell if promote.attribution went into the repo or into commit messages. It was set to a line naming one assistant, but another assistant or a person may draft the next learning.
- said: "attribution line? does that go into the repo or are you just telling me how the commit message will end?" / "it may not always be you working on it. why do we even have that in the xv-agents setup?"
- rule: asking for a promote setting -> say where it goes and what reads it; a draft's attribution names whoever drafted it, not one fixed line per repo
- seen: [stignore-from-gitignore@2026-11-27]
- shared: seanpk/xv-agents#79

### 2026-11-27: xv init's guesses miss on a small Python repo
- added: 2026-11-27 by Sean
- from: init, xv init test_run and modules
- miss: The guessed command 'python3 -m unittest discover -s tests -t .' failed ("Start directory is not importable") because tests/ was not a package. An executable script with no .py ending gave modules: 0 with no reason.
- said: "can we update the test command after the build?"
- rule: guessing on a Python repo -> add '-t .' only when the tests folder is a package; count a script with a Python shebang as a module, or say why modules is 0
- seen: [stignore-from-gitignore@2026-11-27]
- shared: seanpk/xv-agents#219

### 2026-11-27: Init on a repo with no code or git
- added: 2026-11-27 by Sean
- from: init, before xv init
- miss: The folder held only seed files and a handoff: no git, no code, no tests. xv-init assumes an existing repo, so the agent scaffolded one first, outside the brief.
- said: "yes, we're basically taking the build-to-find-out pattern from XV"
- rule: xv-init finds no git repo or no test suite -> scaffold first: seed code, one passing test, a first commit; then xv init
- seen: [stignore-from-gitignore@2026-11-27]
- shared: seanpk/xv-agents#76

## Promoted

One line per promotion: date, the entry, where it went. So nothing is promoted twice.
