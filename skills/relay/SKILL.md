---
name: relay
description: Continue the previous conversation in a new one, without losing anything - for when a conversation grows too long and would be compacted. Use when the user types /relay or says "relay", "平移", "接着上个对话". Builds on the takeover skill (/handoff saves everything first).
---

# relay

Do `/takeover` (`../takeover/SKILL.md`), with two differences:

- Step 2: run `takeover.py <project folder> --relay`. It also adds to the archive whatever was said after the shift-out, and prints the end of that conversation. Treat it as your own memory. If the user means another conversation, use `--from <transcript>`.
- Step 4: a short receipt:
  ```
  Continuing: <project> — "<old conversation title>"   Archive: <path, and whether it is Verified>
  We were at: ...   Your last request: "<verbatim>"
  Next step: ...
  ```
