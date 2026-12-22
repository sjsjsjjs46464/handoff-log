"""Extract the full text of documents so any agent can read them as plain text.

Usage:
    python extract_text.py FILE [FILE ...]

Prints the text of each file (nothing is written), headed by "===== FILE: <path> =====".
Unsupported or failed files print "SKIP <path> (<reason>)".

Supported with the standard library only: .docx (body, tables, comments, footnotes),
.pptx (slides and speaker notes), .xlsx (all sheets), .xmind, and plain-text formats.
.pdf needs the `pypdf` package; if it is missing the file is skipped with a message.
Images and diagrams are not converted; describe them in the digest instead.
"""
import argparse
import json
import os
import re
import sys
import zipfile
from xml.etree import ElementTree as ET

TEXT_EXT = {".txt", ".md", ".csv", ".json", ".xml", ".html", ".htm", ".yaml", ".yml", ".py", ".js", ".ts", ".css"}


def _xml(z, name):
    try:
        return ET.fromstring(z.read(name))
    except KeyError:
        return None


def _local(tag):
    return tag.rsplit("}", 1)[-1]


def _paragraphs(root):
    """Yield the text of each paragraph (w:p or a:p) under root, keeping tabs and breaks."""
    for el in root.iter():
        if _local(el.tag) != "p":
            continue
        parts = []
        for node in el.iter():
            name = _local(node.tag)
            if name == "t" and node.text:
                parts.append(node.text)
            elif name == "tab":
                parts.append("\t")
            elif name in ("br", "cr"):
                parts.append("\n")
        yield "".join(parts)


def docx(path):
    out = []
    with zipfile.ZipFile(path) as z:
        body = _xml(z, "word/document.xml")
        if body is not None:
            out.extend(_paragraphs(body))
        for part, title in (("word/footnotes.xml", "Footnotes"), ("word/endnotes.xml", "Endnotes")):
            root = _xml(z, part)
            if root is not None:
                notes = [p for p in _paragraphs(root) if p.strip()]
                if notes:
                    out += ["", f"===== {title} ====="] + notes
        comments = _xml(z, "word/comments.xml")
        if comments is not None:
            items = []
            for c in comments:
                if _local(c.tag) != "comment":
                    continue
                author = next((v for k, v in c.attrib.items() if _local(k) == "author"), "?")
                text = " ".join(p for p in _paragraphs(c) if p.strip())
                items.append(f"[{author}] {text}")
            if items:
                out += ["", "===== Comments ====="] + items
    return "\n".join(out)


def pptx(path):
    out = []
    with zipfile.ZipFile(path) as z:
        def num(name):
            m = re.search(r"(\d+)\.xml$", name)
            return int(m.group(1)) if m else 0
        slides = sorted((n for n in z.namelist() if re.match(r"ppt/slides/slide\d+\.xml$", n)), key=num)
        for name in slides:
            n = num(name)
            out.append(f"===== Slide {n} =====")
            slide = _xml(z, name)
            out += [p for p in _paragraphs(slide) if p.strip()]
            pics = sum(1 for el in slide.iter() if _local(el.tag) == "pic")
            if pics:
                out.append(f"[{pics} picture(s) on this slide — any text inside them is not extracted; open the original]")
            notes = _xml(z, f"ppt/notesSlides/notesSlide{n}.xml")
            if notes is not None:
                lines = [p for p in _paragraphs(notes) if p.strip() and not p.strip().isdigit()]
                if lines:
                    out.append("--- Notes ---")
                    out += lines
            out.append("")
    return "\n".join(out)


def xlsx(path):
    out = []
    with zipfile.ZipFile(path) as z:
        shared = []
        ss = _xml(z, "xl/sharedStrings.xml")
        if ss is not None:
            for si in ss:
                shared.append("".join(t.text or "" for t in si.iter() if _local(t.tag) == "t"))
        names = {}
        wb = _xml(z, "xl/workbook.xml")
        rels = _xml(z, "xl/_rels/workbook.xml.rels")
        if wb is not None and rels is not None:
            target = {r.get("Id"): r.get("Target") for r in rels}
            for s in wb.iter():
                if _local(s.tag) == "sheet":
                    rid = next((v for k, v in s.attrib.items() if _local(k) == "id"), None)
                    t = target.get(rid, "")
                    names["xl/" + t.lstrip("/").replace("xl/", "")] = s.get("name")
        for name in sorted(n for n in z.namelist() if re.match(r"xl/worksheets/sheet\d+\.xml$", n)):
            out.append(f"===== Sheet: {names.get(name, name)} =====")
            for row in _xml(z, name).iter():
                if _local(row.tag) != "row":
                    continue
                cells = []
                for c in row:
                    if _local(c.tag) != "c":
                        continue
                    v = next((x.text for x in c.iter() if _local(x.tag) in ("v", "t")), None)
                    if v is not None and c.get("t") == "s":
                        v = shared[int(v)] if v.isdigit() and int(v) < len(shared) else v
                    cells.append(f"{c.get('r')}={v}" if v not in (None, "") else "")
                line = "\t".join(x for x in cells if x)
                if line:
                    out.append(line)
            out.append("")
    return "\n".join(out)


def xmind(path):
    out = []

    def walk(topic, depth):
        title = (topic.get("title") or "").strip()
        out.append("  " * depth + "- " + title)
        notes = (((topic.get("notes") or {}).get("plain") or {}).get("content") or "").strip()
        if notes:
            out.append("  " * (depth + 1) + "> " + notes.replace("\n", " "))
        for label in topic.get("labels") or []:
            out.append("  " * (depth + 1) + "[label] " + label)
        children = topic.get("children") or {}
        for kind in ("attached", "detached", "summary"):
            for child in children.get(kind) or []:
                walk(child, depth + 1)

    with zipfile.ZipFile(path) as z:
        if "content.json" not in z.namelist():
            raise ValueError("old XMind format (no content.json)")
        for sheet in json.loads(z.read("content.json")):
            out.append(f"===== Sheet: {sheet.get('title', '')} =====")
            walk(sheet.get("rootTopic", {}), 0)
            out.append("")
    return "\n".join(out)


def pdf(path):
    try:
        from pypdf import PdfReader
    except ImportError:
        raise ValueError("needs pypdf (pip install pypdf), or read the PDF directly and write a digest")
    reader = PdfReader(path)
    out = []
    for i, page in enumerate(reader.pages, 1):
        out.append(f"===== Page {i} =====")
        out.append((page.extract_text() or "").strip())
        out.append("")
    return "\n".join(out)


def plain(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


HANDLERS = {".docx": docx, ".pptx": pptx, ".xlsx": xlsx, ".xmind": xmind, ".pdf": pdf}


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+")
    args = ap.parse_args()
    failed = 0
    for path in args.files:
        ext = os.path.splitext(path)[1].lower()
        handler = HANDLERS.get(ext) or (plain if ext in TEXT_EXT else None)
        if handler is None:
            print(f"SKIP {path} (unsupported type {ext or '?'}; open it yourself)")
            continue
        try:
            text = handler(path).strip()
        except Exception as e:  # noqa: BLE001 - report and continue with the next file
            print(f"SKIP {path} ({e})")
            failed += 1
            continue
        note = "  [almost no text: probably scanned or image-based; open the original]" if len(text) < 50 else ""
        print(f"===== FILE: {path} ====={note}\n{text}\n")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
