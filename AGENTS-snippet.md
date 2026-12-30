## Handoff records

Project records are shared between AI agents. The rules are in `<path to handoff-log>/skills/`; read a file only when triggered (on demand only, no automatic daily writes):

- `handoff`, "交班", quota running out, or explicitly asked to record: `handoff/SKILL.md` and `handoff/shift-out.md`
- `takeover`, "接班": `takeover/SKILL.md`
- `relay`, "平移": `relay/SKILL.md`

Records are append-only: never edit or delete what is there. Read L1 (card) first; open L2 (log/index) or L3 (verbatim archive slice) only when the user raises that topic or details differ.
