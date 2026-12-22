# Shift-out

1. **Find your transcript**: `sessions.py list --limit 5`. If your context was compacted, `sessions.py quotes <transcript>` prints the user's messages verbatim.
2. **Catch up**: `sessions.py images <transcript> <record folder> --since "<your last shift-out, local time>"` saves pasted screenshots; add what is missing to `INDEX.md`. Read `HANDOFF.md` from the latest Shift-out to the end: other conversations may have logged work, and your card must cover it too, because the next agent reads the log only from this shift-out on.
3. **Log**: append `### HH:MM · <agent> · Shift-out · "<conversation title>" (<id>)` with what is new since your last entry.
4. **Card**: append a section to `CARD.md` (below).
5. **Archive, last**: `sessions.py archive <transcript> <record folder>`. It adds every message, reply and tool output not yet archived, then checks each one. If you switched models or resumed and the conversation has several transcripts, archive each.
6. **Tell the user** what was recorded, the next step and the archive's counts. "Verified": the old conversation can be deleted, but if they keep talking here first, `/handoff` again. "NOT COMPLETE": show what is missing and say not to delete.

## CARD.md section

Only what changed since the previous section; the card as a whole must answer the next agent's first questions.
```markdown
## YYYY-MM-DD HH:MM · <agent> · "<conversation title>" (<id>)
- Stopped at: done / half-done / waiting on whom; the user's last unfinished request, verbatim
- Next (in order): ...
- Key facts: numbers, deadlines, requirements — source + page
- Decisions: ...   Do not revive: ... (rejected / failed)
- User's words: "<the verbatim quotes behind these decisions>"
- Risks / to confirm: ...
- Replaces: <earlier card lines no longer true>
```
Once ~300 lines have built up since the last Summary (or the start), append `## YYYY-MM-DD HH:MM · <agent> · Summary` restating everything still true; the next agent reads from there. Go through the last Summary and every section after it line by line: whatever you leave out goes at the end as `- Dropped: <item> — <done / replaced by … / rejected>`.

## INDEX.md entry

```markdown
- <absolute path, or screenshots/<file>> — from "<conversation title>" (<id>), YYYY-MM-DD HH:MM
  - User's words: "<verbatim>"   · CORE or reference (superseded by …)
  - Key facts: requirements, numbers, deadlines, wording, with page or section (≤ 10 lines)
```
`extract_text.py <file>` prints the text of docx/pptx/xlsx/xmind/pdf.

**Screenshots** also get a description complete enough to work from without opening the image:
- all text verbatim, pop-ups and toolbars included;
- the structure: table rows × columns with values, which arrow goes where, hierarchy, order, what is highlighted or crossed out;
- what it means for the work, kept apart from what is shown;
- anything illegible or cut off.

This is for images the user pasted. Your own screenshots need no entry: if one matters, say in a few words in the log what it showed.
