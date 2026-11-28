---
date: 2026-11-27
slice: 2026-11-27-verify
who: ["Sean"]
---

# May a test use a fake Syncthing?

Yes, only for a behavior a real Syncthing can not be made to show, such as a rescan that never ends.
Every other test still runs a real throwaway Syncthing.
Decided solo (seats.two_people: solo), after a check showed a paused folder makes Syncthing refuse the rescan (HTTP 500) instead of staying busy.
