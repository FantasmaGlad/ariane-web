"""Check a static site before it is published: only known tags, addresses and files pass."""

import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

POLICY = "default-src 'none'; style-src 'self'; base-uri 'none'; form-action 'none'"
ALLOWED = {
    "html": {"lang"}, "head": set(), "title": set(), "meta": {"charset", "name", "content", "http-equiv"},
    "link": {"rel", "href"}, "body": set(), "main": set(), "footer": set(), "h1": {"id"}, "h2": {"id"},
    "p": set(), "a": {"href"}, "ul": set(), "li": set(), "code": set(), "pre": set(),
}
ORIGINS = {"github.com": "/FantasmaGlad/", "fantasmaglad.github.io": "/"}
METAS = {"viewport": "width=device-width, initial-scale=1", "referrer": "no-referrer", "description": None}
PROLOGUE = ["html", "head", "meta charset", "meta http-equiv"]
CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
SUFFIXES = {".html", ".css"}
CSS_LOADS = re.compile(r"url|image|src|import|@|\\", re.IGNORECASE)


class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.problems = []
        self.targets = []
        self.anchors = set()
        self.policies = []
        self.seen = []
        self.prologue = []

    def handle_starttag(self, tag, attributes):
        self.seen.append(tag)
        names = [name for name, _ in attributes]
        if len(self.prologue) < len(PROLOGUE):
            self.prologue.append(f"meta {names[0]}" if tag == "meta" and names else tag)
        if tag not in ALLOWED:
            self.problems.append(f"tag <{tag}> is not allowed")
            return
        for name in names:
            if name not in ALLOWED[tag] or names.count(name) > 1:
                self.problems.append(f"attribute {name} of <{tag}> is not allowed")
        values = {name: value or "" for name, value in attributes}
        if "id" in values:
            self.anchors.add(values["id"])
        if "href" in values:
            self.targets.append(values["href"])
        if tag == "link" and values.get("rel") != "stylesheet":
            self.problems.append("a link loads something other than a style sheet")
        if tag == "link" and re.search(r"[:/?#]", values.get("href", "")):
            self.problems.append("a style sheet is not a file beside the page")
        if "name" in values and METAS.get(values["name"], "") not in (None, values.get("content")):
            self.problems.append(f"meta {values['name']} is unknown or changed")
        if tag == "html" and not values.get("lang"):
            self.problems.append("the page does not tell its language")
        if "http-equiv" in values:
            self.policies.append((values["http-equiv"].lower(), values.get("content")))

    def handle_data(self, data):
        if len(self.prologue) < len(PROLOGUE) and data.strip():
            self.prologue.append("text")

    def handle_endtag(self, tag):
        if len(self.prologue) < len(PROLOGUE):
            self.prologue.append(f"end of {tag}")

    def handle_comment(self, _):
        self.problems.append("a comment is not allowed")

    def unknown_decl(self, _):
        self.problems.append("a declaration is not allowed")

    def handle_pi(self, _):
        self.problems.append("an instruction is not allowed")


def read(path):
    text = path.read_text(encoding="utf-8")
    page = Page()
    page.feed(text)
    page.close()
    if CONTROL.search(text):
        page.problems.append("a control character is not allowed")
    if page.prologue != PROLOGUE:
        page.problems.append("the security policy does not come right after the character set")
    if page.policies != [("content-security-policy", POLICY)]:
        page.problems.append("the security policy is absent, changed or repeated")
    for tag in ("html", "title", "main", "h1"):
        if page.seen.count(tag) != 1:
            page.problems.append(f"one <{tag}> is expected")
    return page


def address_problem(target, path, site, page):
    if re.search(r"[\s\\]", target) or ".." in unquote(target):
        return f"unsafe address {target!r}"
    try:
        parts = urlsplit(target)
        port = parts.port
    except ValueError:
        return f"unsafe address {target!r}"
    if parts.scheme or parts.netloc:
        prefix = ORIGINS.get(parts.netloc)
        if parts.scheme != "https" or port or prefix is None or not parts.path.startswith(prefix):
            return f"address outside the project: {target}"
        return ""
    if not parts.path:
        return "" if parts.fragment in page.anchors else f"absent anchor {target}"
    if parts.fragment or parts.query:
        return f"an address to a file has nothing after its name: {target}"
    file = path.parent / parts.path
    if parts.path.startswith("/") or not file.is_file() or not file.resolve().is_relative_to(site.resolve()):
        return f"absent file {target}"
    return ""


def problems(site):
    if not (site / "index.html").is_file():
        return ["index.html is absent"]
    found = []
    for path in sorted(site.rglob("*")):
        name = path.relative_to(site)
        if path.is_symlink() or (path.is_file() and path.suffix not in SUFFIXES):
            found.append(f"{name}: this kind of file is not published")
        elif path.suffix == ".css" and CSS_LOADS.search(path.read_text(encoding="utf-8")):
            found.append(f"{name}: the style sheet loads or hides something")
        elif path.suffix == ".html":
            page = read(path)
            addresses = [address_problem(target, path, site, page) for target in page.targets]
            found += [f"{name}: {problem}" for problem in [*page.problems, *filter(None, addresses)]]
    return found


def main(arguments):
    if len(arguments) != 1:
        print("usage: check_site.py <folder>", file=sys.stderr)
        return 2
    found = problems(Path(arguments[0]))
    for problem in found:
        print(f"ERROR {problem}", file=sys.stderr)
    if not found:
        print(f"OK {arguments[0]}")
    return int(bool(found))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
