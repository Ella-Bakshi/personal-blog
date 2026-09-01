"""
blog_engine.py — shared engine for The Dispatch.

Used by both new_post.py (the interactive maker) and build.py (the
auto-detection builder). Contains:

  - a SAFE mini-Markdown renderer (all raw HTML is escaped first, so a
    post can never inject scripts into the site)
  - front-matter parsing for posts/*.md
  - template filling (templates/*.html use {{PLACEHOLDER}} tokens)

No third-party dependencies. Python 3.8+.
"""

import html
import json
import re
from datetime import datetime, date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
POSTS_DIR = ROOT / "posts"
TEMPLATES_DIR = ROOT / "templates"
SITE_URL = "https://blog.anmolbakshi.com"
SITE_NAME = "The Dispatch"
AUTHOR = "Anmol Bakshi"

# ---------------------------------------------------------------- slugs

def slugify(title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return slug or "untitled"


# ---------------------------------------------------------------- front matter

def parse_front_matter(text: str) -> dict:
    """Parse a .md post: --- key: value --- block followed by markdown body."""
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


# ---------------------------------------------------------------- markdown (safe)

def _esc(text: str) -> str:
    return html.escape(text, quote=False)


def _attr(text: str) -> str:
    """Escape RAW text for a double-quoted attribute context — quotes MUST be
    escaped here (html.escape(quote=False) leaves `"` alive, which allowed an
    attribute breakout via alt text: ![x" onerror="...](url))."""
    return (text.replace("&", "&amp;").replace('"', "&quot;")
                .replace("<", "&lt;").replace(">", "&gt;")
                .replace("'", "&#39;"))


def _attr_escaped(text: str) -> str:
    """Attribute-escape text that has ALREADY been through _esc().

    _esc() is html.escape(quote=False): & < > are done, quotes are not. Running
    the full _attr() over that output double-escaped every ampersand, so an alt
    of "Cats & dogs" rendered literally as "Cats &amp; dogs". Only the quotes
    are still outstanding, so only the quotes get escaped.
    """
    return text.replace('"', "&quot;").replace("'", "&#39;")


def _safe_url(url: str) -> str:
    """Allow http(s), mailto and relative links only — kills javascript: etc.

    The negative lookahead must reject BOTH slashes and backslashes after the
    leading "/". A URL parser following the WHATWG spec treats "\\" as "/"
    inside a special-scheme URL, so "/\\evil.com" (and "/\\/evil.com") is a
    protocol-relative URL in every current browser:
        new URL("/\\evil.com", "https://blog.example.com")  ->  https://evil.com/
    The old (?!/) lookahead only blocked "//", so those forms passed the
    "relative links only" filter and silently navigated off-site.
    """
    url = url.strip()
    # A backslash or control character has no legitimate place in a URL we
    # emit; both are only ever used to confuse the parser boundary.
    if re.search(r"[\\\x00-\x1f\x7f]", url):
        return "#"
    if re.match(r"^(https?://|mailto:|/(?![/\\])|\./|\.\./|#)", url, re.I):
        return html.escape(url, quote=True)
    return "#"


# Sentinel used to hold code-span contents out of the later inline passes.
# \x00 is stripped from all input, so it cannot be spoofed by a post.
_CODE_OPEN, _CODE_CLOSE = "\x00c", "c\x00"


def _inline(text: str) -> str:
    """Inline formatting on already-escaped text.

    Code spans are extracted FIRST and reinserted LAST. Previously they were
    merely rewritten to <code>...</code> before the emphasis/image/link passes
    ran over the whole string, so `[x](y)` inside backticks became a live <a>
    and `![x](y)` became a real <img> — a code span could not display literal
    Markdown at all. On a blog whose posts quote payloads, that matters.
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

    # restore code spans verbatim
    def _pop(m):
        return "<code>%s</code>" % spans[int(m.group(1))]

    return re.sub(
        r"%s(\d+)%s" % (re.escape(_CODE_OPEN), re.escape(_CODE_CLOSE)), _pop, text
    )


def render_markdown(md: str) -> str:
    """Render the supported Markdown subset to safe HTML."""
    # Strip NULs so a post can never forge the code-span sentinel in _inline().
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
            out.append("<pre><code>%s</code></pre>" % html.escape("\n".join(buf)))
            continue

        # blank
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

        # paragraph (gather until blank line / block start)
        buf = [line]
        i += 1
        while i < len(lines) and lines[i].strip() and not re.match(
            r"^\s*(#{2,3}\s|```|>|[-*]\s|\d+[.)]\s|(-{3,}|\*{3,})\s*$)", lines[i]
        ):
            buf.append(lines[i])
            i += 1
        out.append("<p>%s</p>" % _inline(_esc(" ".join(x.strip() for x in buf))))

    return "\n".join(out)


# ---------------------------------------------------------------- helpers

def human_date(iso: str) -> str:
    try:
        d = datetime.strptime(iso, "%Y-%m-%d").date()
    except ValueError:
        return iso
    return d.strftime("%d %b %Y").upper()


def fill(template: str, mapping: dict) -> str:
    """Substitute {{TOKEN}} placeholders in ONE pass.

    The old loop replaced tokens sequentially, so a value substituted early
    could itself contain a later token and get expanded: a post title of
    "{{CONTENT}}" landed in TITLE_ATTR, and the subsequent CONTENT pass then
    injected the full rendered post body — raw HTML, unescaped quotes — into a
    double-quoted attribute. Substituted text must never be rescanned.
    Unknown tokens are left verbatim so a typo is visible instead of silent.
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
    # Normalise the filename into a slug instead of trusting it. The slug is
    # interpolated straight into href="posts/{slug}.html", og:url, the
    # prev/next links and feed.xml <link>/<guid> WITHOUT escaping, so a file
    # named `x" onmouseover="...().md` became an attribute breakout and a
    # malformed feed. slugify() is idempotent for well-formed names, so
    # existing posts keep their URLs.
    meta["slug"] = slugify(path.stem)
    if not meta["date"]:
        meta["date"] = date.today().isoformat()
    if not meta["excerpt"]:
        # fall back to first paragraph of the body
        first = meta["body"].strip().split("\n\n", 1)[0]
        meta["excerpt"] = re.sub(r"[#>*`\[\]]", "", first)[:180].strip()
    return meta
