"""Find conversations, recover the user's exact words, and archive whole conversations.
Reads Claude Code (~/.claude/projects/*/<id>.jsonl), Codex (~/.codex/sessions/**/rollout-*.jsonl) and
Antigravity (~/.gemini/antigravity/brain/<id>/.system_generated/logs/transcript_full.jsonl) transcripts.
Reads transcripts, never changes them; writes only into the record folder and the store; sends nothing anywhere.
Standard library only (on Windows, `archive` shrinks the agent's screenshots with the built-in PowerShell).

    python sessions.py list [--grep WORD] [--limit 20]     the store, and recent conversations: time, agent, title, id
    python sessions.py pending [--skip ID ...]
        conversations not (fully) archived in the store; --skip records in STORE/SKIPPED.md the ones the user
        does not want kept: they are listed again only if the user writes more in them
    python sessions.py quotes TRANSCRIPT [--since TIME]    the user's messages, verbatim, with times
    python sessions.py images TRANSCRIPT RECORD [--since TIME]
        save the screenshots the user pasted into RECORD/screenshots; identical images are saved once;
        prints "<time> <path>" per image
    python sessions.py handoff RECORD [TRANSCRIPT] [--self] [--since TIME]
        one-shot shift-out: detect current transcript (--self), save new user screenshots,
        archive verbatim, verify, and print a short summary.
    python sessions.py archive TRANSCRIPT RECORD
        append the whole conversation, verbatim, to RECORD/conversations/<date>-<agent>-<id>.md (only items
        not yet there): messages, replies, thinking, tool calls and outputs. The user's images go to
        RECORD/screenshots, the agent's own to RECORD/conversations/images as compressed JPEGs.
        Then checks every item against the transcript and prints the counts.

TRANSCRIPT is a file, or a conversation id (part of it will do if unique).
RECORD is the record folder (the one with HANDOFF.md). Folders already there are reused; new ones are named
in Chinese when HANDOFF.md is in Chinese. TIME is local ("2026-12-22 09:42") unless it carries a zone.
"""
import argparse
import base64
import glob
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone
from urllib.parse import unquote

HOME = os.path.expanduser("~")
CLAUDE_GLOB = os.path.join(HOME, ".claude", "projects", "*", "*.jsonl")
CODEX_GLOB = os.path.join(HOME, ".codex", "sessions", "**", "rollout-*.jsonl")
AG_DIR = os.path.join(HOME, ".gemini", "antigravity")
AG_GLOB = os.path.join(AG_DIR, "brain", "*", ".system_generated", "logs", "transcript_full.jsonl")
AG_REQUEST = re.compile(r"<USER_REQUEST>\s*(.*?)\s*</USER_REQUEST>", re.S)
IMAGE_EXT = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp"}

STRIP = [re.compile(p, re.S) for p in (
    r"<system-reminder>.*?</system-reminder>", r"<t3_context\b.*?</t3_context>",
    r"<local-command-caveat>.*?</local-command-caveat>", r"<environment_context>.*?</environment_context>",
    r"<command-message>.*?</command-message>", r"<external_codex_apps_\w+>.*?</external_codex_apps_\w+>",
    r"<turn_aborted>.*?</turn_aborted>", r"\[Attached (?:file|image)[^\]]*\]", r"\[Image: [^\]]*\]")]
CITATIONS = re.compile(r"<assistant_citations>.*?(\[.*\]).*?</assistant_citations>", re.S)
NOISE = re.compile(r"^\s*(\[command /(compact|clear|cost|context)\]|<task-notification>|<local-command-stdout>|"
                   r"Compacted|This session is being continued|The following is the Codex agent history)", re.S)
CODEX_SKIP = ("<environment_context>", "<user_instructions>", "# AGENTS.md", "<permissions")


def local_time(ts):
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone().strftime("%Y-%m-%d %H:%M")
    except (AttributeError, ValueError):
        return "?"


def store():
    """HANDOFF_STORE; on Windows also as saved by setx, which programs started earlier do not see."""
    value = os.environ.get("HANDOFF_STORE")
    if not value and os.name == "nt":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
                value = winreg.QueryValueEx(key, "HANDOFF_STORE")[0]
        except OSError:
            pass
    return value


def utc(when):
    """--since as the UTC form transcripts use; a time without a zone is local time."""
    return datetime.fromisoformat(when.replace("Z", "+00:00")).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")


def transcripts():
    return glob.glob(CLAUDE_GLOB) + glob.glob(CODEX_GLOB, recursive=True) + glob.glob(AG_GLOB)


def find_transcript(name):
    if os.path.isfile(name):
        return name
    hits = [p for p in transcripts() if name in session_id(p)]
    if len(hits) != 1:
        sys.exit(f"{name}: no such file, and {len(hits)} conversations have it in their id.")
    return hits[0]


def agent_of(path):
    p = os.path.abspath(path)
    if os.sep + ".codex" + os.sep in p:
        return "codex"
    if os.sep + ".gemini" + os.sep in p:
        return "antigravity"
    return "claude"


def folders(record):
    """(screenshots, conversations, agent images) inside the record folder."""
    try:
        with open(os.path.join(record, "HANDOFF.md"), encoding="utf-8") as f:
            zh = re.search("[\u4e00-\u9fff]", f.read(600))
    except OSError:
        sys.exit(f"{record} has no HANDOFF.md — pass the record folder, not the project folder.")

    def pick(parent, en, cn):
        for name in (en, cn):
            if os.path.isdir(os.path.join(parent, name)):
                return os.path.join(parent, name)
        return os.path.join(parent, cn if zh else en)

    conv = pick(record, "conversations", "对话")
    return pick(record, "screenshots", "截图"), conv, pick(conv, "images", "图")


def session_id(path):
    if agent_of(path) == "antigravity":
        return ag_id(path)
    m = re.search(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}(?=\.jsonl$)", path)
    return m.group(0) if m else os.path.basename(path)[:-6]


def ag_id(path):
    """Antigravity conversation id = the brain/<id> folder name."""
    return os.path.basename(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(path)))))


def ag_titles():
    """Antigravity keeps conversation titles in conversation_summaries.db (opened read-only)."""
    try:
        db = os.path.join(AG_DIR, "conversation_summaries.db")
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        rows = dict(con.execute("select conversation_id, title from conversation_summaries"))
        con.close()
        return rows
    except sqlite3.Error:
        return {}


def ag_inputs(path):
    """Yield (timestamp, text, [image paths]) for each message the user typed in Antigravity."""
    for line in open(path, encoding="utf-8", errors="replace"):
        try:
            o = json.loads(line)
        except ValueError:
            continue
        if o.get("type") != "USER_INPUT":
            continue
        m = AG_REQUEST.search(o.get("content") or "")
        imgs = [os.path.normpath(x.get("uri", "")) for x in o.get("media") or []
                if os.path.splitext(x.get("uri", ""))[1].lower() in IMAGE_EXT]
        yield o.get("created_at"), (m.group(1) if m else ""), imgs


def clean(text):
    quotes = []
    m = CITATIONS.search(text)
    if m:
        try:
            for item in json.loads(m.group(1)):
                c = item.get("citation", {})
                quotes.append((" ".join(c.get("text", "").split())[:300], c.get("comment", "")))
        except (ValueError, AttributeError):
            pass
        text = CITATIONS.sub("", text)
    for pat in STRIP:
        text = pat.sub("", text)
    text = re.sub(r"<command-name>(.*?)</command-name>", r"[command \1]", text, flags=re.S)
    text = re.sub(r"</?command-args>", "", text).strip()
    if NOISE.match(text):
        return ""
    for quoted, comment in quotes:
        text += f'\n  > quoting the agent: "{quoted}"' + (f"\n  > user's comment: {comment}" if comment else "")
    return text.strip()


def messages(path):
    """Yield (timestamp, kind, text, n_images); kind is 'title' or 'user'."""
    if agent_of(path) == "antigravity":
        title = ag_titles().get(ag_id(path))
        if title:
            yield None, "title", title, 0
        for ts, text, imgs in ag_inputs(path):
            yield ts, "user", text, len(imgs)
        return
    codex = agent_of(path) == "codex"
    for line in open(path, encoding="utf-8", errors="replace"):
        try:
            o = json.loads(line)
        except ValueError:
            continue
        if codex:
            p = o.get("payload") if isinstance(o.get("payload"), dict) else {}
            if o.get("type") != "response_item" or p.get("type") != "message" or p.get("role") != "user":
                continue
            blocks = p.get("content") or []
            text = "\n".join(b.get("text", "") for b in blocks if b.get("type") == "input_text")
            imgs = sum(1 for b in blocks if b.get("type") == "input_image")
            if text.lstrip().startswith(CODEX_SKIP) and not imgs:
                continue
            yield o.get("timestamp"), "user", text, imgs
            continue
        if o.get("type") == "custom-title":
            yield o.get("timestamp"), "title", o.get("customTitle") or o.get("title") or "", 0
        elif o.get("type") == "user" and not (o.get("isMeta") or o.get("isCompactSummary")):
            c = (o.get("message") or {}).get("content")
            if isinstance(c, str):
                yield o.get("timestamp"), "user", c, 0
            elif isinstance(c, list) and not any(b.get("type") == "tool_result" for b in c):
                yield (o.get("timestamp"), "user", "\n".join(b.get("text", "") for b in c if b.get("type") == "text"),
                       sum(1 for b in c if b.get("type") == "image"))


def b64image(b):
    """(mime, bytes) from a Claude, Codex or data-URL image block, else None."""
    src = b.get("source") or {}
    if b.get("type") == "image" and src.get("type") == "base64":
        return src.get("media_type", "image/png"), base64.b64decode(src.get("data", ""))
    m = re.match(r"data:([^;]+);base64,(.*)", b.get("image_url", "") or "", re.S)
    if b.get("type") == "input_image" and m:
        return m.group(1), base64.b64decode(m.group(2))
    return None


def file_image(uri):
    p = re.sub(r"^file:///?", "", uri or "")
    p = os.path.normpath(p.replace("%20", " "))
    try:
        with open(p, "rb") as fh:
            return IMAGE_EXT.get(os.path.splitext(p)[1].lower(), "image/png"), fh.read()
    except OSError:
        return None


def entries(path):
    """Yield every conversation item: (ts, kind, label, text, [(mime, bytes)]).
    kind: user, assistant, thinking, tool-call, tool-output, summary, error. System prompts and the
    harness's bookkeeping (token counts, settings, queue state) are not conversation and are skipped."""
    agent = agent_of(path)
    for line in open(path, encoding="utf-8", errors="replace"):
        try:
            o = json.loads(line)
        except ValueError:
            continue
        ts = o.get("timestamp") or o.get("created_at")
        if agent == "antigravity":
            t = o.get("type")
            imgs = [x for x in (file_image(m.get("uri")) for m in o.get("media") or []) if x]
            if t == "USER_INPUT":
                yield ts, "user", "", o.get("content") or "", imgs
            elif t == "PLANNER_RESPONSE":
                if o.get("thinking"):
                    yield ts, "thinking", "", o["thinking"], []
                if o.get("content"):
                    yield ts, "assistant", "", o["content"], []
                for c in o.get("tool_calls") or []:
                    yield ts, "tool-call", c.get("name", ""), json.dumps(c.get("args"), ensure_ascii=False, indent=1), []
            elif t == "GENERIC":
                yield ts, "tool-output", "", o.get("content") or "", imgs
            elif t in ("ERROR_MESSAGE", "SYSTEM_MESSAGE"):
                yield ts, "error" if t == "ERROR_MESSAGE" else "summary", t.lower(), o.get("content") or "", []
            continue
        if agent == "codex":
            p = o.get("payload") if isinstance(o.get("payload"), dict) else {}
            if o.get("type") != "response_item":
                continue
            t = p.get("type")
            if t == "message" and p.get("role") in ("user", "assistant"):
                blocks = p.get("content") or []
                text = "\n".join(b.get("text", "") for b in blocks if "text" in b)
                yield ts, p["role"], "", text, [x for x in map(b64image, blocks) if x]
            elif t == "reasoning":
                text = "\n".join(s.get("text", "") for s in p.get("summary") or [])
                if text:
                    yield ts, "thinking", "", text, []
            elif t in ("function_call", "custom_tool_call"):
                yield ts, "tool-call", p.get("name", ""), p.get("arguments") or p.get("input") or "", []
            elif t in ("function_call_output", "custom_tool_call_output"):
                out = p.get("output")
                if isinstance(out, list):
                    yield (ts, "tool-output", "", "\n".join(b.get("text", "") for b in out if "text" in b),
                           [x for x in map(b64image, out) if x])
                else:
                    yield ts, "tool-output", "", out if isinstance(out, str) else json.dumps(out, ensure_ascii=False), []
            continue
        if o.get("type") not in ("user", "assistant"):
            continue
        c = (o.get("message") or {}).get("content")
        if isinstance(c, str):
            kind = "summary" if o.get("isCompactSummary") else o["type"]
            yield ts, kind, "harness" if o.get("isMeta") else "", c, []
            continue
        texts, imgs = [], []
        for b in c or []:
            t = b.get("type")
            if t == "text":
                texts.append(b.get("text", ""))
            elif t == "image":
                x = b64image(b)
                if x:
                    imgs.append(x)
            elif t == "thinking" and b.get("thinking"):
                yield ts, "thinking", "", b["thinking"], []
            elif t == "tool_use":
                yield ts, "tool-call", b.get("name", ""), json.dumps(b.get("input"), ensure_ascii=False, indent=1), []
            elif t == "tool_result":
                r = b.get("content")
                if isinstance(r, list):
                    yield (ts, "tool-output", "error" if b.get("is_error") else "",
                           "\n".join(y.get("text", "") for y in r if y.get("type") == "text"),
                           [x for x in map(b64image, r) if x])
                else:
                    yield ts, "tool-output", "error" if b.get("is_error") else "", str(r or ""), []
        if texts or imgs:
            yield ts, o["type"], "harness" if o.get("isMeta") else "", "\n".join(texts), imgs


def compress(files):
    """Shrink agent screenshots to JPEG (max 1280 px wide, quality 70) with Windows' own System.Drawing.
    Returns {source: jpg}; files it cannot convert are kept as they are."""
    if not files or os.name != "nt":
        return {}
    q = lambda p: "'" + p.replace("'", "''") + "'"
    head = ("Add-Type -AssemblyName System.Drawing\n"
            "$enc=[Drawing.Imaging.ImageCodecInfo]::GetImageEncoders()|?{$_.MimeType -eq 'image/jpeg'}\n"
            "$ep=New-Object Drawing.Imaging.EncoderParameters 1\n"
            "$ep.Param[0]=New-Object Drawing.Imaging.EncoderParameter([Drawing.Imaging.Encoder]::Quality,[long]70)\n")
    body = ")){try{\n" \
           " $i=[Drawing.Image]::FromFile($f);$w=[Math]::Min(1280,$i.Width);$h=[int]($i.Height*$w/$i.Width)\n" \
           " $b=New-Object Drawing.Bitmap $w,$h;$g=[Drawing.Graphics]::FromImage($b);$g.Clear([Drawing.Color]::White)\n" \
           " $g.InterpolationMode='HighQualityBicubic';$g.DrawImage($i,0,0,$w,$h)\n" \
           " $o=[IO.Path]::ChangeExtension($f,'.jpg');$b.Save($o+'.tmp',$enc,$ep);$g.Dispose();$b.Dispose();$i.Dispose()\n" \
           " Remove-Item -LiteralPath $f;Move-Item -LiteralPath ($o+'.tmp') $o -Force\n" \
           " [Console]::Out.WriteLine('OK'+[char]9+[Uri]::EscapeDataString($f)+[char]9+[Uri]::EscapeDataString($o))\n" \
           "}catch{}}\n"
    done = {}
    for k in range(0, len(files), 40):
        ps = head + "foreach($f in @(" + ",".join(q(os.path.abspath(f)) for f in files[k:k + 40]) + body
        try:
            r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-EncodedCommand",
                                base64.b64encode(ps.encode("utf-16-le")).decode()],
                               capture_output=True, text=True, timeout=600)
        except (OSError, subprocess.SubprocessError):
            continue
        for line in r.stdout.splitlines():
            p = line.split("\t")
            if len(p) == 3 and p[0] == "OK":
                done[os.path.normcase(unquote(p[1]))] = unquote(p[2])
    return {f: done[os.path.normcase(os.path.abspath(f))] for f in files if os.path.normcase(os.path.abspath(f)) in done}


def fence(text):
    n = max([3] + [len(m) + 1 for m in re.findall(r"`{3,}", text)])
    return "`" * n


ARCHIVE_HEAD = "# Conversation archive"


def render(kind, text):
    return text if kind in ("user", "assistant", "summary") else f"{fence(text)}\n{text}\n{fence(text)}"


def covered(arc, items):
    """How many items, counted from the first, the archive holds verbatim and in order."""
    pos = 0
    for n, (_, kind, _, text, _) in enumerate(items, 1):
        body = f"\n\n{render(kind, text)}\n"
        i = arc.find(f"\n## #{n} · ", pos)
        while i >= 0 and not arc.startswith(body, arc.find("\n", i + 1)):
            i = arc.find(f"\n## #{n} · ", i + 1)
        if i < 0:
            return n - 1
        pos = arc.find("\n", i + 1) + len(body) - 1
    return len(items)


class Images:
    """Saves each image once: the user's into screenshots, the agent's own into conversations/images."""

    def __init__(self, record):
        self.shots, _, self.own = folders(record)
        self.user, self.agent, self.new = {}, {}, []
        for f in os.listdir(self.shots) if os.path.isdir(self.shots) else []:
            p = os.path.join(self.shots, f)
            if os.path.isfile(p):
                with open(p, "rb") as fh:
                    self.user[hashlib.sha1(fh.read()).hexdigest()] = p
        for f in os.listdir(self.own) if os.path.isdir(self.own) else []:
            self.agent[os.path.splitext(f)[0]] = os.path.join(self.own, f)

    def find(self, users, data):
        h = hashlib.sha1(data).hexdigest()
        return self.user.get(h) if users else self.agent.get(h[:12])

    def save(self, users, ts, mime, data):
        if self.find(users, data):
            return
        h = hashlib.sha1(data).hexdigest()
        ext = {"image/jpeg": ".jpg", "image/gif": ".gif", "image/webp": ".webp"}.get(mime, ".png")
        if users:
            when = re.sub(r"(\S+) (\d+):(\d+)", r"\1-\2\3", local_time(ts)).replace("?", "undated")
            p = self.user[h] = os.path.join(self.shots, f"{when}-{h[:8]}{ext}")
        else:
            p = self.agent[h[:12]] = os.path.join(self.own, h[:12] + ext)
            if ext != ".jpg":
                self.new.append(p)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as fh:
            fh.write(data)

    def shrink(self):
        done = compress(self.new)
        self.agent = {k: done.get(p, p) for k, p in self.agent.items()}


def archive(transcript, record):
    """Append every item not yet archived, then verify. Returns (archive path or None, complete?)."""
    agent, sid = agent_of(transcript), session_id(transcript)
    _, out, _ = folders(record)
    items = list(entries(transcript))
    if not items:
        print("Nothing to archive.")
        return None, False
    title = ""
    for _, kind, text, _ in messages(transcript):
        if kind == "title":
            title = text
    os.makedirs(out, exist_ok=True)
    parent = os.path.abspath(record)
    while not os.path.exists(os.path.join(parent, ".git")) and os.path.dirname(parent) != parent:
        parent = os.path.dirname(parent)
    guard = os.path.join(out, ".gitignore")
    if os.path.exists(os.path.join(parent, ".git")) and not os.path.exists(guard):
        with open(guard, "w") as fh:  # inside a git repository: archives must never be committed
            fh.write("*\n")
    # the id's tail: Codex ids start with the time, so two conversations can share their first characters
    name = f"-{agent}-{sid[-8:]}.md"
    day = next((t[:10] for t in (local_time(x[0]) for x in items) if t != "?"), "undated")
    dest = os.path.join(out, next((f for f in os.listdir(out) if f.endswith(name)), day + name))
    arc = ""
    if os.path.exists(dest):
        with open(dest, encoding="utf-8", errors="surrogatepass", newline="") as fh:
            arc = fh.read()
    done = covered(arc, items)
    images = Images(record)
    for ts, kind, label, _, imgs in items:
        for mime, data in imgs:
            images.save(kind == "user" and not label, ts, mime, data)
    images.shrink()
    new = []
    if not arc:
        new.append(f'{ARCHIVE_HEAD} — "{title or "(no title)"}" · {agent} · {sid}\n\n'
                   f"Transcript: {transcript}\n"
                   "Every message, reply, thinking note, tool call and tool output, verbatim and in order. "
                   "System prompts and harness bookkeeping are left out. Search it with grep; do not read it whole.\n")
    for n, (ts, kind, label, text, imgs) in enumerate(items[done:], done + 1):
        links = [os.path.relpath(images.find(kind == "user" and not label, data), out).replace(os.sep, "/") for _, data in imgs]
        new.append(f"\n## #{n} · {local_time(ts)} · {kind}" + (f" · {label}" if label else "") + f"\n\n{render(kind, text)}\n"
                   + "".join(f"\n![image]({x})" for x in links) + ("\n" if links else ""))
    with open(dest, "a", encoding="utf-8", errors="surrogatepass", newline="") as fh:
        fh.write("".join(new))
    # verify from disk: every item verbatim and in order, every image file present
    with open(dest, encoding="utf-8", errors="surrogatepass", newline="") as fh:
        held = covered(fh.read(), items)
    paths = {images.find(kind == "user" and not label, data) for _, kind, label, _, imgs in items for _, data in imgs}
    gone = [str(p) for p in paths if not p or not os.path.exists(p)]
    counts = {}
    for x in items:
        counts[x[1]] = counts.get(x[1], 0) + 1
    print(f"Archive: {dest}\nItems in transcript: {len(items)} ({', '.join(f'{k} {v}' for k, v in counts.items())}); "
          f"newly appended: {len(items) - done}; images: {len(paths)}")
    if held < len(items) or gone:
        print("NOT COMPLETE" + (f" — item #{held + 1} is missing or differs" if held < len(items) else "")
              + (" — missing image files: " + ", ".join(gone[:20]) if gone else ""))
        return dest, False
    print("Verified: every item is in the archive, in order, and every image file exists.")
    return dest, True


def cmd_archive(a):
    return 0 if archive(a.transcript, a.record)[1] else 2


def self_transcript():
    """Find the current conversation transcript via session id present in environment variables."""
    env_vals = set(os.environ.values())
    hits = [p for p in transcripts() if session_id(p) in env_vals]
    if len(hits) == 1:
        return hits[0]
    if len(hits) > 1:
        return max(hits, key=os.path.getmtime)
    return None


def cmd_handoff(a):
    """One-shot shift-out: resolve transcript, save new user images, archive & verify."""
    transcript = a.transcript
    if not transcript or a.self_mode:
        transcript = self_transcript()
        if not transcript:
            print("Could not detect current transcript from environment. Recent candidates:")
            for path in sorted(transcripts(), key=os.path.getmtime, reverse=True)[:3]:
                print(f"  {datetime.fromtimestamp(os.path.getmtime(path)):%Y-%m-%d %H:%M} | {agent_of(path)} | id {session_id(path)}")
            return 1
    else:
        transcript = find_transcript(transcript)
    since = utc(a.since) if a.since else ""
    images = Images(a.record)
    saved = []
    for ts, kind, label, _, imgs in entries(transcript):
        if kind == "user" and not label and (ts or "") >= since:
            for mime, data in imgs:
                existed = bool(images.find(True, data))
                images.save(True, ts, mime, data)
                if not existed:
                    saved.append(f"{local_time(ts)}  {images.find(True, data)}")
    if saved:
        print(f"New user screenshots ({len(saved)}):")
        for line in saved:
            print(f"  {line}")
    else:
        print("New user screenshots: 0")
    _, ok = archive(transcript, a.record)
    return 0 if ok else 2


def cmd_list(a):
    print(f"Store: {store() or '(none set)'}")
    files = sorted(transcripts(), key=os.path.getmtime, reverse=True)
    shown = 0
    for path in files:
        if shown >= a.limit:
            break
        title, first, hits = "", "", 0
        for _, kind, text, _ in messages(path):
            if kind == "title":
                title = text
                continue
            t = clean(text)
            first = first or " ".join(t.split())[:80]
            hits += bool(a.grep and a.grep.lower() in t.lower())
        if not first or (a.grep and not hits):
            continue
        shown += 1
        sid = session_id(path)
        mine = " | THIS CONVERSATION" if sid in os.environ.values() else ""
        print(f"{datetime.fromtimestamp(os.path.getmtime(path)):%Y-%m-%d %H:%M} | {agent_of(path)} | "
              f"{title or '(no title)'} | id {sid}{mine}\n    {path}\n    first message: {first}")
    return 0


def cleanup_days():
    """Claude Code deletes transcripts unused for this many days (30 unless set)."""
    try:
        with open(os.path.join(HOME, ".claude", "settings.json"), encoding="utf-8") as fh:
            return int(json.load(fh).get("cleanupPeriodDays", 30))
    except (OSError, ValueError, TypeError, AttributeError):
        return 30


def no_keys(text):
    """Titles and first messages get listed and stored: hide link parameters and two-step login links."""
    return re.sub(r"otpauth\S*|(?<=\?)[^\s?]*=\S*", "…", text)


def cmd_pending(a):
    root = store()
    if not root:
        sys.exit("No store set (HANDOFF_STORE).")
    skip_file = os.path.join(root, "SKIPPED.md")
    skipped = {}
    if os.path.exists(skip_file):
        with open(skip_file, encoding="utf-8") as fh:
            skipped = {m.group(1): int(m.group(2)) for m in re.finditer(r"^- (\S+) · (\d+) messages", fh.read(), re.M)}
    archives = {}
    for name in ("conversations", "对话"):
        for p in glob.glob(os.path.join(glob.escape(root), "*", name, "*.md")):
            m = re.search(r"-(claude|codex|antigravity)-(.{8})\.md$", os.path.basename(p))
            if m:
                archives[m.groups()] = p
    rows, days = [], cleanup_days()
    for path in transcripts():
        title, first, n = "", "", 0
        for _, kind, text, imgs in messages(path):
            if kind == "title":
                title = no_keys(text)
                continue
            t = " ".join(clean(text).split())
            first = first or no_keys(t)[:100]
            n += bool(t or imgs)
        if n:
            rows.append((os.path.getmtime(path), path, session_id(path), title or "(no title)", first or "(image only)", n))
    if a.skip:
        new = []
        for want in a.skip:
            hits = [r for r in rows if want in r[2]]
            if len(hits) != 1:
                sys.exit(f"{want}: matches {len(hits)} conversations, nothing saved.")
            new.append(f"- {hits[0][2]} · {hits[0][5]} messages · {hits[0][3]}\n")
        head = "" if os.path.exists(skip_file) else "# Conversations the user chose not to archive\n\n"
        with open(skip_file, "a", encoding="utf-8", newline="") as fh:
            fh.write(head + "".join(new))
        print(f"Skipped from now on: {len(new)} ({skip_file})")
        return 0
    shown = hidden = complete = 0
    short = []
    for mtime, path, sid, title, first, n in sorted(rows, reverse=True):
        agent, state = agent_of(path), "not archived"
        arc = archives.get((agent, sid[-8:]))
        if n <= skipped.get(sid, -1):
            hidden += 1
            continue
        if arc:
            items = list(entries(path))
            with open(arc, encoding="utf-8", errors="surrogatepass", newline="") as fh:
                left = len(items) - covered(fh.read(), items)
            if not left:
                complete += 1
                continue
            state = f"{left} new item(s) since archived in {os.path.dirname(os.path.dirname(arc))}"
        when = datetime.fromtimestamp(mtime)
        if n < 3 and not arc and sid not in os.environ.values():
            short.append(f"{when:%m-%d} | {agent} | {sid if agent == 'codex' else sid[:8]} | "
                         + (title if title != "(no title)" else first)[:60])
            continue
        shown += 1
        left = f" | deleted in {max(0, days - (datetime.now() - when).days)} days if unused" if agent == "claude" else ""
        mine = " | THIS CONVERSATION" if sid in os.environ.values() else ""
        print(f"{shown}. {when:%Y-%m-%d %H:%M} | {agent} | {title} | {n} user message(s) | {state}{left} | id {sid}{mine}\n"
              f"    first message: {first}")
    if short:
        print(f"\nOnly 1 or 2 user messages ({len(short)}):\n" + "\n".join(short))
    print(f"\n{shown + len(short)} listed; not shown: {complete} fully archived, {hidden} skipped earlier.")
    return 0


def cmd_quotes(a):
    since = utc(a.since) if a.since else ""
    for ts, kind, text, imgs in messages(a.transcript):
        if kind != "user" or (ts or "") < since:
            continue
        t = clean(text)
        if t or imgs:
            print(f"### {local_time(ts)}" + (f"  [{imgs} screenshot(s)]" if imgs else ""))
            print(t + "\n")
    return 0


def cmd_images(a):
    since = utc(a.since) if a.since else ""
    images = Images(a.record)
    for ts, kind, label, _, imgs in entries(a.transcript):
        if kind == "user" and not label and (ts or "") >= since:
            for mime, data in imgs:
                images.save(True, ts, mime, data)
                print(f"{local_time(ts)}  {images.find(True, data)}")
    return 0


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    pl = sub.add_parser("list")
    pl.add_argument("--grep")
    pl.add_argument("--limit", type=int, default=20)
    pp = sub.add_parser("pending")
    pp.add_argument("--skip", nargs="+", metavar="ID")
    pq = sub.add_parser("quotes")
    pq.add_argument("transcript")
    pq.add_argument("--since")
    pi = sub.add_parser("images")
    pi.add_argument("transcript")
    pi.add_argument("record")
    pi.add_argument("--since")
    ph = sub.add_parser("handoff")
    ph.add_argument("record")
    ph.add_argument("transcript", nargs="?")
    ph.add_argument("--self", dest="self_mode", action="store_true")
    ph.add_argument("--since")
    pa = sub.add_parser("archive")
    pa.add_argument("transcript")
    pa.add_argument("record")
    a = ap.parse_args()
    if a.cmd != "handoff" and getattr(a, "transcript", None):
        a.transcript = find_transcript(a.transcript)
    return {"list": cmd_list, "pending": cmd_pending, "quotes": cmd_quotes, "images": cmd_images,
            "handoff": cmd_handoff, "archive": cmd_archive}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
