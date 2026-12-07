"""A small Markdown renderer for the lesson files: headings, paragraphs, lists (one level of nesting),
tables, fenced code, rules, and inline code, bold, italics and links. Enough for these lessons; no more."""
import html
import re

INLINE = [
    (re.compile(r"\*\*(.+?)\*\*"), r"<strong>\1</strong>"),
    (re.compile(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])"), r"<em>\1</em>"),
    (re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)"), r'<a href="\2">\1</a>'),
]


def inline(text, link=None):
    parts = re.split(r"(`[^`]+`)", text)
    out = []
    for p in parts:
        if p.startswith("`") and p.endswith("`") and len(p) > 1:
            out.append(f"<code>{html.escape(p[1:-1])}</code>")
            continue
        p = html.escape(p, quote=False)
        for rx, rep in INLINE:
            p = rx.sub(rep, p)
        if link:
            p = re.sub(r'href="([^"]+)"', lambda m: f'href="{html.escape(link(m.group(1)))}"', p)
        out.append(p)
    return "".join(out)


def render(md, link=None):
    """Markdown to HTML. `link` rewrites link targets (lesson files become in-app routes)."""
    lines = md.split("\n")
    out, i = [], 0
    para = []

    def flush():
        if para:
            out.append(f"<p>{inline(' '.join(para), link)}</p>")
            para.clear()

    while i < len(lines):
        ln = lines[i]
        s = ln.strip()
        if s.startswith("```"):
            flush()
            lang = s[3:].strip()
            code = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code.append(lines[i]); i += 1
            out.append(f'<pre><code class="lang-{html.escape(lang)}">{html.escape(chr(10).join(code))}</code></pre>')
            i += 1
            continue
        if not s:
            flush(); i += 1; continue
        m = re.match(r"(#{1,4})\s+(.*)", s)
        if m:
            flush()
            n = len(m.group(1))
            out.append(f"<h{n}>{inline(m.group(2), link)}</h{n}>")
            i += 1; continue
        if s.startswith(">"):
            flush()
            quote = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                quote.append(lines[i].strip()[1:].strip()); i += 1
            out.append(f"<blockquote>{render(chr(10).join(quote), link)}</blockquote>")
            continue
        if re.fullmatch(r"-{3,}", s):
            flush(); out.append("<hr>"); i += 1; continue
        if s.startswith("|") and i + 1 < len(lines) and re.match(r"^\|[\s:|-]+\|$", lines[i + 1].strip()):
            flush()
            cells = lambda row: [c.strip() for c in row.strip().strip("|").split("|")]
            head = cells(s)
            i += 2
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(cells(lines[i])); i += 1
            th = "".join(f"<th>{inline(c, link)}</th>" for c in head)
            tb = "".join("<tr>" + "".join(f"<td>{inline(c, link)}</td>" for c in r) + "</tr>" for r in rows)
            out.append(f"<table><thead><tr>{th}</tr></thead><tbody>{tb}</tbody></table>")
            continue
        if re.match(r"^(\s*)([-*]|\d+\.)\s+", ln):
            flush()
            i = _list(lines, i, out, link)
            continue
        para.append(s)
        i += 1
    flush()
    return "\n".join(out)


def _list(lines, i, out, link):
    first = re.match(r"^(\s*)([-*]|\d+\.)\s+", lines[i])
    indent = len(first.group(1))
    tag = "ol" if first.group(2)[0].isdigit() else "ul"
    out.append(f"<{tag}>")
    item = None
    while i < len(lines):
        ln = lines[i]
        m = re.match(r"^(\s*)([-*]|\d+\.)\s+(.*)", ln)
        if m and len(m.group(1)) == indent:
            if item is not None:
                out.append(f"<li>{inline(' '.join(item), link)}" + "".join(item_children) + "</li>")
            item, item_children = [m.group(3)], []
            i += 1
        elif m and len(m.group(1)) > indent:
            sub = []
            i = _list(lines, i, sub, link)
            item_children.append("".join(sub))
        elif ln.strip() and ln.startswith(" " * (indent + 2)) and item is not None:
            item.append(ln.strip()); i += 1
        else:
            break
    if item is not None:
        out.append(f"<li>{inline(' '.join(item), link)}" + "".join(item_children) + "</li>")
    out.append(f"</{tag}>")
    return i
