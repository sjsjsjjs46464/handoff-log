## Handoff records

Project records are shared between AI agents. The rules are in `<path to handoff-log>/skills/`; read a file only when it applies:

- After your first real work on a project each day, or when the user asks to record something: `handoff/SKILL.md`
- `handoff`, "交班", or quota running out: `handoff/SKILL.md` and `handoff/shift-out.md`
- `takeover`, "接班": `takeover/SKILL.md`
- `relay`, "平移": `relay/SKILL.md`

Records are append-only: never edit or delete what is there. Do not mention routine entries in your replies.
