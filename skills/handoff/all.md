# /handoff all

Archives every conversation on this machine that is worth keeping, after the user has picked. Needs a store (`sessions.py list` prints it).

1. **List**: `sessions.py pending` prints the conversations not fully archived. If one is too unclear to judge from its title and first message, look at `sessions.py quotes <transcript>`.
2. **Let the user pick, then stop.** Show one numbered table in two groups, and wait for the answer:
   - *Suggest keeping*: number, title, last active, days left, project it goes to (existing, or a new name)
   - *Suggest skipping*, with a reason of a few words: tests ("hi"), one-off questions, throwaway chats

   When unsure, suggest keeping. Archive nothing before the user answers, however obvious it looks.
3. **Archive the picked ones**: `sessions.py archive <transcript> <record folder>` for each. For a new project, first create the record folder as in `SKILL.md`. Do your own conversation last, as a normal shift-out (`shift-out.md`).
4. **Summarise**: from `sessions.py quotes` and the end of each archive, append one entry per project to its `HANDOFF.md`, only with what the records do not have yet. Old conversations must not override newer entries, hence the dates:
   ```markdown
   ### HH:MM · <agent> · Archived <n> older conversation(s)
   - "<title>" (<id>), last active YYYY-MM-DD: what it was about; result; what was left open; decisions and rejected ideas
   ```
   Do not touch `CARD.md`. Screenshots the user pasted are saved but not described; say so in the entry. Whoever takes the project over describes those it needs.
5. **Remember the rest**: `sessions.py pending --skip <id> <id> …` for those the user declined, so they are not listed again unless they grow.
6. **Tell the user**: what was archived where, "Verified" or not for each, and what was skipped. Skipping only hides a conversation from this list.

**Never clean up on your own.** Do not delete, clear or close any conversation, transcript or file, archived or skipped. Whether to clean up is the user's decision: say what could go, and act only after they confirm exactly that. Picking what to archive is not permission to delete the rest.
