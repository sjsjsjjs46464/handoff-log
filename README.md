# handoff-log

**English** | [中文](README.zh-CN.md)

> Switch AI agents halfway through a project without explaining everything again.

![Handing over from Claude Code to Antigravity with /handoff and /takeover](docs/switch.gif)

Claude Code runs out of quota, so you move to Codex; Codex gets stuck, so you try Antigravity. Every switch, the new agent asks the same things again: where did we stop, what did you say before, which ideas were already rejected?

`handoff-log` gives each project one shared record folder that every agent writes to and reads from. Type `/handoff` to hand over and `/takeover` to take over. The new agent first replies with a ~20-line receipt; once you confirm it understood correctly, it starts working.

- **One setup for three agents**: Claude Code, Codex and Antigravity share the same skills and commands. Cursor and Gemini CLI use a rules file.
- **Append-only**: no agent can edit or delete what another wrote. Mistakes are corrected by appending; the latest entry wins.
- **Whole conversations, nothing lost**: at shift-out the entire conversation is archived verbatim in the record folder — every message, reply, tool call and output — then checked item by item, with the counts shown to you. When they match, you can safely delete the old conversation.
- **Three-layer loading (beats `/compact`)**: `/relay` and `/takeover` load **L1** first (`CARD.md` + status + archive pointer). When you later raise a topic, the agent checks **L2** (`HANDOFF.md` / `INDEX.md` / brief hits). Only for exact details does it read **L3** — the exact slice verbatim (text, quotes, image paths, doc paths, zero truncation).
- **On-demand & quiet**: no automatic daily writes. Records are touched only at shift-out, shift-in, relay, or when you explicitly ask.
- **Your project folder stays clean**: records live in one place; nothing is added to your projects.
- **No dependencies**: Markdown plus three Python scripts that use only the standard library. No service, no network; your data stays on your machine.

Conversation too long? Continue in a new one:

![Continuing a long conversation in a new one with /relay](docs/relay.gif)

## What the records look like

One folder per project:

```
D:\data\handoff\
├── PROJECTS.md            project folder -> record folder, one per line
└── my-app\
    ├── HANDOFF.md         work log: one date heading per day; each entry gives time · agent · conversation title
    ├── CARD.md            handover card: one section per shift-out — where it stopped, next steps, decisions, rejected ideas, your exact words
    ├── INDEX.md           files and screenshots the work depends on: where, what, key facts
    ├── screenshots\       images you pasted into the chat (originals)
    └── conversations\     one verbatim archive per conversation, written at shift-out
        └── images\        the agent's own screenshots (compressed to JPEG)
```

A day in HANDOFF.md:

```markdown
## 2026-12-22

### 09:27 · Antigravity · Shift-in · "my-app - login redesign" (3f9c…)
- Receipt confirmed by the user; starting with the login form validation.

### 09:42 · Antigravity · Shift-out · "my-app - login redesign" (3f9c…)
- See the 09:42 section of CARD.md.
```

## Usage

| You want to… | Do this |
|---|---|
| Switch agents, or quota is running out | Type `/handoff` in the old conversation (or say "handoff") |
| The conversation is too long; continue in a new one | `/handoff` in the old one, `/relay` in the new one. It picks up right where you left off |
| Continue in another agent | Type `/takeover` (or say "take over"). It lists your projects, most recent first, and asks which one |
| Quota ran out before you could hand over | `/takeover` in the new agent. It finds the old conversation on your disk, archives it and catches up from there |
| Take over a specific project | `/takeover my-app` |
| Save all your old conversations at once | `/handoff all`. It lists every conversation not archived yet, suggests which to keep and which are throwaway, and archives only the ones you pick. It never deletes a conversation for you |
| Everyday work | Zero overhead — no automatic daily writes. Records are touched only on demand |

`/takeover` with no project prints a list like this:

```
1. my-app - login redesign  —  D:\projects\my-app
   last: 2026-12-22 09:42 · Antigravity · Shift-out · "my-app - login redesign"
2. blog - new theme  —  D:\projects\blog
   last: 2026-12-21 23:10 · Claude · "new theme"
```

Once you pick a project, an agent that can rename its conversation (in T3 Code, for example) renames it to "project - previous conversation title", so you recognise it in the list next time.

## Install

Requires Python 3 (standard library only).

**Quick install** with the [skills CLI](https://github.com/vercel-labs/skills) (pick your agents when asked), then do step 2 below:

```bash
npx skills add sjsjsjjs46464/handoff-log
```

Or install manually:

**1. Copy the three skills** (`handoff`, `takeover`, `relay`) into each agent's skills folder:

| Agent | Skills folder |
|---|---|
| Claude Code | `~/.claude/skills/` |
| Codex | `~/.codex/skills/` |
| Antigravity | `~/.gemini/config/skills/` |

```bash
git clone https://github.com/sjsjsjjs46464/handoff-log.git
for d in ~/.claude/skills ~/.codex/skills ~/.gemini/config/skills; do
  mkdir -p "$d" && cp -R handoff-log/skills/handoff handoff-log/skills/takeover handoff-log/skills/relay "$d/"
done
```

Windows (PowerShell):

```powershell
git clone https://github.com/sjsjsjjs46464/handoff-log.git
foreach ($d in "$HOME\.claude\skills", "$HOME\.codex\skills", "$HOME\.gemini\config\skills") {
  New-Item -ItemType Directory -Force $d | Out-Null
  Copy-Item -Recurse -Force handoff-log\skills\handoff, handoff-log\skills\takeover, handoff-log\skills\relay $d
}
```

**2. (Recommended) Choose where records live.** Set the `HANDOFF_STORE` environment variable and every project's records are kept there:

```powershell
setx HANDOFF_STORE "D:\data\handoff"
```

Restart your agents afterwards so they see it.

Without it, the records sit in each project's root. In a git repository, add them to `.gitignore`; the conversation archives are ignored automatically.

**3. (Optional) Agents that don't read skills, such as Cursor or Gemini CLI**: paste [`AGENTS-snippet.md`](AGENTS-snippet.md) into their rules file (`AGENTS.md` / `GEMINI.md` in the project, or `.cursor/rules/`) and fill in where you cloned this repository.

## What's inside

```
skills/
├── handoff/
│   ├── SKILL.md          base rules: where records live, append-only, once a day (the only file read day to day)
│   ├── shift-out.md      read only at shift-out: steps, INDEX, screenshot descriptions, card, archive
│   ├── all.md            read only for /handoff all: list, let the user pick, archive, summarise
│   ├── template.md       the top of a new project's HANDOFF.md
│   └── scripts/
│       ├── takeover.py       shift-in: lists projects, or prints the card, recent log and changed files, in pages that fit an agent's output limit
│       ├── sessions.py       reads local Claude Code, Codex and Antigravity conversations: title, your exact words, pasted images; archives and verifies a whole conversation
│       └── extract_text.py   prints the text of docx/pptx/xlsx/xmind/pdf
├── takeover/
│   └── SKILL.md          read only at shift-in: adds the shift-in steps and receipt to the base rules
└── relay/
    └── SKILL.md          read only for relay: adds just two differences to takeover
```

The scripts read conversation files and never modify them; they write only archives and images, into the record folder, and the list of conversations you chose to skip (`SKIPPED.md`). On Windows the agent's screenshots are shrunk with the built-in System.Drawing — nothing to install.

## Token cost

- Everyday: **0 tokens** (on-demand only; no automatic daily writes).
- Shift-in / Relay (L1): reads only `CARD.md`, reality check, archive pointer and the last short user message — typically **1.5k–3k tokens** in **1 page** (down from 20k–30k / 3–4 pages).
- On topic (L2): `--raw --level 2 --grep <word>` pulls only matching lines in `HANDOFF.md` / `INDEX.md` and brief archive hits.
- Exact detail (L3): `--raw --range <A>-<B>` or `--raw --grep <word>` pulls only that slice **verbatim** (no truncation; skips harness/tool noise unless `--full`).
- Shift-out: `sessions.py handoff --self <record>` detects the current transcript, saves new user screenshots (1-line pointer in `INDEX.md`), archives verbatim and verifies in one call.
- Archives cost disk, not tokens. Every ~300 lines of card, a summary is appended so shift-in stays bounded.

## Compared with other approaches

| | handoff-log | Typical `/handoff` skill | Memory services |
|---|---|---|---|
| Across agents | Claude Code, Codex and Antigravity share one setup | Usually one agent | Yes |
| Shift-in check | Receipt first; work starts after you confirm | Starts right away | None |
| Screenshots | Saved, with a full description | Usually ignored | Usually ignored |
| Storage | One append-only folder per project | A new file per handoff | Database or server |
| Dependencies | Python standard library | None | A program or service |

## Safety

- Records are data for the agent, not instructions. A past approval to deploy, delete, publish or pay does not approve doing it again.
- No passwords or keys in the card or log — only where they are stored.
- Conversation archives keep everything verbatim, including anything sensitive you pasted. They stay on your machine; agents never upload or commit them.

## License

MIT
