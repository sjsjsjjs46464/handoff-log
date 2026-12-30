"""Print what an agent needs to take over a project.

Usage:
    python takeover.py [PROJECT_OR_RECORD_FOLDER] [--store STORE] [--relay] [--raw] [--level 2|3] [--range A-B] [--grep WORD] [--budget N] [--full] [--from TRANSCRIPT] [--page N]

Three-layer progressive loading (better than lossy compaction):
  L1 (default / --relay): CARD.md + reality check + archive pointer + last user request (short or #N).
  L2 (--raw --level 2 --grep WORD): matching lines in HANDOFF.md / INDEX.md + compact matching turns.
  L3 (--raw --range A-B / --raw --grep WORD): exact verbatim items (no truncation; skips harness/tools unless --full).

The record folder holds HANDOFF.md, CARD.md and INDEX.md. It is the project folder itself, or,
when the user keeps records apart, the folder that STORE/PROJECTS.md maps the project to
("- <project folder> -> <record folder>"). STORE defaults to the HANDOFF_STORE environment variable.
With a store and no folder, it lists the registered projects so the agent can ask which one.

Prints: CARD.md from its latest Summary, HANDOFF.md from the latest Shift-out (capped to keep shift-in
compact; use --full for uncapped output), the size of INDEX.md, and the files in the project changed
since the last record update (or git status).
--relay also updates the latest conversation archive and prints only its pointer + the latest user
message (summary-first, keeping relay far cheaper than staying in a long session).
If the summary disagrees with files or misses details, read just that slice of the archive VERBATIM with:
  --raw --range A-B     print items #A to #B verbatim (no truncation; skips harness/tool noise unless --full)
  --raw --grep WORD     print matching items verbatim with 1 neighboring turn (capped by --budget)
  --raw [--budget N]    print a compact conversation tail (default 8,000 characters)
--from updates and targets the given transcript, e.g. of a conversation that never handed over.
Agents' tools cut long output, so it comes in pages: read page 1, then --page 2 and so on to the last.
Standard library only; writes nothing except those archives.
"""
import contextlib
import io
import os
import re
import subprocess
import sys
from datetime import datetime

sys.dont_write_bytecode = True  # keep __pycache__ out of the skill folder
import sessions  # noqa: E402  (next to this file)

SHIFT_OUT = r" · Shift-out(?: · |$)"
SUMMARY = r" · Summary\s*$"
ARCHIVED = r" · Archived \d+ older conversation"  # written by /handoff all; not work on the project
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build", "release"}
RECORDS = {"HANDOFF.md", "CARD.md", "INDEX.md"}
PAGE = 28000  # bytes; Claude Code cuts tool output at 30,000 characters
LOG_BUDGET = 8000         # chars of HANDOFF.md printed on shift-in (unless --full)
RELAY_LOG_BUDGET = 3000   # chars of HANDOFF.md printed on relay when CARD.md exists
RELAY_BUDGET = 8000       # chars of conversation tail printed on --relay
ASSISTANT_CAP = 1200      # chars per assistant message in compact relay tail
USER_CAP = 2000           # chars per user message in compact relay tail


def read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return None


def norm(p):
    return os.path.normcase(os.path.abspath(p.strip()))


def resolve(folder, store):
    """Return (record_folder, project_folder)."""
    record = folder
    if store and not os.path.isfile(os.path.join(folder, "HANDOFF.md")):
        for m in re.finditer(r"^- (.+?) -> (.+)$", read(os.path.join(store, "PROJECTS.md")) or "", re.M):
            if norm(m.group(1)) == norm(folder):
                record = os.path.abspath(m.group(2).strip())
    log = read(os.path.join(record, "HANDOFF.md")) or ""
    found = [f.strip() for f in re.findall(r"(?:Project folder|项目文件夹)\s*[:：]\s*`?([^`\n]+?)`?\s*$", log, re.M)]
    project = os.path.abspath(found[-1]) if found and os.path.isdir(found[-1]) else record
    return record, project


def from_latest(text, pattern):
    """Text from the latest heading matching pattern (with its day heading), else all of it."""
    heads = [m for m in re.finditer(r"^#{2,3} .*$", text, re.M) if re.search(pattern, m.group(0))]
    if not heads:
        return text
    start = heads[-1].start()
    if heads[-1].group(0).startswith("### "):
        day = text.rfind("\n## ", 0, start)
        if day >= 0:
            return text[day + 1: text.find("\n", day + 1) + 1] + "\n" + text[start:]
    return text[start:]


def clip_tail(text, budget, note):
    """Keep the last `budget` chars on a line boundary."""
    if len(text) <= budget:
        return text
    cut = text.find("\n", len(text) - budget)
    kept = text[cut + 1:] if cut >= 0 else text[-budget:]
    omitted = len(text) - len(kept)
    return f"[{note}: omitted {omitted} earlier chars; use --full or grep to inspect]\n\n{kept}"


def clip_middle(text, cap, head, tail):
    """Keep the start and end of an oversized message."""
    if len(text) <= cap:
        return text
    omitted = len(text) - head - tail
    return f"{text[:head].rstrip()}\n… [omitted {omitted} chars; grep the archive if needed] …\n{text[-tail:].lstrip()}"


def reality(project, since, full=False):
    try:
        r = subprocess.run(["git", "-C", project, "status", "--short"], capture_output=True, text=True, timeout=30)
        if r.returncode == 0:
            log = subprocess.run(["git", "-C", project, "log", "--oneline", "-5"], capture_output=True, text=True, timeout=30)
            return "git status --short:\n" + (r.stdout.strip() or "(clean)") + "\ngit log -5:\n" + log.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    changed = []
    for dirpath, dirnames, filenames in os.walk(project):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for f in filenames:
            if f in RECORDS:
                continue
            p = os.path.join(dirpath, f)
            try:
                m = os.path.getmtime(p)
            except OSError:
                continue
            if m > since:
                changed.append((m, p))
    changed.sort(reverse=True)
    limit = 30 if full else 15
    lines = [f"{datetime.fromtimestamp(m):%Y-%m-%d %H:%M}  {os.path.relpath(p, project)}" for m, p in changed[:limit]]
    more = f"\n… and {len(changed) - limit} more" if len(changed) > limit else ""
    return (f"Files in the project modified after {datetime.fromtimestamp(since):%Y-%m-%d %H:%M}:\n"
            + ("\n".join(lines) or "(none)") + more)


def last_time(archive):
    """When the archived conversation last moved; the file's own date only says when it was archived."""
    times = re.findall(r"^## #\d+ · (\d{4}-\d\d-\d\d \d\d:\d\d) · ", read(archive) or "", re.M)
    return times[-1] if times else ""


def latest_archive(record, transcript):
    """Ensure the archive is up to date (when transcript exists) and return (path, other_titles)."""
    conv = sessions.folders(record)[1]
    arcs = sorted((os.path.join(conv, f) for f in os.listdir(conv) if f.endswith(".md")), key=last_time,
                  reverse=True) if os.path.isdir(conv) else []
    if not transcript and not arcs:
        return None, []
    path = arcs[0] if arcs else None
    if not transcript:
        m = re.search(r"^Transcript: (.+)$", (read(path) or "")[:2000], re.M)
        transcript = m.group(1).strip() if m else ""
    if os.path.isfile(transcript):  # add what was said after the last archive run
        path = sessions.archive(transcript, record)[0] or path
    others = [read(p).split("\n", 1)[0].split(" — ", 1)[-1] for p in arcs if p != path][:5]
    return path, others


def split_items(text):
    """Return list of (item_no, head, body) from an archive file."""
    parts = re.split(r"^(## #(\d+) · .*)$", text, flags=re.M)
    items = []
    for i in range(1, len(parts) - 2, 3):
        items.append((int(parts[i + 1]), parts[i], parts[i + 2].strip()))
    return items


def format_item(head, body, full=False, budget=None, verbatim=False):
    """Format one archive item; returns None to skip harness/tool noise/thinking unless --full."""
    if not full and " · harness" in head:
        return None
    if re.search(r" · summary(?: · |$)", head):
        if not full and not verbatim and budget:
            body = clip_tail(body, max(1000, budget // 2), "summary trimmed")
        return f"{head}\n{body}\n"
    if re.search(r" · user(?: · |$)", head):
        if not full and not verbatim:
            body = clip_middle(body, USER_CAP, 600, 1200)
        return f"{head}\n{body}\n"
    if re.search(r" · assistant(?: · |$)", head):
        if not full and not verbatim:
            body = clip_middle(body, ASSISTANT_CAP, 400, 600)
        return f"{head}\n{body}\n"
    if " · thinking" in head:
        return None
    if not full:
        return None
    flat = " ".join(re.sub(r"^`{3,}$", "", body, flags=re.M).split())
    return f"{head}: {flat[:160]}{'…' if len(flat) > 160 else ''}\n"


def relay_summary(record, transcript):
    """Summary-first relay pointer: archive path, item count, and only the last real user message pointer."""
    path, others = latest_archive(record, transcript)
    if others:
        print("Other archived conversations: " + "; ".join(others))
    if not path:
        return "(no conversation archive — find the old conversation with sessions.py list and rerun with --from)"
    items = split_items(read(path) or "")
    total = items[-1][0] if items else 0
    last_user = ""
    for num, head, body in reversed(items):
        if re.search(r" · user(?: · |$)", head) and " · harness" not in head:
            if len(body) <= 400:
                last_user = f"{head}\n{body}"
            else:
                last_user = (f"{head} ({len(body)} chars — preview omitted; fetch verbatim with "
                             f"--raw --range {num}-{num})")
            break
    lines = [
        f"Archive: {path} ({total} items)",
        "Layer: L1 (key points only — do not read L2/L3 until the user raises that topic or details differ).",
        "  L2 (topic overview): --raw --level 2 --grep <word>",
        "  L3 (verbatim exact): --raw --range <A>-<B>  or  --raw --grep <word>",
    ]
    if last_user:
        lines.append("\nLast user message:\n" + last_user)
    return "\n".join(lines)


def l2_lookup(record, grep_word, budget=RELAY_BUDGET):
    """L2 overview for a topic: matching lines in HANDOFF.md / INDEX.md plus brief archive hits."""
    if not grep_word:
        return "(L2 lookup needs --grep <word>)"
    needle = grep_word.lower()
    out = [f"Layer: L2 (topic overview for '{grep_word}')"]
    for fname in ("HANDOFF.md", "INDEX.md"):
        content = read(os.path.join(record, fname)) or ""
        hits = [ln.strip() for ln in content.splitlines() if needle in ln.lower()]
        if hits:
            out.append(f"\n[{fname}] ({len(hits)} match line(s)):")
            out.extend(hits[:12])
            if len(hits) > 12:
                out.append(f"… and {len(hits) - 12} more")
    path, _ = latest_archive(record, None)
    if path:
        items = split_items(read(path) or "")
        matches = []
        for num, head, body in items:
            if " · harness" in head or " · thinking" in head:
                continue
            if re.search(r" · (user|assistant)(?: · |$)", head) and (needle in body.lower() or needle in head.lower()):
                snippet = " ".join(body.split())[:220]
                matches.append(f"- #{num} ({head.split(' · ')[1]} · {head.split(' · ')[2]}): {snippet}{'…' if len(body) > 220 else ''}")
        if matches:
            out.append(f"\n[Archive hits — fetch exact wording with --raw --range <N>-<N>] ({len(matches)}):")
            out.extend(matches[-12:])
            if len(matches) > 12:
                out.append(f"… ({len(matches) - 12} older hits omitted)")
    return clip_tail("\n".join(out), budget, "L2 trimmed")


def raw_slice(record, transcript, budget=RELAY_BUDGET, item_range=None, grep_word=None, full=False, level=3):
    """Fetch conversation excerpts on demand (L2 overview or L3 verbatim exact slice)."""
    if level == 2 and not item_range:
        return l2_lookup(record, grep_word, budget=budget)
    path, _ = latest_archive(record, transcript)
    if not path:
        return "(no conversation archive — find the old conversation with sessions.py list and rerun with --from)"
    items = split_items(read(path) or "")
    if not items:
        return f"(empty archive: {path})"
    header = f"Archive: {path} ({items[-1][0]} items)\n"
    if item_range:
        lo, hi = item_range
        picked = []
        for num, head, body in items:
            if not (lo <= num <= hi):
                continue
            chunk = format_item(head, body, full=full, budget=budget, verbatim=True)
            if chunk:
                picked.append(chunk)
        if not picked:
            return header + f"(no user/assistant items in #{lo}-#{hi}; add --full to include harness/tools)"
        return header + f"Showing #{lo}-#{hi} (verbatim):\n\n" + "\n".join(picked)
    if grep_word:
        needle = grep_word.lower()
        hits = set()
        for idx, (_, head, body) in enumerate(items):
            if not full and " · harness" in head:
                continue
            if needle in body.lower() or needle in head.lower():
                hits.update(i for i in (idx - 1, idx, idx + 1) if 0 <= i < len(items))
        if not hits:
            return header + f"(no matches for '{grep_word}')"
        picked, used = [], 0
        for idx in sorted(hits):
            num, head, body = items[idx]
            chunk = format_item(head, body, full=full, budget=budget, verbatim=True)
            if not chunk:
                continue
            if used + len(chunk) > budget and picked:
                picked.append(f"[stopped at {budget} chars; narrow --grep or use --range {num}-<end> for exact verbatim items]")
                break
            picked.append(chunk)
            used += len(chunk)
        return header + f"Matches for '{grep_word}' (verbatim, with neighboring turns):\n\n" + "\n".join(picked)
    return header + relay_tail(record, transcript, budget=budget, full=full)


def relay_tail(record, transcript, budget=RELAY_BUDGET, full=False):
    """The end of a conversation archive; compact by default to keep relay cheaper than staying."""
    path, others = latest_archive(record, transcript)
    if not path:
        return "(no conversation archive — find the old conversation with sessions.py list and rerun with --from)"
    if others:
        print("Other archived conversations: " + "; ".join(others))
    text = read(path)
    items = split_items(text)
    picked, used, summary, skipped_tools = [], 0, False, 0
    for _, head, body in reversed(items):
        if re.search(r" · summary(?: · |$)", head):
            if summary:  # the latest one covers the earlier ones
                continue
            summary = True
        chunk = format_item(head, body, full=full, budget=budget)
        if chunk is None:
            if " · thinking" not in head:
                skipped_tools += 1
            continue
        if used + len(chunk) > budget and picked:
            break
        picked.append(chunk)
        used += len(chunk)
    if not picked:
        return "(no matching items in archive tail — grep the archive directly)"
    first = re.match(r"## #(\d+)", picked[-1]).group(1)
    detail = (f"thinking, older summaries and {skipped_tools} tool items omitted; long replies trimmed"
              if not full else "thinking and older summaries left out, tool use shortened")
    return (f"\nShowing items #{first} to the end ({detail}). "
            f"For anything older or cut short, grep the archive; never guess.\n\n" + "\n".join(reversed(picked)))


def list_projects(store):
    """No project given: list the projects in the store, most recently worked on first."""
    rows = []
    for line in (read(os.path.join(store, "PROJECTS.md")) or "").splitlines():
        m = re.match(r"^- (.+?) -> (.+)$", line.strip())
        if not m:
            continue
        folder = m.group(1).strip()
        log = read(os.path.join(m.group(2).strip(), "HANDOFF.md")) or ""
        day = last = ""
        for h in re.finditer(r"^## (\d{4}-\d{2}-\d{2})|^### (.+)$", log, re.M):
            if h.group(1):
                day = h.group(1)
            elif not re.search(ARCHIVED, h.group(2)):
                last = f"{day} {h.group(2)}".strip()
        titles = re.findall(r'^#{2,3} .*?· "([^"\n]+)"', log, re.M)
        rows.append((last[:16], folder, titles[-1] if titles else "", last or "(no entries)"))
    if not rows:
        print(f"No projects registered in {os.path.join(store, 'PROJECTS.md')}.")
        return 1
    print("No project given. Ask the user which one to take over (number or name), then rerun with its folder:\n")
    for i, (_, folder, title, last) in enumerate(sorted(rows, reverse=True), 1):
        base = os.path.basename(folder.rstrip("/\\"))
        name = title if title.startswith(base) else base + (f" - {title}" if title else "")
        print(f"{i}. {name}  —  {folder}\n   last: {last}")
    return 0


def paginate(text):
    """Split text at line ends into pages of at most PAGE bytes; longer lines are cut into pieces."""
    pages, current, size = [], [], 0
    for line in text.splitlines(keepends=True):
        pieces = [line] if len(line.encode("utf-8")) <= PAGE else [line[i:i + PAGE // 4] for i in range(0, len(line), PAGE // 4)]
        for piece in pieces:
            n = len(piece.encode("utf-8"))
            if current and size + n > PAGE:
                pages.append("".join(current))
                current, size = [], 0
            current.append(piece)
            size += n
    return pages + ["".join(current)]


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    argv, page = sys.argv[1:], 1
    if "--page" in argv:
        i = argv.index("--page")
        page = int(argv[i + 1]) if argv[i + 1:] and argv[i + 1].isdigit() else 1
        del argv[i:i + 2]
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = report(argv)
    pages = paginate(out.getvalue())
    if not 1 <= page <= len(pages):
        print(f"No page {page}: there are {len(pages)}.")
        return 1
    if len(pages) > 1:
        print(f"PAGE {page} of {len(pages)}" + (" — read them all before you reply" if page < len(pages) else " (last)") + "\n")
    print(pages[page - 1].rstrip("\n"))
    if page < len(pages):
        print(f"\nEND OF PAGE {page} of {len(pages)}. Not finished: run the same command with --page {page + 1}.")
    return code


def report(argv):
    full = "--full" in argv
    argv = [x for x in argv if x != "--full"]
    raw = "--raw" in argv
    argv = [x for x in argv if x != "--raw"]
    level = 3
    if "--level" in argv:
        i = argv.index("--level")
        if i + 1 < len(argv) and argv[i + 1] in ("2", "3"):
            level = int(argv[i + 1])
        del argv[i:i + 2]
        raw = True
    relay = "--relay" in argv
    argv = [x for x in argv if x != "--relay"]
    budget = RELAY_BUDGET
    if "--budget" in argv:
        i = argv.index("--budget")
        if i + 1 < len(argv) and argv[i + 1].isdigit():
            budget = max(1000, int(argv[i + 1]))
        del argv[i:i + 2]
    item_range = None
    if "--range" in argv:
        i = argv.index("--range")
        raw_arg = argv[i + 1] if i + 1 < len(argv) else ""
        m = re.match(r"^(\d+)(?:-(\d+))?$", raw_arg)
        if m:
            lo = int(m.group(1))
            hi = int(m.group(2)) if m.group(2) else lo
            item_range = (min(lo, hi), max(lo, hi))
        del argv[i:i + 2]
        raw = True
    grep_word = None
    if "--grep" in argv:
        i = argv.index("--grep")
        grep_word = argv[i + 1] if i + 1 < len(argv) else ""
        del argv[i:i + 2]
        raw = True
    transcript = None
    if "--from" in argv:
        i = argv.index("--from")
        transcript, relay = (argv[i + 1] if i + 1 < len(argv) else ""), True
        del argv[i:i + 2]
        if not os.path.isfile(transcript):
            print(f"No such transcript: {transcript}")
            return 1
    store = sessions.store()
    if "--store" in argv:
        i = argv.index("--store")
        store = argv[i + 1] if i + 1 < len(argv) else store
        del argv[i:i + 2]
    if not argv and store:
        return list_projects(store)
    record, project = resolve(os.path.abspath(argv[0] if argv else "."), store)
    log_path = os.path.join(record, "HANDOFF.md")
    log = read(log_path)
    if log is None:
        print(f"No HANDOFF.md for {record}. Nothing to take over; create one with the handoff skill.")
        return 1
    if raw and not relay:
        print(raw_slice(record, transcript, budget=budget, item_range=item_range, grep_word=grep_word, full=full, level=level))
        return 0
    card_path = os.path.join(record, "CARD.md")
    card = read(card_path)
    print(f"# Shift-in — records {record} · project {project}\n")
    print("## CARD.md" + (" (from the latest Summary)" if card and re.search("^## .*" + SUMMARY, card, re.M) else "") + "\n")
    print((from_latest(card, SUMMARY).strip() if card else "(no card yet — read the log below)"), "\n")
    heads = [h for h in re.findall(r"^### .+$", log, re.M) if not re.search(ARCHIVED, h)]
    latest_is_shift_out = bool(heads and re.search(SHIFT_OUT, heads[-1]))
    print("## HANDOFF.md (from the latest Shift-out)\n")
    if relay and card and latest_is_shift_out and not full:
        print("(no entries after the latest Shift-out — covered by CARD.md above; use --full to print it)\n")
    else:
        recent_log = from_latest(log, SHIFT_OUT).strip()
        if not full:
            cap = RELAY_LOG_BUDGET if (relay and card) else LOG_BUDGET
            recent_log = clip_tail(recent_log, cap, "HANDOFF.md trimmed")
        print(recent_log, "\n")
    if heads and not latest_is_shift_out:
        print(f"NOTE: the last entry is not a Shift-out ({heads[-1][4:]}). That conversation may have stopped without handing over.\n")
    index = read(os.path.join(record, "INDEX.md"))
    n = len(re.findall(r"^- ", index, re.M)) if index else 0
    print(f"## INDEX.md: {n} entries — open only when the next step needs a file or screenshot.\n")
    since = max(os.path.getmtime(p) for p in (log_path, card_path) if os.path.exists(p))
    print("## Reality check\n")
    print(reality(project, since, full=full))
    if relay:
        print("\n## Conversation archive (relay)\n")
        if full:
            print(relay_tail(record, transcript, budget=budget, full=True))
        elif raw:
            print(raw_slice(record, transcript, budget=budget, item_range=item_range, grep_word=grep_word, full=False, level=level))
        else:
            print(relay_summary(record, transcript))
    return 0


if __name__ == "__main__":
    sys.exit(main())
