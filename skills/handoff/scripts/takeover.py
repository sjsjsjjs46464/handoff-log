"""Print what an agent needs to take over a project.

Usage:
    python takeover.py [PROJECT_OR_RECORD_FOLDER] [--store STORE] [--relay] [--from TRANSCRIPT] [--page N]

The record folder holds HANDOFF.md, CARD.md and INDEX.md. It is the project folder itself, or,
when the user keeps records apart, the folder that STORE/PROJECTS.md maps the project to
("- <project folder> -> <record folder>"). STORE defaults to the HANDOFF_STORE environment variable.
With a store and no folder, it lists the registered projects so the agent can ask which one.

Prints: CARD.md from its latest Summary, HANDOFF.md from the latest Shift-out, the size of INDEX.md,
and the files in the project changed since the last record update (or git status).
--relay also brings the latest conversation archive up to date and prints its end (about 60,000
characters): messages and replies verbatim, tool use shortened to one line each.
--from does the same for the given transcript, e.g. of a conversation that never handed over.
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


def reality(project, since):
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
    lines = [f"{datetime.fromtimestamp(m):%Y-%m-%d %H:%M}  {os.path.relpath(p, project)}" for m, p in changed[:30]]
    more = f"\n… and {len(changed) - 30} more" if len(changed) > 30 else ""
    return (f"Files in the project modified after {datetime.fromtimestamp(since):%Y-%m-%d %H:%M}:\n"
            + ("\n".join(lines) or "(none)") + more)


def last_time(archive):
    """When the archived conversation last moved; the file's own date only says when it was archived."""
    times = re.findall(r"^## #\d+ · (\d{4}-\d\d-\d\d \d\d:\d\d) · ", read(archive) or "", re.M)
    return times[-1] if times else ""


def relay_tail(record, transcript, budget=60000):
    """The end of a conversation archive: messages and replies verbatim, tool use in one line each."""
    conv = sessions.folders(record)[1]
    arcs = sorted((os.path.join(conv, f) for f in os.listdir(conv) if f.endswith(".md")), key=last_time,
                  reverse=True) if os.path.isdir(conv) else []
    if not transcript and not arcs:
        return "(no conversation archive — find the old conversation with sessions.py list and rerun with --from)"
    path = arcs[0] if arcs else None
    if not transcript:
        m = re.search(r"^Transcript: (.+)$", (read(path) or "")[:2000], re.M)
        transcript = m.group(1).strip() if m else ""
    if os.path.isfile(transcript):  # add what was said after the last archive run
        path = sessions.archive(transcript, record)[0] or path
    others = [read(p).split("\n", 1)[0].split(" — ", 1)[-1] for p in arcs if p != path][:5]
    if others:
        print("Other archived conversations: " + "; ".join(others))
    if not path:
        return "(nothing to show)"
    text = read(path)
    parts = re.split(r"^(## #\d+ · .*)$", text, flags=re.M)
    picked, used, summary = [], 0, False
    for i in range(len(parts) - 2, 0, -2):
        head, body = parts[i], parts[i + 1].strip()
        if re.search(r" · summary(?: · |$)", head):
            if summary:  # the latest one covers the earlier ones
                continue
            summary = True
        if re.search(r" · (user|assistant|summary)(?: · |$)", head):
            chunk = f"{head}\n{body}\n"
        elif " · thinking" in head:
            continue
        else:
            flat = " ".join(re.sub(r"^`{3,}$", "", body, flags=re.M).split())
            chunk = f"{head}: {flat[:160]}{'…' if len(flat) > 160 else ''}\n"
        if used + len(chunk) > budget and picked:
            break
        picked.append(chunk)
        used += len(chunk)
    first = re.match(r"## #(\d+)", picked[-1]).group(1)
    return (f"\nShowing items #{first} to the end (thinking and older summaries left out, tool use shortened). "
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
    relay = "--relay" in argv
    argv = [x for x in argv if x != "--relay"]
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
    card_path = os.path.join(record, "CARD.md")
    card = read(card_path)
    print(f"# Shift-in — records {record} · project {project}\n")
    print("## CARD.md" + (" (from the latest Summary)" if card and re.search("^## .*" + SUMMARY, card, re.M) else "") + "\n")
    print((from_latest(card, SUMMARY).strip() if card else "(no card yet — read the log below)"), "\n")
    print("## HANDOFF.md (from the latest Shift-out)\n")
    print(from_latest(log, SHIFT_OUT).strip(), "\n")
    heads = [h for h in re.findall(r"^### .+$", log, re.M) if not re.search(ARCHIVED, h)]
    if heads and not re.search(SHIFT_OUT, heads[-1]):
        print(f"NOTE: the last entry is not a Shift-out ({heads[-1][4:]}). That conversation may have stopped without handing over.\n")
    index = read(os.path.join(record, "INDEX.md"))
    n = len(re.findall(r"^- ", index, re.M)) if index else 0
    print(f"## INDEX.md: {n} entries — open only when the next step needs a file or screenshot.\n")
    since = max(os.path.getmtime(p) for p in (log_path, card_path) if os.path.exists(p))
    print("## Reality check\n")
    print(reality(project, since))
    if relay:
        print("\n## Conversation so far (relay)\n")
        print(relay_tail(record, transcript))
    return 0


if __name__ == "__main__":
    sys.exit(main())
