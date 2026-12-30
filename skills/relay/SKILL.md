---
name: relay
description: Continue the previous conversation in a new one, without losing anything - for when a conversation grows too long and would be compacted. Use when the user types /relay or says "relay", "平移", "接着上个对话". Builds on the takeover skill (/handoff saves everything first).
---

# relay

Scripts are in `../handoff/scripts/`. **Three-layer loading (L1 → L2 → L3)** — cheaper and cleaner than `/compact`. Do **not** read `handoff/SKILL.md`, `CARD.md`, `HANDOFF.md`, images, docs, or the archive upfront.

1. **Which project?** If the user named none, run `takeover.py`, show the list, and wait for their choice.
2. **Read L1 (one shot)**: run `takeover.py <project folder> --relay`. It updates the archive and prints `CARD.md`, new log lines if any, project status, the archive path, and the last user message (pointer if >400 chars). If the user means another conversation, pass `--from <transcript>`.
3. **Rename** this conversation if you can (T3 Code: `t3_thread_update`) to `<project> - <title in the latest card section>`, without repeating the project name.
4. **Short receipt and stop** until the user confirms:
   ```
   Continuing: <project> — "<old conversation title>"   Archive: <path, and whether it is Verified>
   We were at: ...   Your last request: "<verbatim or #N>"
   Next step: ...
   ```
5. **After takeover, only when the user raises a topic or details differ**:
   - **L2 (topic overview)**: `takeover.py <project folder> --raw --level 2 --grep <keyword>` (matching log/index lines + brief archive hits)
   - **L3 (verbatim exact, no truncation)**: `takeover.py <project folder> --raw --range <A>-<B>` or `--raw --grep <keyword>` (text, quotes, image paths, doc paths intact)
6. **On confirmation**, append to `HANDOFF.md` `### HH:MM · <agent> · Shift-in · "<conversation title>" (<id>)`: corrections and where you start. Skip if the user wants nothing written.
