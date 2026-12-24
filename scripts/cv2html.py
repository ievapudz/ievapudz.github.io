#!/usr/bin/env python3
"""Turn a LaTeX CV (Rover Resume layout) into HTML for the website's CV section.

Usage:   python cv2html.py cv.tex index.html

Everything from the first \\section of cv.tex onwards is converted and
written into index.html between the lines
    <!-- CV:START -->   and   <!-- CV:END -->
The name, description and contact details above the markers are not touched.

Understood: \\section, \\subsection{Place \\hfill Location},
\\subsubsection{Role \\hfill Dates}, itemize, enumerate with \\item[year],
description, plain paragraphs, \\href, \\url, \\textbf, \\textit, \\emph,
accents such as \\v{z}, and -- or ---. Any other command is dropped but its
text is kept, and a warning names it.
Needs only Python 3.8 or later.
"""
import html
import re
import sys
import unicodedata
from pathlib import Path

START, END = "<!-- CV:START -->", "<!-- CV:END -->"

ACCENTS = {"'": "\u0301", "`": "\u0300", "^": "\u0302", '"': "\u0308",
           "~": "\u0303", "=": "\u0304", ".": "\u0307", "v": "\u030c",
           "u": "\u0306", "H": "\u030b", "c": "\u0327", "k": "\u0328"}
SYMBOLS = {"&": "&amp;", "%": "%", "$": "$", "#": "#", "_": "_",
           "{": "{", "}": "}", " ": " ", ",": "\u2009", "-": ""}
LETTERS = {"ss": "ß", "o": "ø", "O": "Ø", "l": "ł", "L": "Ł", "ae": "æ",
           "AE": "Æ", "aa": "å", "AA": "Å", "i": "ı", "LaTeX": "LaTeX",
           "TeX": "TeX", "textendash": "–", "textemdash": "—", "ldots": "…",
           "dots": "…", "textbar": "|", "newline": "<br>", "linebreak": "<br>",
           "hfill": " ", "quad": " ", "qquad": " "}
WRAPS = {"textbf": "b", "textit": "i", "emph": "i", "underline": "u",
         "texttt": "code"}
KEEP_TEXT = {"textsc", "textrm", "textsf", "textnormal", "mbox", "text",
             "textup", "textmd", "MakeUppercase", "uppercase"}
SILENT = {"bigskip", "medskip", "smallskip", "noindent", "centering", "par",
          "small", "footnotesize", "scriptsize", "tiny", "normalsize", "large",
          "Large", "LARGE", "huge", "Huge", "selectfont", "bfseries",
          "itshape", "mdseries", "normalfont", "clearpage", "newpage",
          "pagebreak", "vfill", "relax", "displaystyle"}
SKIP_ARGS = {"vspace": 1, "hspace": 1, "color": 1, "label": 1,
             "fontsize": 2, "phantom": 1}
warnings = set()


def read_group(s, i, open_="{", close="}"):
    """s[i] is the opening bracket. Return (inside, index after closing)."""
    depth, j = 0, i
    while j < len(s):
        ch = s[j]
        if ch == "\\":
            j += 2
            continue
        if ch == open_:
            depth += 1
        elif ch == close:
            depth -= 1
            if depth == 0:
                return s[i + 1:j], j + 1
        j += 1
    raise ValueError(f"unclosed {open_} in: {s[i:i + 60]}")


def args(s, i, n):
    """Read n {...} arguments starting at s[i], skipping spaces and [...]."""
    out = []
    while len(out) < n:
        while i < len(s) and s[i] in " \t\n":
            i += 1
        if i < len(s) and s[i] == "[" and not out:
            _, i = read_group(s, i, "[", "]")
            continue
        if i < len(s) and s[i] == "{":
            a, i = read_group(s, i)
            out.append(a)
        else:
            break
    return out, i


def inline(s):
    """Convert a piece of LaTeX text to HTML."""
    out, i = [], 0
    while i < len(s):
        ch = s[i]
        if ch == "\\":
            if s.startswith("\\\\", i):
                out.append("<br>")
                i += 2
                if i < len(s) and s[i] == "[":   # \\[1em]
                    _, i = read_group(s, i, "[", "]")
                continue
            m = re.match(r"[A-Za-z]+\*?", s[i + 1:])
            if not m:                            # \& \' \" etc.
                sym = s[i + 1:i + 2]
                i += 2
                if sym in ACCENTS:
                    i, base = accent_base(s, i)
                    out.append(unicodedata.normalize(
                        "NFC", inline(base) + ACCENTS[sym]))
                else:
                    out.append(SYMBOLS.get(sym, html.escape(sym)))
                continue
            name = m.group(0).rstrip("*")
            i += 1 + len(m.group(0))
            if name in ("v", "u", "H", "c", "k") and i < len(s) and s[i] in "{ ":
                i, base = accent_base(s, i)
                out.append(unicodedata.normalize(
                    "NFC", inline(base) + ACCENTS[name]))
            elif name in ("href", "url"):
                a, i = args(s, i, 2 if name == "href" else 1)
                url = a[0].replace("\\%", "%").replace("\\#", "#").replace("\\_", "_")
                text = inline(a[1]) if len(a) > 1 else html.escape(url)
                if "@" in url and "://" not in url and not url.startswith("mailto:"):
                    url = "mailto:" + url
                out.append(f'<a href="{html.escape(url)}">{text}</a>')
            elif name in WRAPS:
                a, i = args(s, i, 1)
                t = WRAPS[name]
                out.append(f"<{t}>{inline(a[0]) if a else ''}</{t}>")
            elif name in KEEP_TEXT:
                a, i = args(s, i, 1)
                out.append(inline(a[0]) if a else "")
            elif name == "textcolor":
                a, i = args(s, i, 2)
                out.append(inline(a[1]) if len(a) > 1 else "")
            elif name in LETTERS:
                out.append(LETTERS[name])
                if i < len(s) and s[i] == "{" and s[i + 1:i + 2] == "}":
                    i += 2
            elif name in SILENT:
                pass
            elif name in SKIP_ARGS:
                _, i = args(s, i, SKIP_ARGS[name])
            elif name.startswith("fa"):          # Font Awesome icons
                if i < len(s) and s[i] == "[":
                    _, i = read_group(s, i, "[", "]")
            else:
                warnings.add(name)
                a, i = args(s, i, 1)
                out.append(inline(a[0]) if a else "")
        elif ch in "{}":
            if ch == "{":
                inner, i = read_group(s, i)
                out.append(inline(inner))
            else:
                i += 1
        elif ch == "~":
            out.append("&nbsp;")
            i += 1
        elif ch == "$":
            i += 1
        elif s.startswith("---", i):
            out.append("—")
            i += 3
        elif s.startswith("--", i):
            out.append("–")
            i += 2
        elif s.startswith("``", i):
            out.append("“")
            i += 2
        elif s.startswith("''", i):
            out.append("”")
            i += 2
        else:
            out.append(html.escape(ch, quote=False))
            i += 1
    return re.sub(r"\s+", " ", "".join(out)).strip()


def accent_base(s, i):
    while i < len(s) and s[i] == " ":
        i += 1
    if i < len(s) and s[i] == "{":
        inner, i = read_group(s, i)
        return i, inner
    return i + 1, s[i:i + 1]


def strip_comments(text):
    return "\n".join(re.sub(r"(?<!\\)%.*", "", line) for line in text.splitlines())


def split_hfill(text):
    parts = re.split(r"\\hfill\b", text, maxsplit=1)
    left = inline(parts[0])
    right = inline(parts[1]) if len(parts) > 1 else ""
    return left, right


def command_line(line, name):
    """If line starts with \\name{...}, return the argument."""
    m = re.match(rf"\\{name}\*?\s*(?=\{{)", line)
    if not m:
        return None
    a, _ = read_group(line, m.end())
    return a


def convert(tex):
    body = strip_comments(tex)
    first = re.search(r"\\section\*?\s*\{", body)
    if not first:
        sys.exit("No \\section found in the CV, so nothing was changed.")
    body = body[first.start():]
    body = re.split(r"\\end\{document\}", body)[0]

    out = []
    envs = []          # open list environments
    item = None        # [label, [lines]] of the item being read
    para = []          # lines of a plain paragraph
    place = None       # (organisation, location) from the last \subsection
    place_used = True

    def emit(line):
        out.append("    " * (1 + len(envs)) + line)

    def flush_para():
        nonlocal para
        if para:
            text = re.sub(r"(<br>\s*)+$", "", inline(" ".join(para))).strip()
            if text:
                emit(f'<p class="pub">{text}</p>')
        para = []

    def flush_item():
        nonlocal item
        if item is None:
            return
        label, lines = item
        text = inline(" ".join(lines))
        kind = envs[-1] if envs else "itemize"
        if kind == "description":
            lab = inline(label) if label else ""
            emit(f"<b>{lab}:</b> {text}<br>" if lab else f"{text}<br>")
        elif kind == "enumerate" and label is not None:
            emit(f"<li>{inline(label)}. {text}</li>")
        else:
            emit(f"<li>{text}</li>")
        item = None

    def flush_place():
        nonlocal place_used
        if place and not place_used:
            emit(f"<h3>{place[0]}</h3>")
            if place[1]:
                emit(f'<p class="date">{place[1]}</p>')
        place_used = True

    for raw in body.splitlines():
        line = raw.strip()
        if not line:
            if not envs:
                flush_para()
            continue

        sec = command_line(line, "section")
        sub = command_line(line, "subsection")
        subsub = command_line(line, "subsubsection")
        begin = re.match(r"\\begin\{(\w+)\}(\[[^\]]*\])?", line)
        end = re.match(r"\\end\{(\w+)\}", line)
        it = re.match(r"\\item\s*(\[([^\]]*)\])?\s*(.*)", line)

        if sec is not None:
            flush_para(); flush_place()
            emit(f"<h2>{inline(sec)}</h2>")
            place = None
        elif sub is not None:
            flush_para(); flush_place()
            place, place_used = split_hfill(sub), False
        elif subsub is not None:
            flush_para()
            role, dates = split_hfill(subsub)
            dates = re.sub(r"\s+-\s+", " – ", dates)
            org, loc = place if place else ("", "")
            emit(f"<h3>{', '.join(x for x in (role, org) if x)}</h3>")
            date_line = ", ".join(x for x in (dates, loc) if x)
            if date_line:
                emit(f'<p class="date">{date_line}</p>')
            place_used = True
        elif begin and begin.group(1) in ("itemize", "enumerate", "description"):
            flush_para(); flush_place(); flush_item()
            emit("<p>" if begin.group(1) == "description" else "<ul>")
            envs.append(begin.group(1))
            rest = line[begin.end():].strip()
            if rest:
                para.append(rest)
        elif end and envs and end.group(1) == envs[-1]:
            flush_item()
            kind = envs.pop()
            if kind == "description" and out[-1].endswith("<br>"):
                out[-1] = out[-1][:-4]
            emit("</p>" if kind == "description" else "</ul>")
        elif it and envs:
            flush_item()
            item = [it.group(2), [it.group(3)]]
        elif item is not None:
            item[1].append(line)
        elif re.match(r"\\(begin|end)\{", line):
            pass                     # other environments: keep only their text
        else:
            para.append(line)

    flush_item(); flush_para(); flush_place()
    while envs:
        emit("</ul>" if envs.pop() != "description" else "</p>")
    return "\n".join(out)


def main():
    if len(sys.argv) != 3:
        sys.exit("Usage: python cv2html.py cv.tex index.html")
    tex = Path(sys.argv[1]).read_text(encoding="utf-8")
    page_path = Path(sys.argv[2])
    page = page_path.read_text(encoding="utf-8")
    if page.count(START) != 1 or page.count(END) != 1:
        sys.exit(f"{page_path} needs one {START} line and one {END} line.")

    cv = convert(tex)
    before, rest = page.split(START)
    _, after = rest.split(END)
    indent = re.search(r"([ \t]*)$", before).group(1)
    page_path.write_text(f"{before}{START}\n{cv}\n{indent}{END}{after}",
                         encoding="utf-8")

    print(f"Wrote the CV into {page_path} "
          f"({cv.count('<h2>')} sections, {cv.count('<h3>')} entries).")
    if warnings:
        print("Unknown LaTeX commands (their text was kept):",
              ", ".join("\\" + w for w in sorted(warnings)))


if __name__ == "__main__":
    main()
