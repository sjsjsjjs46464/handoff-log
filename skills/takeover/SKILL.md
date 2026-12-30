---
name: takeover
description: Shift-in - take over a project from the previous AI agent. Use when the user types /takeover or says "takeover", "接班", "接手". Builds on the handoff skill (/handoff = shift-out).
---

# takeover

Read `../handoff/SKILL.md` first (base rules). Scripts are in `../handoff/scripts/`.

1. **Which project?** If the user named none, run `takeover.py`, show the list, and wait for their choice.
2. **Read L1**: `takeover.py <project folder>` prints the card, the log since the last shift-out (capped; pass `--full` only if needed) and the files changed since. If it says there are more pages, read them all (`--page 2`, …). Do not open `INDEX.md`, images, docs, or archives upfront. Only when the user later mentions a topic or details differ:
   - **L2 (overview)**: `takeover.py <project folder> --raw --level 2 --grep <word>`
   - **L3 (verbatim exact)**: `takeover.py <project folder> --raw --range <A>-<B>` or `--raw --grep <word>`
   If it notes that the last conversation never handed over (quota ran out, say), find that conversation with `sessions.py list` and rerun with `--from <transcript>`: this archives it and prints its end. Include in step 5 what the records lack.
3. **Rename** this conversation if you can (T3 Code: `t3_thread_update`) to `<project> - <title in the latest card section>`, without repeating the project name.
4. **Reply with the receipt and stop** until the user confirms.
5. **On confirmation**, append to `HANDOFF.md` `### HH:MM · <agent> · Shift-in · "<conversation title>" (<id>)`: what the user corrected, and what you start with. This is today's entry. If the user wants nothing written, skip it.

## Receipt

~20 lines in the user's language: the facts the next step depends on and those most easily gotten wrong.
```
Taken over: <project> — <one sentence>
Stopped at: ...   Next step: ...
Key facts for the next step: ... (source + page)
Decisions in force: ...   Do not revive: ...
Risks / to confirm / mismatches with the files: ...
Screenshots relied on: <paths the user can open>
```
