# Shift-out

Keep shift-out to minimal tool calls (it runs at the end of a long conversation).

1. **One-shot save & archive**: run `sessions.py handoff --self <record folder>` (optionally `--since "<last shift-out, local time>"`). It finds your transcript automatically, saves any new pasted screenshots, archives the conversation verbatim, and prints the counts and `Verified` status. If `--self` cannot detect your id, rerun with `<transcript>` from `sessions.py list --limit 3`.
2. **INDEX (pointers only)**: if step 1 saved new screenshots or you depended on new docs, append 1-line pointers to `INDEX.md`. Do **not** write full verbatim descriptions unless the user asks or a text-only agent needs them.
3. **Log**: append `### HH:MM · <agent> · Shift-out · "<conversation title>" (<id>)` as a short pointer (`- See CARD.md HH:MM.`) plus any loose fact not in the card — do not repeat the card here.
4. **Card (L1 summary)**: append a compact section to `CARD.md` (below). If you switched models or resumed with multiple transcripts, archive each extra one with `sessions.py archive <transcript> <record folder>`.
5. **Tell the user** what was recorded, the next step, and the archive's counts. "Verified": the old conversation can be deleted, but if they keep talking here first, `/handoff` again. "NOT COMPLETE": show what is missing and say not to delete.

## CARD.md section

Only what changed since the previous section; the card as a whole must answer the next agent's first questions in minimal tokens.
```markdown
## YYYY-MM-DD HH:MM · <agent> · "<conversation title>" (<id>)
- Stopped at: done / half-done / waiting on whom; last unfinished request (short, or `#N` pointer if long)
- Next (in order): ...
- Key facts: numbers, deadlines, requirements — source + page
- Decisions: ...   Do not revive: ... (rejected / failed)
- User's words: "<1–3 decisive short quotes, or pointers `#N` if long>"
- Pointers (images / docs / quotes): <paths, page/section, or `#range` / keywords — do not paste full text>
- Risks / to confirm: ...
- Replaces: <earlier card lines no longer true>
```
Once ~300 lines have built up since the last Summary (or the start), append `## YYYY-MM-DD HH:MM · <agent> · Summary` restating everything still true; the next agent reads from there. Go through the last Summary and every section after it line by line: whatever you leave out goes at the end as `- Dropped: <item> — <done / replaced by … / rejected>`.

## INDEX.md entry

Default to **location + 1-line label** (minimal tokens):
```markdown
- <absolute path, or screenshots/<file>> — "<conversation title>" (<id>), YYYY-MM-DD HH:MM · CORE or ref · <1-line label>
```
Only add a longer description / `extract_text.py` facts when the user explicitly asks or a text-only agent cannot open the file/image. Agent-taken screenshots need no `INDEX.md` entry.
