"""The lesson files as data: phases, lessons, and each lesson's explain-back questions."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LESSONS_DIR = ROOT / "lessons"


def _questions(body):
    m = re.search(r"(?:\*\*Explain back\.\*\*|##+ Explain back[^\n]*\n)\s*(.*?)(?=\n\s*\n\*\*|\n\s*\n#|\Z)", body, re.S)
    if not m:
        return []
    text = m.group(1).strip()
    items = re.findall(r"^\s*\d+\.\s+(.*)$", text, re.M)
    return [q.strip() for q in items] or ([" ".join(text.split())] if text else [])


def load():
    """[{id, title, file, intro, lessons: [{id, title, body, questions}]}] in curriculum order."""
    phases = []
    for f in sorted(LESSONS_DIR.glob("*.md")):
        text = f.read_text()
        title = re.match(r"#\s+(.*)", text).group(1)
        short = re.sub(r"^\w+\s+", "", title)  # "00 Start" -> "Start" for a one-lesson file
        pid = f.stem.split("-")[0].lower()
        parts = re.split(r"^## (?=[A-Z]\d\d\b)", text, flags=re.M)
        intro = re.sub(r"^#\s+.*\n", "", parts[0]).strip().rstrip("-").strip()
        lessons = []
        if len(parts) == 1:  # a one-lesson file such as 00
            lessons.append({"id": pid, "title": short, "body": intro, "questions": _questions(intro)})
            intro = ""
        for p in parts[1:]:
            head, _, body = p.partition("\n")
            lid, _, ltitle = head.partition(" ")
            body = body.strip()
            body = re.sub(r"\n-{3,}\s*$", "", body).strip()
            lessons.append({"id": lid.lower(), "title": ltitle.strip(), "body": body, "questions": _questions(body)})
        phases.append({"id": pid, "title": title, "file": f.name, "intro": intro, "lessons": lessons})
    return phases
