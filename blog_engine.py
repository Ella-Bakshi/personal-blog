"""
The bits build.py and new_post.py share: a small Markdown renderer, front matter, templates.

The renderer escapes all HTML first and only then adds its own tags. It's my blog and I still
don't trust the author.
"""

import html
import re
from datetime import datetime, date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
POSTS_DIR = ROOT / "posts"
TEMPLATES_DIR = ROOT / "templates"
SITE_URL = "https://blog.anmolbakshi.com"
SITE_NAME = "The Dispatch"
AUTHOR = "Anmol Bakshi"

# slugs

def slugify(title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return slug or "untitled"


# front matter

def parse_front_matter(text: str) -> dict:
    """Split a post into front matter and body."""
    meta = {"title": "Untitled", "date": "", "tags": [], "excerpt": ""}
    body = text
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n?(.*)$", text, re.S)
    if m:
        raw, body = m.group(1), m.group(2)
        for line in raw.splitlines():
            if ":" not in line:
                continue
            key, val = line.split(":", 1)
            key, val = key.strip().lower(), val.strip()
            if key == "tags":
                val = val.strip("[]")
                meta["tags"] = [t.strip() for t in val.split(",") if t.strip()]
            elif key in ("title", "date", "excerpt"):
                meta[key] = val.strip('"').strip("'")
    meta["body"] = body.strip("\n")
    return meta


# markdown

def _esc(text: str) -> str:
    return html.escape(text, quote=False)


def _attr(text: str) -> str:
    """Escape raw text for a "..." attribute.

    Quotes included. Without them, ![x" onerror="...](url) is an XSS in your own alt text.
    """
    return (text.replace("&", "&amp;").replace('"', "&quot;")
                .replace("<", "&lt;").replace(">", "&gt;")
                .replace("'", "&#39;"))


def _attr_escaped(text: str) -> str:
    """Escape quotes in text that already went through _esc().

    Only the quotes. Run the full _attr() again and "Cats & dogs" turns into "Cats &amp; dogs".
    """
    return text.replace('"', "&quot;").replace("'", "&#39;")


def _safe_url(url: str) -> str:
    """Allow http(s), mailto and relative links. Everything else, javascript: included, is dropped.

    The lookahead has to reject "\\" as well as "/". Browsers treat them the same, so "/\\evil.com"
    looks relative and goes to evil.com. Every "relative URLs only" filter misses this once.
    Mine did.
    """
    url = url.strip()
    # nobody puts a backslash or a control character in a URL by accident
    if re.search(r"[\\\x00-\x1f\x7f]", url):
        return "#"
    if re.match(r"^(https?://|mailto:|/(?![/\\])|\./|\.\./|#)", url, re.I):
        return html.escape(url, quote=True)
    return "#"


# Placeholder for code spans while the other formatting runs. NULs are stripped from the
# input, so a post can't fake one. Go on, try.
_CODE_OPEN, _CODE_CLOSE = "\x00c", "c\x00"


def _inline(text: str) -> str:
    """Bold, links, images and code spans, on text that is already escaped.

    Code spans come out first and go back in last, or a payload quoted in backticks
    becomes a real link. This blog is mostly payloads quoted in backticks.
    """
    spans: list = []

    def _stash(m):
        spans.append(m.group(1))
        return "%s%d%s" % (_CODE_OPEN, len(spans) - 1, _CODE_CLOSE)

    text = re.sub(r"`([^`]+)`", _stash, text)

    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<!\w)\*([^*\n]+)\*(?!\w)", r"<em>\1</em>", text)
    # images: ![alt](src)
    text = re.sub(
        r"!\[([^\]]*)\]\(([^)\s]+)\)",
        lambda m: '<img src="%s" alt="%s" loading="lazy">'
                  % (_safe_url(m.group(2)), _attr_escaped(m.group(1))),
        text,
    )
    # links: [text](url)
    text = re.sub(
        r"\[([^\]]+)\]\(([^)\s]+)\)",
        lambda m: '<a href="%s" rel="noopener noreferrer">%s</a>' % (_safe_url(m.group(2)), m.group(1)),
        text,
    )

    # put the code spans back
    def _pop(m):
        return "<code>%s</code>" % spans[int(m.group(1))]

    return re.sub(
        r"%s(\d+)%s" % (re.escape(_CODE_OPEN), re.escape(_CODE_CLOSE)), _pop, text
    )


def render_markdown(md: str) -> str:
    """Markdown in, safe HTML out."""
    # no NULs, see _inline()
    lines = md.replace("\r\n", "\n").replace("\x00", "").split("\n")
    out, i = [], 0
    while i < len(lines):
        line = lines[i]

        # fenced code block
        if line.strip().startswith("```"):
            i += 1
            buf = []
            while i < len(lines) and not lines[i].strip().startswith("```"):
                buf.append(lines[i])
                i += 1
            i += 1  # skip closing fence
            out.append("<pre tabindex=\"0\"><code>%s</code></pre>" % html.escape("\n".join(buf)))
            continue

        if not line.strip():
            i += 1
            continue

        # headings
        m = re.match(r"^(#{2,3})\s+(.*)$", line)
        if m:
            level = len(m.group(1))
            out.append("<h%d>%s</h%d>" % (level, _inline(_esc(m.group(2).strip())), level))
            i += 1
            continue

        # horizontal rule
        if re.match(r"^\s*(-{3,}|\*{3,})\s*$", line):
            out.append("<hr>")
            i += 1
            continue

        # blockquote (consecutive > lines)
        if line.strip().startswith(">"):
            buf = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                buf.append(lines[i].strip().lstrip(">").strip())
                i += 1
            out.append("<blockquote>%s</blockquote>" % _inline(_esc(" ".join(buf))))
            continue

        # pipe table (GitHub-style): header row, |---| separator, body rows
        if (line.strip().startswith("|") and i + 1 < len(lines)
                and re.match(r"^\s*\|?[\s:|-]+\|[\s:|-]*$", lines[i + 1])):
            header = [c.strip() for c in line.strip().strip("|").split("|")]
            i += 2  # skip header + separator
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            thead = ("<thead><tr>" + "".join("<th>%s</th>" % _inline(_esc(c)) for c in header)
                     + "</tr></thead>")
            tbody = ("<tbody>" + "".join(
                "<tr>" + "".join("<td>%s</td>" % _inline(_esc(c)) for c in r) + "</tr>"
                for r in rows) + "</tbody>")
            out.append("<table>%s%s</table>" % (thead, tbody))
            continue

        # unordered list
        if re.match(r"^\s*[-*]\s+", line):
            items = []
            while i < len(lines) and re.match(r"^\s*[-*]\s+", lines[i]):
                items.append(re.sub(r"^\s*[-*]\s+", "", lines[i]))
                i += 1
            out.append("<ul>" + "".join("<li>%s</li>" % _inline(_esc(x)) for x in items) + "</ul>")
            continue

        # ordered list
        if re.match(r"^\s*\d+[.)]\s+", line):
            items = []
            while i < len(lines) and re.match(r"^\s*\d+[.)]\s+", lines[i]):
                items.append(re.sub(r"^\s*\d+[.)]\s+", "", lines[i]))
                i += 1
            out.append("<ol>" + "".join("<li>%s</li>" % _inline(_esc(x)) for x in items) + "</ol>")
            continue

        # none of the above, so a paragraph
        buf = [line]
        i += 1
        while i < len(lines) and lines[i].strip() and not re.match(
            r"^\s*(#{2,3}\s|```|>|[-*]\s|\d+[.)]\s|(-{3,}|\*{3,})\s*$)", lines[i]
        ):
            buf.append(lines[i])
            i += 1
        out.append("<p>%s</p>" % _inline(_esc(" ".join(x.strip() for x in buf))))

    return "\n".join(out)


# helpers

def human_date(iso: str) -> str:
    try:
        d = datetime.strptime(iso, "%Y-%m-%d").date()
    except ValueError:
        return iso
    return d.strftime("%d %b %Y").upper()


def fill(template: str, mapping: dict) -> str:
    """Fill in {{TOKEN}}s, in one pass.

    One pass matters. Loop over the tokens and a post titled "{{CONTENT}}" pastes the whole post
    into an attribute. Template injection, in my own blog, by me. Unknown tokens are left
    alone so typos show up.
    """
    return re.sub(
        r"\{\{(\w+)\}\}",
        lambda m: str(mapping[m.group(1)]) if m.group(1) in mapping else m.group(0),
        template,
    )


def load_template(name: str) -> str:
    return (TEMPLATES_DIR / name).read_text(encoding="utf-8")


def post_files():
    return sorted(POSTS_DIR.glob("*.md"))


def read_post(path: Path) -> dict:
    meta = parse_front_matter(path.read_text(encoding="utf-8"))
    # The filename ends up unescaped in links, og:url and the feed, so slugify it here.
    # A file called `x" onmouseover="...().md` used to work. It was a fun afternoon.
    meta["slug"] = slugify(path.stem)
    if not meta["date"]:
        meta["date"] = date.today().isoformat()
    if not meta["excerpt"]:
        # no excerpt? steal the first paragraph
        first = meta["body"].strip().split("\n\n", 1)[0]
        meta["excerpt"] = re.sub(r"[#>*`\[\]]", "", first)[:180].strip()
    return meta
