#!/usr/bin/env python3
"""Site check for the Theramore Guard website.

Run from the repository root:

    python3 .github/scripts/site-check.py                   # every check except parity
    python3 .github/scripts/site-check.py --base origin/main  # also check memory parity

Python 3 standard library only. Prints one line per problem, grouped by check,
then a summary. Exits 1 if there is any ERROR; WARNINGs never fail the run.

Checks (AGENTS.md has the rules behind them):
  1. Header/footer sync and aria-current (the two bash checks from AGENTS.md)
  2. Local paths: src, href, data-full, srcset, CSS url(), manifest icons and
     page links resolve to a file with exact case
  3. Gallery memories and Home's archive cards: alt, lazy loading, thumbnail
     path and size, width/height, orphan thumbnails; big-file warnings
  4. CSP, other origins and outbound links: no inline scripts or styles, no
     on*= handlers, the one expected Content-Security-Policy on every page,
     nothing loaded from another origin (src, srcset, <link>, CSS url() and
     @import), and no-referrer attributes on every link to another site
  5. Links and ids: unique shareable slugs, data-slug in link form, internal
     #links resolve, legacy-links.js targets and HOME_IDS
  6. Memory parity with --base: no memory's shareable link disappears
  7. sitemap.xml, site.webmanifest, robots.txt and _config.yml (only one
     exclude list, covering CNAME and every Markdown file); warns about a
     top-level file or folder that isn't part of the site
  8. No email addresses in tracked files
  9. Raid schedule: the same on Home and /join/, its text agrees with its
     data attributes (days, times, time zone), every part raid-times.js
     needs is there, data-raids-start is a real date, data-raids-skip lists
     real raid dates on or after it, "Next raid" reads the nights and start
     time without JavaScript, and /join/'s short copy agrees with it;
     warns when a hand-written "Next raid" date has passed or its weekday
     doesn't match its date, when every skipped date has passed, and when
     a "No raid ..." note names only dates that have passed
 10. Reminders: the footer year
 11. Page head: canonical and og:url are the page's own address, and each
     page loads exactly its own scripts, in <head>, with defer where expected
 12. Raid progress: every raid on Home's WoW Forever card is on /join/ and the
     other way round (same name, and same difficulty if one is written), both
     counts match that raid's boss list on /join/ (bosses killed and total),
     and each boss says "Killed" or "Not yet"
A past data-raids-start is fine: raid-times.js only ever shows raids that
haven't ended, so it can't show a stale date.
"""

import argparse
import datetime
import difflib
import json
import os
import re
import struct
import subprocess
import sys
import time
import urllib.parse
import xml.etree.ElementTree as ET
from html.parser import HTMLParser

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SITE = "https://www.theramoreguard.com"
# The site's own domain. Only SITE itself is the pages' origin; the apex and
# http:// forms redirect to it, so a link to any of them is an internal link.
OWN_HOSTS = ("www.theramoreguard.com", "theramoreguard.com")
# The policy every page carries, word for word (AGENTS.md -> Content Security
# Policy). Changing it is deliberate: change all six pages, this string and
# AGENTS.md together.
EXPECTED_CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
                "font-src 'self'; connect-src 'self'; manifest-src 'self'; object-src 'none'; "
                "base-uri 'self'; form-action 'none'; upgrade-insecure-requests")

# Page file -> the address it's served at.
PAGES = {
    "index.html": "/",
    "about/index.html": "/about/",
    "join/index.html": "/join/",
    "classic/index.html": "/classic/",
    "forever/index.html": "/forever/",
    "404.html": "/404.html",
}
GALLERY_PAGES = ["classic/index.html", "forever/index.html"]
NOT_FOUND = "404.html"     # no aria-current, no scripts, not in the sitemap
SITEMAP_URLS = [SITE + url for rel, url in PAGES.items() if rel != NOT_FOUND]
# The raid schedule (<dl class="facts facts--row schedule">) is written out on
# both of these pages and must be the same on each.
SCHEDULE_PAGES = ["index.html", "join/index.html"]
SCHEDULE_SUMMARY_PAGE = "join/index.html"   # has the short copy, [data-schedule-summary]
# Top-level files and folders that are the site, besides the pages (PAGES) and
# their scripts (PAGE_SCRIPTS): AGENTS.md -> Shape. Anything else at the top of
# the repo that GitHub Pages would publish gets a WARNING in check 7.
SITE_TOP_LEVEL = {"assets", "style.css", "site.webmanifest", "robots.txt", "sitemap.xml"}
# Old one-page links that legacy-links.js sends to the same id on /about/
# ("/about/#" + id, lowercased first).
LEGACY_ABOUT_IDS = ("privacy", "accessibility")

THUMB_BOX = (800, 450)          # thumbnails just cover this box (AGENTS.md -> Gallery)
ORIGINAL_WARN = 3 * 1024 * 1024  # 3 MB
THUMB_WARN = 200 * 1024          # 200 KB

CHECKS = [
    ("sync", "1. Header/footer sync and aria-current"),
    ("paths", "2. Local paths (exact case)"),
    ("gallery", "3. Gallery memories and thumbnails"),
    ("csp", "4. CSP, other origins and outbound links"),
    ("links", "5. Shareable links, internal #links and old links"),
    ("parity", "6. Memory parity with the base branch"),
    ("meta", "7. sitemap.xml, site.webmanifest, robots.txt, _config.yml"),
    ("email", "8. No email addresses"),
    ("schedule", "9. Raid schedule"),
    ("reminders", "10. Reminders"),
    ("head", "11. Page head: canonical, og:url and scripts"),
    ("progress", "12. Raid progress"),
]


# ---------------------------------------------------------------------------
# Reporting

class Report:
    def __init__(self):
        self.items = {key: [] for key, _ in CHECKS}
        self.skipped = {}

    def add(self, check, level, where, message, details=()):
        self.items[check].append((level, where, message, list(details)))

    def error(self, check, where, message, details=()):
        self.add(check, "ERROR", where, message, details)

    def warn(self, check, where, message, details=()):
        self.add(check, "WARNING", where, message, details)

    def skip(self, check, why):
        self.skipped[check] = why

    def count(self, level):
        return sum(1 for items in self.items.values() for item in items if item[0] == level)

    def print(self, elapsed):
        annotate = os.environ.get("GITHUB_ACTIONS") == "true"
        for key, title in CHECKS:
            print(title)
            if key in self.skipped:
                print("   skipped: " + self.skipped[key])
            elif not self.items[key]:
                print("   ok")
            for level, where, message, details in self.items[key]:
                # Every printed line is built here, one line per message or
                # detail: line breaks inside them (from page attributes or
                # captions) are shown escaped, so nothing a page contains can
                # start a line the Actions runner reads as a "::" command.
                print("   {} {}: {}".format(level, one_line(where), one_line(message)))
                for extra in details:
                    print("        " + one_line(extra))
                if annotate:
                    annotation(level, where, message, details)
            print()
        errors, warnings = self.count("ERROR"), self.count("WARNING")
        print("Summary: {} error{}, {} warning{} ({:.2f}s)".format(
            errors, "" if errors == 1 else "s", warnings, "" if warnings == 1 else "s", elapsed))
        if errors:
            print("Failed: fix the ERRORs above. WARNINGs alone don't fail the check.")
        else:
            print("Passed." + (" Look at the WARNINGs above." if warnings else ""))


# Everything Python's str.splitlines() treats as a line break.
LINE_BREAKS = {c: "\\x{:02x}".format(c) if c < 0x100 else "\\u{:04x}".format(c)
               for c in (0x0B, 0x0C, 0x1C, 0x1D, 0x1E, 0x85, 0x2028, 0x2029)}
LINE_BREAKS.update({0x0A: "\\n", 0x0D: "\\r"})


def one_line(text):
    """text with every line break shown as an escape (\\n, \\r, ...)."""
    return str(text).translate(LINE_BREAKS)


def annotation(level, where, message, details=()):
    """GitHub Actions annotation, so problems show on the PR's changed files."""
    kind = "error" if level == "ERROR" else "warning"
    m = re.match(r"^([^:,\s]+?)(?::(\d+))?$", where)
    props = ""
    if m and os.path.exists(os.path.join(ROOT, m.group(1))):
        props = " file=" + m.group(1) + (",line=" + m.group(2) if m.group(2) else "")
    # Workflow-command escaping; the only real line breaks are between details.
    text = "%0A".join(one_line(part).replace("%", "%25") for part in [message] + list(details))
    print("::{}{}::{}".format(kind, props, text))


def at(path, line=None):
    return path if line is None else "{}:{}".format(path, line)


# ---------------------------------------------------------------------------
# Files and HTML

def read_text(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


def list_files():
    """Every file in the working tree, with its real on-disk case."""
    found = set()
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d != ".git"]
        for name in filenames:
            rel = os.path.relpath(os.path.join(dirpath, name), ROOT).replace(os.sep, "/")
            found.add(rel)
    return found


VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta",
        "source", "track", "wbr"}


class Node:
    def __init__(self, tag, attrs, line, parent):
        self.tag = tag
        self.attrs = attrs
        self.line = line
        self.end = None      # the line of its end tag, once that's read
        self.parent = parent
        self.children = []
        self.text = []

    def get(self, name, default=None):
        return self.attrs.get(name, default)

    def classes(self):
        return (self.attrs.get("class") or "").split()

    def has_class(self, name):
        return name in self.classes()

    def walk(self):
        for child in self.children:
            yield child
            yield from child.walk()

    def closest(self, pred):
        node = self.parent
        while node is not None:
            if pred(node):
                return node
            node = node.parent
        return None

    def content(self):
        return "".join(self.text)


class TreeBuilder(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("#document", {}, 1, None)
        self.stack = [self.root]

    def _node(self, tag, attrs):
        attr_map = {}
        for name, value in attrs:
            attr_map.setdefault(name.lower(), value if value is not None else "")
        node = Node(tag.lower(), attr_map, self.getpos()[0], self.stack[-1])
        node.attr_names = [name.lower() for name, _ in attrs]
        self.stack[-1].children.append(node)
        return node

    def handle_starttag(self, tag, attrs):
        node = self._node(tag, attrs)
        if node.tag not in VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self._node(tag, attrs)

    def handle_endtag(self, tag):
        tag = tag.lower()
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                self.stack[i].end = self.getpos()[0]
                del self.stack[i:]
                return

    def handle_data(self, data):
        self.stack[-1].text.append(data)


def parse_html(text):
    builder = TreeBuilder()
    builder.feed(text)
    builder.close()
    return builder.root


class Page:
    def __init__(self, rel, text):
        self.rel = rel
        self.url = PAGES.get(rel, "/" + rel)
        self.text = text
        self.lines = text.split("\n")
        self.dom = parse_html(text)
        self.nodes = list(self.dom.walk())

    def ids(self):
        return [(n.get("id"), n.line) for n in self.nodes if n.get("id")]


# ---------------------------------------------------------------------------
# Images

def image_size(path):
    """(kind, width, height) from a PNG or JPEG header, by content, not extension."""
    with open(path, "rb") as f:
        head = f.read(24)
        if head[:8] == b"\x89PNG\r\n\x1a\n" and len(head) >= 24:
            w, h = struct.unpack(">II", head[16:24])
            return "png", w, h
        if head[:2] != b"\xff\xd8":
            return None
        f.seek(2)
        while True:
            byte = f.read(1)
            if not byte:
                return None
            if byte != b"\xff":
                continue
            marker = f.read(1)
            while marker == b"\xff":
                marker = f.read(1)
            if not marker:
                return None
            m = marker[0]
            if m in (0xD8, 0x01) or 0xD0 <= m <= 0xD7:
                continue
            length_bytes = f.read(2)
            if len(length_bytes) < 2:
                return None
            length = struct.unpack(">H", length_bytes)[0]
            if m in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                data = f.read(5)
                h, w = struct.unpack(">HH", data[1:5])
                return "jpeg", w, h
            f.seek(length - 2, 1)


def cover_size(w, h):
    """Smallest size with the original's shape that covers 800x450; never upscaled."""
    scale = max(THUMB_BOX[0] / w, THUMB_BOX[1] / h)
    if scale >= 1:
        return w, h
    return round(w * scale), round(h * scale)


def mb(n):
    return "{:.1f} MB".format(n / 1024 / 1024)


def kb(n):
    return "{:.0f} KB".format(n / 1024)


# ---------------------------------------------------------------------------
# URLs

SCHEME = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")
CSS_URL = re.compile(r"url\(\s*(['\"]?)(.*?)\1\s*\)")
CSS_IMPORT = re.compile(r"@import\s+(['\"])(.*?)\1")   # @import "..." with no url()


def split_address(url):
    """urlsplit() of a full http(s) or //host address, or None for anything
    else. Browsers read a backslash in these as a slash."""
    url = (url or "").strip().replace("\\", "/")
    if url.startswith("//"):
        url = "https:" + url
    elif not SCHEME.match(url):
        return None
    try:
        parts = urllib.parse.urlsplit(url)
        parts.hostname
    except ValueError:
        return None
    return parts if parts.scheme.lower() in ("http", "https") else None


def url_kind(url):
    """How a URL written in a page relates to this site:
      "local"     a path, ?query or #fragment (no scheme, no host)
      "own"       a full address on the site's own domain: http or https,
                  www or apex, or //host
      "external"  an http(s) or //host address anywhere else
      "other"     any other scheme (mailto:, data:, javascript:)"""
    url = (url or "").strip()
    if not SCHEME.match(url) and not url.replace("\\", "/").startswith("//"):
        return "local"
    parts = split_address(url)
    if parts is None:
        return "other"
    return "own" if (parts.hostname or "").lower().rstrip(".") in OWN_HOSTS else "external"


def local_path(url, base_url):
    """The repo path a local URL points at, or None for external links,
    mailto:, data: and #fragments. Full addresses on the site's own domain
    count as local (https://www..., http://, the apex domain, //host)."""
    url = (url or "").strip()
    if not url or url.startswith("#"):
        return None
    kind = url_kind(url)
    if kind == "own":
        url = split_address(url).path or "/"
    elif kind != "local":
        return None
    path = url.split("#", 1)[0].split("?", 1)[0]
    if not path:
        return None
    full = urllib.parse.urljoin(base_url, path)
    rel = urllib.parse.unquote(full).lstrip("/")
    if rel == "" or rel.endswith("/"):
        rel += "index.html"
    return rel


BAD_PERCENT = re.compile(r"%(?![0-9A-Fa-f]{2})")


def percent_problem(url):
    """Why a local URL's %-escapes are broken, or None. lightbox.js decodes
    the filename with decodeURIComponent and no try/catch, so one bad escape
    throws and the viewer and shareable links stop working for the whole page."""
    url = (url or "").strip()
    advice = ("lightbox.js can't decode it, which breaks the viewer and shareable links on the whole page. "
              "Rename the file, or write a % in its name as %25")
    if BAD_PERCENT.search(url):
        return 'has a "%" not followed by two hex digits; ' + advice
    try:
        urllib.parse.unquote_to_bytes(url).decode("utf-8")
    except UnicodeDecodeError:
        return "decodes to bytes that aren't valid UTF-8; " + advice
    return None


def path_problems(url, base_url, files):
    """Problems with a URL that points into the repo: broken %-escapes, then
    a missing or wrong-case file. Empty for external links and #fragments."""
    target = local_path(url, base_url)
    if target is None:
        return []
    problems = []
    bad = percent_problem(url)
    if bad:
        problems.append(bad)
    missing = files.problem(target)
    if missing:
        problems.append(missing)
    return problems


def is_relative(url):
    url = (url or "").strip()
    return bool(url) and not url.startswith(("/", "#")) and not SCHEME.match(url)


def fragment(url):
    if "#" not in url:
        return None
    try:
        return urllib.parse.unquote(url.split("#", 1)[1], errors="strict")
    except UnicodeDecodeError:
        return url.split("#", 1)[1]


class Files:
    def __init__(self):
        self.all = list_files()
        self.lower = {}
        for rel in self.all:
            self.lower.setdefault(rel.lower(), rel)

    def exists(self, rel):
        return rel in self.all

    def problem(self, rel):
        """Why rel isn't a file, or None if it is (exact case)."""
        if rel in self.all:
            return None
        if rel.lower() in self.lower:
            return "wrong case: the file is " + self.lower[rel.lower()]
        if rel + "/index.html" in self.all:
            return "is a folder; link to it with a trailing slash (/" + rel + "/)"
        return "no such file"


# ---------------------------------------------------------------------------
# Shareable links (lightbox.js)

SLUG_FORM = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")   # what a filename's slug looks like


def full_src(img):
    return img.get("data-full") or img.get("src") or ""


def slug_for(img):
    """lightbox.js slugFor(): data-slug, else the original's filename."""
    if img.get("data-slug"):
        return img.get("data-slug").strip().lower()
    last = full_src(img).split("/")[-1]
    try:
        name = urllib.parse.unquote(last, errors="strict")
    except UnicodeDecodeError:
        name = last
    s = re.sub(r"\.[^.]+$", "", name).lower()
    s = re.sub(r"[\s_]+", "-", s)
    s = re.sub(r"[^a-z0-9-]", "", s)
    s = re.sub(r"-+", "-", s)
    s = re.sub(r"^-|-$", "", s)
    return s


def gallery_images(page):
    """Every '.memory img', in document order (what lightbox.js works on)."""
    return [n for n in page.nodes
            if n.tag == "img" and n.closest(lambda a: a.has_class("memory"))]


def gallery_js_ids(page):
    """Ids gallery.js adds before lightbox.js runs: a collapsed grid gets
    '<section id>-memories' if it has no id of its own."""
    ids = []
    for block in page.nodes:
        if not block.has_class("block"):
            continue
        grid = next((n for n in block.walk() if n.has_class("memories")), None)
        if grid is None or grid.get("id"):
            continue
        count = sum(1 for n in grid.walk() if n.has_class("memory"))
        if count > 4:
            ids.append((block.get("id") or "") + "-memories")
    return ids


def page_slugs(page, report=None):
    """slug -> img, applying lightbox.js's collision rule. Reports clashes."""
    taken = {i.lower() for i, _ in page.ids()} | {i.lower() for i in gallery_js_ids(page)}
    slugs = {}
    for img in gallery_images(page):
        slug = slug_for(img)
        if not slug or slug in taken:
            if report is not None:
                what = "an element id" if slug not in slugs else "another image (" + full_src(slugs[slug]) + ")"
                if not slug:
                    report.error("links", at(page.rel, img.line),
                                 'shareable link for {} is empty; give the <img> a data-slug'.format(full_src(img)))
                else:
                    report.error("links", at(page.rel, img.line),
                                 'shareable link "#{}" for {} is already used by {}; the image gets no link. '
                                 'Rename the file or give the <img> a unique data-slug'.format(slug, full_src(img), what))
            continue
        taken.add(slug)
        slugs[slug] = img
    return slugs


# ---------------------------------------------------------------------------
# 1. Header/footer sync and aria-current (ports of the AGENTS.md bash checks)

def sed_extract(lines):
    """sed -n '/class="skip-link"/p;/<header class="site-header">/,/<\\/header>/p;
    /<footer class="site-footer">/,/<\\/footer>/p' | sed 's/ aria-current="page"//'"""
    ranges = [('<header class="site-header">', "</header>"), ('<footer class="site-footer">', "</footer>")]
    active = [False] * len(ranges)
    out = []
    for number, line in enumerate(lines, 1):
        if 'class="skip-link"' in line:
            out.append((number, line))
        for k, (start, end) in enumerate(ranges):
            if not active[k]:
                if start in line:
                    active[k] = True
                    out.append((number, line))
            else:
                out.append((number, line))
                if end in line:
                    active[k] = False
    return [(n, line.replace(' aria-current="page"', "")) for n, line in out]


def sed_range(lines, start, end):
    out, active = [], False
    for line in lines:
        if not active:
            if start in line:
                active = True
                out.append(line)
        else:
            out.append(line)
            if end in line:
                active = False
    return out


def check_sync(pages, report):
    home = sed_extract(pages["index.html"].lines)
    for rel in PAGES:
        if rel == "index.html":
            continue
        other = sed_extract(pages[rel].lines)
        a = [line for _, line in home]
        b = [line for _, line in other]
        if a == b:
            continue
        shown = 0
        for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
            if tag == "equal":
                continue
            line = other[j1][0] if j1 < len(other) else (other[-1][0] if other else 1)
            home_line = home[i1][0] if i1 < len(home) else (home[-1][0] if home else 1)
            # Only spaces or indentation differ: show the lines with repr() so
            # a trailing space or a tab is visible.
            spaces_only = tag == "replace" and i2 - i1 == j2 - j1 and all(
                re.sub(r"\s", "", a[i1 + k]) == re.sub(r"\s", "", b[j1 + k]) for k in range(i2 - i1))
            show = repr if spaces_only else (lambda s: s.strip())
            detail = []
            for k in range(i1, min(i2, i1 + 2)):
                detail.append("index.html:{}: {}".format(home[k][0], show(home[k][1])))
            for k in range(j1, min(j2, j1 + 2)):
                detail.append("{}:{}: {}".format(rel, other[k][0], show(other[k][1])))
            report.error("sync", at(rel, line),
                         "skip link/header/footer differs from index.html (near index.html:{}){}; "
                         "they must be identical on every page except aria-current".format(
                             home_line, ": it differs only in spaces or indentation" if spaces_only else ""),
                         detail)
            shown += 1
            if shown == 3:
                break

    for rel, url in PAGES.items():
        if rel == NOT_FOUND:
            continue
        page = pages[rel]
        count = page.text.count("aria-current")
        where = [n for n, line in enumerate(page.lines, 1) if "aria-current" in line]
        nav = sed_range(page.lines, '<nav class="site-nav"', "</nav>")
        wanted = '<a href="{}" aria-current="page">'.format(url)
        if count != 1:
            report.error("sync", at(rel, where[0] if where else None),
                         'has {} aria-current attributes; it needs exactly one, on the nav link to {} '
                         '(lines: {})'.format(count, url, ", ".join(map(str, where)) or "none"))
        elif not any(wanted in line for line in nav):
            report.error("sync", at(rel, where[0]),
                         'aria-current="page" is not on the nav link to its own page; expected {}'.format(wanted))
    page = pages[NOT_FOUND]
    lines = [n for n, line in enumerate(page.lines, 1) if "aria-current" in line]
    if lines:
        report.error("sync", at(NOT_FOUND, lines[0]), "404.html must have no aria-current")


# ---------------------------------------------------------------------------
# 2. Local paths

URL_ATTRS = ("src", "href", "data-full", "poster")


def check_paths(pages, files, report):
    for rel, page in pages.items():
        for node in page.nodes:
            urls = []
            for name in URL_ATTRS:
                if node.get(name) is not None:
                    urls.append((name, node.get(name)))
            if node.get("srcset"):
                for part in node.get("srcset").split(","):
                    if part.strip():
                        urls.append(("srcset", part.strip().split()[0]))
            if node.tag == "meta" and url_kind(node.get("content")) == "own":
                urls.append(("content", node.get("content")))
            if node.get("data-memory-count") is not None:
                named = node.get("data-memory-count").split() or ["/classic/", "/forever/"]
                urls.extend(("data-memory-count", u) for u in named)
            for name, url in urls:
                if rel == "404.html" and is_relative(url):
                    report.error("paths", at(rel, node.line),
                                 '{}="{}" is relative; 404.html is served at any address, so use a path '
                                 'starting with /'.format(name, url))
                    continue
                for problem in path_problems(url, page.url, files):
                    report.error("paths", at(rel, node.line), '{}="{}": {}'.format(name, url, problem))

    css = read_text("style.css")
    for number, line in enumerate(css.split("\n"), 1):
        for m in CSS_URL.finditer(line):
            url = m.group(2)
            if url.startswith("data:"):
                continue
            for problem in path_problems(url, "/style.css", files):
                report.error("paths", at("style.css", number), "url({}): {}".format(url, problem))

    try:
        manifest = json.loads(read_text("site.webmanifest"))
    except (ValueError, OSError):
        return  # reported in check 7
    entries = [("start_url", manifest.get("start_url")), ("scope", manifest.get("scope"))]
    for icon in manifest.get("icons") or []:
        if isinstance(icon, dict):
            entries.append(("icons src", icon.get("src")))
    for name, url in entries:
        if not isinstance(url, str):
            continue
        for problem in path_problems(url, "/site.webmanifest", files):
            report.error("paths", "site.webmanifest", '{} "{}": {}'.format(name, url, problem))


# ---------------------------------------------------------------------------
# 3. Gallery memories and thumbnails

def expected_thumb(original):
    """assets/MoP/sha1.PNG -> assets/thumbs/MoP/sha1.jpg"""
    if not original.startswith("assets/") or original.startswith("assets/thumbs/"):
        return None
    stem = re.sub(r"\.[^./]+$", "", original[len("assets/"):])
    return "assets/thumbs/" + stem + ".jpg"


def check_image_attrs(rel, img, report):
    if not (img.get("alt") or "").strip():
        report.error("gallery", at(rel, img.line), "image {} has no alt text".format(img.get("src")))
    if img.get("loading") != "lazy" or img.get("decoding") != "async":
        report.error("gallery", at(rel, img.line),
                     'image {} needs loading="lazy" decoding="async"'.format(img.get("src")))


def check_thumb(rel, img, thumb, original, files, report, checked):
    """thumb and original are repo paths; both must exist. Checks the
    width/height attributes and the cover-800x450 rule."""
    where = at(rel, img.line)
    if not files.exists(thumb):
        return  # reported by the caller or check 2
    info = image_size(os.path.join(ROOT, thumb))
    if info is None or info[0] != "jpeg":
        report.error("gallery", where, "thumbnail {} is not a JPEG".format(thumb))
        return
    _, tw, th = info
    width, height = img.get("width"), img.get("height")
    if width != str(tw) or height != str(th):
        report.error("gallery", where,
                     'width="{}" height="{}" should be the thumbnail\'s real size, width="{}" height="{}" '
                     '({})'.format(width, height, tw, th, thumb))
    if original and files.exists(original):
        oinfo = image_size(os.path.join(ROOT, original))
        if oinfo is None:
            report.error("gallery", where, "original {} is not a PNG or JPEG".format(original))
        else:
            ew, eh = cover_size(oinfo[1], oinfo[2])
            if abs(tw - ew) > 1 or abs(th - eh) > 1:
                report.error("gallery", where,
                             "thumbnail {} is {}x{}; for a {}x{} original it should be {}x{} "
                             '(just covers 800x450, never upscaled: magick ... -resize "800x450^>", '
                             "README.md -> Adding a new memory)".format(
                                 thumb, tw, th, oinfo[1], oinfo[2], ew, eh))
        if original not in checked:
            checked.add(original)
            size = os.path.getsize(os.path.join(ROOT, original))
            if size > ORIGINAL_WARN:
                report.warn("gallery", where, "original {} is {} (over 3 MB); consider scaling it down "
                            "(at most 2560px wide)".format(original, mb(size)))
    if thumb not in checked:
        checked.add(thumb)
        size = os.path.getsize(os.path.join(ROOT, thumb))
        if size > THUMB_WARN:
            report.warn("gallery", where, "thumbnail {} is {} (over 200 KB)".format(thumb, kb(size)))


def check_gallery(pages, files, report):
    used_thumbs = set()
    checked = set()
    for rel in GALLERY_PAGES:
        page = pages[rel]
        for memory in [n for n in page.nodes if n.has_class("memory")]:
            where = at(rel, memory.line)
            if not memory.closest(lambda a: a.has_class("block")):
                report.error("gallery", where, "memory is outside a .block section, so it isn't counted")
            imgs = [n for n in memory.walk() if n.tag == "img"]
            if len(imgs) != 1:
                report.error("gallery", where, "memory has {} images; it needs exactly one".format(len(imgs)))
                continue
            img = imgs[0]
            check_image_attrs(rel, img, report)
            src = img.get("src") or ""
            src_path = local_path(src, page.url)
            if src_path:
                used_thumbs.add(src_path)
            data_full = img.get("data-full")
            if not data_full:
                # A bare <img>: its src is the original. If that original's
                # thumbnail is already there, it belongs to this memory.
                bare = files.lower.get(src_path.lower(), src_path) if src_path else None
                existing = files.lower.get((expected_thumb(bare) or "").lower()) if bare else None
                if existing:
                    used_thumbs.add(existing)
                    report.error("gallery", at(rel, img.line),
                                 "memory {} has no thumbnail, but its thumbnail {} exists: point the memory at it, "
                                 "with src=\"/{}\" and data-full=\"{}\" inside <a class=\"memory__link\" "
                                 "href=\"{}\"> (README.md -> Adding a new memory)".format(
                                     src, existing, urllib.parse.quote(existing), src, src))
                else:
                    report.error("gallery", at(rel, img.line),
                                 "memory {} has no thumbnail: every memory needs src=\"/assets/thumbs/...jpg\" "
                                 "and data-full=\"/assets/...\" (the original) inside <a class=\"memory__link\" "
                                 "href=\"ORIGINAL\"> (README.md -> Adding a new memory)".format(src))
                continue
            original = local_path(data_full, page.url)
            link = img.parent
            if link is None or link.tag != "a" or not link.has_class("memory__link"):
                report.error("gallery", at(rel, img.line),
                             'the <img> must sit in <a class="memory__link" href="{}">'.format(data_full))
            elif link.get("href") != data_full:
                report.error("gallery", at(rel, img.line),
                             'link href="{}" must equal data-full="{}"'.format(link.get("href"), data_full))
            if original is None:
                report.error("gallery", at(rel, img.line), 'data-full="{}" is not a local path'.format(data_full))
                continue
            # A missing or wrong-case data-full or src is reported by check 2;
            # go on from the real on-disk names so the advice here stays right.
            original = files.lower.get(original.lower(), original)
            thumb = expected_thumb(original)
            if thumb is None:
                report.error("gallery", at(rel, img.line),
                             'data-full="{}" must point at an original under /assets/ (not /assets/thumbs/)'.format(data_full))
                continue
            # This memory's own thumbnail is in use even if src is wrong
            # (missing, wrong depth, another memory's), so it's no orphan.
            real_thumb = files.lower.get(thumb.lower())
            if real_thumb:
                used_thumbs.add(real_thumb)
            if src_path is None or src_path.lower() != thumb.lower():
                report.error("gallery", at(rel, img.line),
                             'src="{}" should be the thumbnail /{} (same folder and name as the original, '
                             'under assets/thumbs/, ending in .jpg)'.format(src, urllib.parse.quote(thumb)))
                continue
            if real_thumb is None:
                continue  # missing thumbnail: check 2
            if files.exists(src_path) and real_thumb != thumb:
                report.error("gallery", at(rel, img.line),
                             "thumbnail {} should match the original's folder and name exactly, case included: "
                             "{}".format(real_thumb, thumb))
            check_thumb(rel, img, real_thumb, original if files.exists(original) else None,
                        files, report, checked)

    # Home's archive cards: thumbnails with no data-full; the original is the
    # file with the same folder and name in assets/.
    home = pages["index.html"]
    for card in [n for n in home.nodes if n.has_class("archive__card")]:
        imgs = [n for n in card.walk() if n.tag == "img"]
        if len(imgs) != 1:
            report.error("gallery", at("index.html", card.line),
                         "archive card has {} images; it needs exactly one".format(len(imgs)))
            continue
        img = imgs[0]
        check_image_attrs("index.html", img, report)
        src = img.get("src") or ""
        thumb = local_path(src, "/")
        if thumb:
            used_thumbs.add(thumb)
        if not thumb or not thumb.startswith("assets/thumbs/") or not thumb.endswith(".jpg"):
            report.error("gallery", at("index.html", img.line),
                         'archive card src="{}" should be a thumbnail in /assets/thumbs/'.format(src))
            continue
        if files.problem(thumb):
            continue  # reported by check 2
        stem = thumb[len("assets/thumbs/"):-len(".jpg")]
        originals = sorted(f for f in files.all
                           if f.startswith("assets/" + stem + ".") and "/" not in f[len("assets/" + stem + "."):])
        if len(originals) != 1:
            report.error("gallery", at("index.html", img.line),
                         "archive card thumbnail {} should match exactly one original assets/{}.*; found {}".format(
                             thumb, stem, ", ".join(originals) or "none"))
            check_thumb("index.html", img, thumb, None, files, report, checked)
            continue
        check_thumb("index.html", img, thumb, originals[0], files, report, checked)
        # The card's link should open this same image.
        frag = fragment(card.get("href") or "")
        fake = Node("img", {"data-full": "/" + originals[0]}, img.line, None)
        if frag is not None and frag.lower() != slug_for(fake):
            report.error("gallery", at("index.html", card.line),
                         'archive card links to "{}" but shows {}, whose link is #{}'.format(
                             card.get("href"), originals[0], slug_for(fake)))

    # Every page reference counts, not only gallery cards.
    for rel, page in pages.items():
        for node in page.nodes:
            for name in ("src", "href", "data-full"):
                target = local_path(node.get(name) or "", page.url)
                if target:
                    used_thumbs.add(target)
    # Case-insensitive: a wrong-case reference is check 2's problem, and the
    # thumbnail it points at is still in use.
    used_lower = {u.lower() for u in used_thumbs}
    for thumb in sorted(f for f in files.all if f.startswith("assets/thumbs/")):
        if thumb.lower() not in used_lower:
            report.error("gallery", thumb, "orphan thumbnail: no page uses it; delete it or add its memory")


# ---------------------------------------------------------------------------
# 4. CSP, other origins and outbound links

def loaded_urls(node):
    """(attribute, URL) for everything this element makes the browser load or
    connect to: src, poster, srcset, <object data> and every <link href>
    except the canonical address."""
    urls = [(name, node.get(name)) for name in ("src", "poster") if node.get(name)]
    for name in ("srcset", "imagesrcset"):
        for part in (node.get(name) or "").split(","):
            if part.strip():
                urls.append((name, part.strip().split()[0]))
    if node.tag == "link" and node.get("href") and "canonical" not in (node.get("rel") or "").lower().split():
        urls.append(("href", node.get("href")))
    if node.tag == "object" and node.get("data"):
        urls.append(("data", node.get("data")))
    return urls


def origin_problem(url):
    """Why a URL the site loads isn't allowed, or None. Everything a page
    loads is a file in this repo, written as a path (AGENTS.md -> Shape), so
    it is the page's own origin everywhere, the local preview included."""
    kind = url_kind(url)
    lowered = (url or "").strip().lower()
    if kind == "local" or lowered.startswith(("data:", "javascript:")):
        return None  # javascript: has its own error
    if kind == "own":
        return ("is a full address on the site's own domain; write it as a path starting with / "
                "(AGENTS.md -> Shape)")
    return ("doesn't come from this site. Everything a page loads has to: the Content Security Policy blocks "
            "the rest, and the Privacy section on /about/ promises it. Put the file in the repo and use a "
            "path starting with /")


def check_csp(pages, report):
    for rel, page in pages.items():
        for node in page.nodes:
            where = at(rel, node.line)
            if node.tag == "script":
                if not node.get("src"):
                    report.error("csp", where, "inline <script> without src; move the code into a .js file")
                elif node.content().strip():
                    report.error("csp", where, "<script src> with code inside; move the code into the .js file")
            if node.tag == "style":
                report.error("csp", where, "inline <style> block; move the rules into style.css")
            for name in getattr(node, "attr_names", []):
                if name == "style":
                    report.error("csp", where, '<{}> has a style="" attribute; use a class in style.css'.format(node.tag))
                elif name.startswith("on"):
                    report.error("csp", where, "<{}> has an {}= event handler; add the listener in a .js file".format(node.tag, name))
            for name in ("href", "src"):
                if (node.get(name) or "").strip().lower().startswith("javascript:"):
                    report.error("csp", where, '{}="javascript:..." is inline script'.format(name))
            # Nothing is loaded from another origin.
            for name, url in loaded_urls(node):
                problem = origin_problem(url)
                if problem:
                    report.error("csp", where, '<{}> {}="{}" {}'.format(node.tag, name, url, problem))
            # Links to other sites open in a new tab and send no referrer
            # (AGENTS.md -> Markup and accessibility; /about/#privacy promises it).
            if node.tag in ("a", "area") and url_kind(node.get("href")) == "external":
                rel_tokens = (node.get("rel") or "").lower().split()
                missing = []
                if (node.get("target") or "").lower() != "_blank":
                    missing.append('target="_blank"')
                if (node.get("referrerpolicy") or "").lower() != "no-referrer":
                    missing.append('referrerpolicy="no-referrer"')
                missing.extend('rel "{}"'.format(token) for token in ("noopener", "noreferrer")
                               if token not in rel_tokens)
                if missing:
                    report.error("csp", where,
                                 'the link to another site, href="{}", is missing {}; every outbound link has '
                                 'target="_blank" referrerpolicy="no-referrer" rel="noopener noreferrer", as the '
                                 'Privacy section on /about/ promises'.format(node.get("href"), ", ".join(missing)))
        metas = [n for n in page.nodes if n.tag == "meta"
                 and (n.get("http-equiv") or "").lower() == "content-security-policy"]
        if len(metas) != 1:
            report.error("csp", rel, "has {} Content-Security-Policy <meta> tags; it needs exactly one".format(len(metas)))
        elif metas[0].get("content") != EXPECTED_CSP:
            report.error("csp", at(rel, metas[0].line),
                         "the Content-Security-Policy isn't the site's policy, word for word. If the change is "
                         "meant, change all six pages, EXPECTED_CSP in site-check.py and AGENTS.md (Content "
                         "Security Policy) together",
                         ["expected: {}".format(EXPECTED_CSP), "found:    {}".format(metas[0].get("content"))])

    # style.css: url() and @import (check 2 resolves the local ones).
    for number, line in enumerate(read_text("style.css").split("\n"), 1):
        found = [("url({})", m.group(2)) for m in CSS_URL.finditer(line)]
        found += [('@import "{}"', m.group(2)) for m in CSS_IMPORT.finditer(line)]
        for shape, url in found:
            problem = origin_problem(url)
            if problem:
                report.error("csp", at("style.css", number), shape.format(url) + " " + problem)


# ---------------------------------------------------------------------------
# 5. Shareable links, internal #links and old links

def legacy_rules():
    js = read_text("legacy-links.js")
    m = re.search(r"HOME_IDS\s*=\s*\[(.*?)\]", js, re.S)
    home_ids = re.findall(r"\"([^\"]*)\"", m.group(1)) if m else None
    targets = sorted(set(re.findall(r"\"(/[A-Za-z0-9_-]+/)\"", js)))
    return js, home_ids, targets


def check_links(pages, files, report):
    slugs = {}
    for rel, page in pages.items():
        seen = {}
        for ident, line in page.ids():
            if ident in seen:
                report.error("links", at(rel, line), 'duplicate id="{}" (also on line {})'.format(ident, seen[ident]))
            else:
                seen[ident] = line
        # lightbox.js uses a data-slug as written (trimmed, lowercased), so
        # it has to be in link form already.
        for node in page.nodes:
            if "data-slug" in node.attrs and not SLUG_FORM.fullmatch(node.get("data-slug")):
                report.error("links", at(rel, node.line),
                             'data-slug="{}" isn\'t in link form: lowercase letters and digits, with single '
                             'hyphens between words (data-slug="garrosh-heroic")'.format(node.get("data-slug")))
    for rel in GALLERY_PAGES:
        slugs[rel] = page_slugs(pages[rel], report)

    # The same shareable link on both gallery pages.
    for slug in sorted(set(slugs[GALLERY_PAGES[0]]) & set(slugs[GALLERY_PAGES[1]])):
        img = slugs[GALLERY_PAGES[1]][slug]
        report.error("links", at(GALLERY_PAGES[1], img.line),
                     'shareable link "#{}" ({}) is also used on /classic/ by {}; give one a data-slug'.format(
                         slug, full_src(img), full_src(slugs[GALLERY_PAGES[0]][slug])))

    legacy_js, home_ids, targets = legacy_rules()
    home_ids = home_ids or []

    def found_on(rel, frag):
        page = pages[rel]
        if frag in {i for i, _ in page.ids()}:
            return True
        if rel in slugs and frag.lower() in slugs[rel]:
            return True
        if rel == "classic/index.html" and frag.lower() in {
                (b.get("id") or "").lower() for b in page.nodes if b.has_class("block")}:
            return True  # eras.js matches era links in any case
        return False

    def resolve(rel, frag):
        """Error text for a #fragment on page rel, or None if it lands."""
        if found_on(rel, frag):
            return None
        if rel == "index.html":
            # legacy-links.js sends unknown Home hashes on.
            low = frag.lower()
            if low in home_ids:
                return "no id on Home (it's in HOME_IDS, so the link stays on Home)"
            if low in ("about", "forever"):
                return None
            if low in LEGACY_ABOUT_IDS:
                if found_on("about/index.html", low):
                    return None
                return "legacy-links.js sends it to /about/#{}, which doesn't exist".format(low)
            if found_on("classic/index.html", frag):
                return None
            return "no such id on Home, and legacy-links.js sends it to /classic/#{}, which doesn't exist either".format(frag)
        return "no such id or shareable link on {}".format(PAGES[rel])

    for rel, page in pages.items():
        for node in page.nodes:
            href = node.get("href")
            if node.tag != "a" or not href or "#" not in href:
                continue
            frag = fragment(href)
            if not frag:
                continue
            if href.startswith("#"):
                target = rel
            else:
                path = local_path(href, page.url)
                if path is None or path not in PAGES:
                    continue
                target = path
            problem = resolve(target, frag)
            if problem:
                report.error("links", at(rel, node.line), 'href="{}": {}'.format(href, problem))

    # legacy-links.js: its targets exist, and every Home id is in HOME_IDS.
    if not home_ids:
        report.error("links", "legacy-links.js", "couldn't find the HOME_IDS list")
    for url in targets:
        path = local_path(url, "/")
        problem = files.problem(path)
        if problem or path not in PAGES:
            report.error("links", "legacy-links.js", 'sends old links to "{}", which isn\'t a page ({})'.format(url, problem or "not one of the site's pages"))
    for url in ("/about/", "/forever/", "/classic/"):
        if url not in targets:
            report.error("links", "legacy-links.js", 'no longer sends old links to "{}"'.format(url))
    about_ids = {ident for ident, _ in pages["about/index.html"].ids()}
    about_rule = re.search(r"\"/about/#\"\s*\+", legacy_js)
    for ident in LEGACY_ABOUT_IDS:
        if not about_rule or '"{}"'.format(ident) not in legacy_js:
            report.error("links", "legacy-links.js",
                         'no longer sends the old link /#{0} to "/about/#{0}"'.format(ident))
        if ident not in about_ids:
            report.error("links", "about/index.html",
                         'has no id="{0}", but legacy-links.js sends the old link /#{0} to /about/#{0}'.format(ident))
    page_ids = {}
    for ident, line in pages["index.html"].ids():
        page_ids.setdefault(ident.lower(), line)
    for ident, line in sorted(page_ids.items(), key=lambda x: x[1]):
        if ident not in home_ids:
            report.error("links", at("index.html", line),
                         'id="{}" is missing from HOME_IDS in legacy-links.js, so /#{} would be sent to '
                         '/classic/'.format(ident, ident))
    for ident in home_ids:
        if ident not in page_ids:
            report.warn("links", "legacy-links.js", 'HOME_IDS lists "{}", which is no longer an id on Home'.format(ident))


# ---------------------------------------------------------------------------
# 6. Memory parity

def git(*args):
    return subprocess.run(["git"] + list(args), cwd=ROOT, capture_output=True, encoding="utf-8", errors="replace")


def check_parity(pages, base, report):
    resolved = git("rev-parse", "--verify", "--quiet", base + "^{commit}")
    if resolved.returncode != 0:
        report.error("parity", "--base", "can't read git ref {}; fetch it first (CI checks out with fetch-depth: 0)".format(base))
        return
    now = set()
    for rel in GALLERY_PAGES:
        now |= {slug_for(img) for img in gallery_images(pages[rel])}
    for rel in GALLERY_PAGES:
        shown = git("show", "{}:{}".format(base, rel))
        if shown.returncode != 0:
            continue  # the page didn't exist at the base
        old = Page(rel, shown.stdout)
        for img in gallery_images(old):
            slug = slug_for(img)
            if slug and slug not in now:
                memory = img.closest(lambda a: a.has_class("memory"))
                caption = next((n.content().strip() for n in memory.walk() if n.tag == "p"), "") if memory else ""
                report.error("parity", "{} (at {}, line {})".format(rel, base, img.line),
                             'memory #{} ({}{}) is gone from both /classic/ and /forever/, so its link {}#{} '
                             'stops working.'.format(slug, full_src(img), ', "' + caption + '"' if caption else "",
                                                     SITE + PAGES[rel], slug),
                             ["Reviewer: confirm this removal (or rename) is on purpose before merging."])


# ---------------------------------------------------------------------------
# 7. sitemap.xml, site.webmanifest, robots.txt, _config.yml

def check_meta(files, report):
    try:
        tree = ET.fromstring(read_text("sitemap.xml").encode("utf-8"))
    except (ET.ParseError, OSError) as e:
        report.error("meta", "sitemap.xml", "doesn't parse as XML: {}".format(e))
        tree = None
    if tree is not None:
        ns = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
        if tree.tag != ns + "urlset":
            report.error("meta", "sitemap.xml", "root element should be <urlset> in the sitemaps.org namespace")
        locs = []
        for url in tree.findall(ns + "url"):
            loc = (url.findtext(ns + "loc") or "").strip()
            locs.append(loc)
            lastmod = url.findtext(ns + "lastmod")
            if lastmod is not None:
                try:
                    datetime.date.fromisoformat(lastmod.strip())
                except ValueError:
                    report.error("meta", "sitemap.xml", '<lastmod>{}</lastmod> for {} isn\'t a YYYY-MM-DD date'.format(lastmod, loc))
        for loc in locs:
            if loc not in SITEMAP_URLS:
                report.error("meta", "sitemap.xml", "lists {}, which isn't one of the site's pages ({})".format(loc, ", ".join(SITEMAP_URLS)))
            elif locs.count(loc) > 1:
                report.error("meta", "sitemap.xml", "lists {} more than once".format(loc))
        for url in SITEMAP_URLS:
            if url not in locs:
                report.error("meta", "sitemap.xml", "doesn't list {}".format(url))
    try:
        manifest = json.loads(read_text("site.webmanifest"))
        if not isinstance(manifest, dict):
            report.error("meta", "site.webmanifest", "should be a JSON object")
    except ValueError as e:
        report.error("meta", "site.webmanifest", "isn't valid JSON: {}".format(e))
    except OSError:
        report.error("meta", "site.webmanifest", "is missing")
    try:
        robots = read_text("robots.txt")
    except OSError:
        report.error("meta", "robots.txt", "is missing")
        robots = ""
    sitemaps = [m.group(1) for m in re.finditer(r"(?im)^\s*sitemap:\s*(\S+)", robots)]
    if SITE + "/sitemap.xml" not in sitemaps:
        report.error("meta", "robots.txt", "should have the line: Sitemap: {}/sitemap.xml".format(SITE))
    check_jekyll_config(files, report)


MARKDOWN_EXTS = (".md", ".markdown", ".mkd", ".mkdn", ".mkdown")


def check_jekyll_config(files, report):
    # _config.yml only keeps the docs out of GitHub Pages' Jekyll build (AGENTS.md -> Shape).
    # Its exclude list replaces Pages' default ["CNAME"], so CNAME is listed too.
    try:
        lines = read_text("_config.yml").split("\n")
    except OSError:
        report.error("meta", "_config.yml", "is missing; without it GitHub Pages publishes AGENTS.md and README.md")
        return
    exclude, in_list, keys = [], False, 0
    for number, line in enumerate(lines, 1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if line == "exclude:":
            keys += 1
            if keys > 1:
                report.error("meta", at("_config.yml", number),
                             "a second exclude: key; YAML keeps only the last one, so the list above it would "
                             "stop being excluded. Put every entry in one list")
            in_list = True
            continue
        item = re.fullmatch(r"\s+-\s+(\S+)", line)
        if in_list and item:
            exclude.append(item.group(1).strip("\"'"))
            continue
        report.error("meta", at("_config.yml", number),
                     "only comments and the exclude list belong here (no theme, plugins or other settings): {}".format(stripped))
    if "CNAME" not in exclude:
        report.error("meta", "_config.yml", "exclude should list CNAME (a custom exclude list replaces GitHub Pages' "
                                            "default, which excludes it)")
    for rel in sorted(files.all):
        if any(part.startswith(".") for part in rel.split("/")) or not rel.lower().endswith(MARKDOWN_EXTS):
            continue
        if not any(rel == e.rstrip("/") or rel.startswith(e.rstrip("/") + "/") for e in exclude):
            report.error("meta", rel, "this Markdown file would be published on the site; add it to exclude in _config.yml")

    # Anything else at the top of the repo that would be published and isn't
    # part of the site (NOTES.txt, docs/). Jekyll leaves out names starting
    # with a dot or an underscore, and whatever exclude lists.
    known = SITE_TOP_LEVEL | {rel.split("/")[0] for rel in PAGES}
    known |= {name for scripts in PAGE_SCRIPTS.values() for name, _ in scripts}
    left_out = {e.rstrip("/") for e in exclude}
    top = {}
    for rel in files.all:
        name = rel.split("/")[0]
        top[name] = top.get(name, False) or "/" in rel
    for name, folder in sorted(top.items()):
        if name in known or name in left_out or name.startswith((".", "_", "#", "~")):
            continue
        if not folder and name.lower().endswith(MARKDOWN_EXTS):
            continue  # the ERROR above
        report.warn("meta", name + ("/" if folder else ""),
                    "this {} at the top of the repo would be published at {}/{}{}, but it isn't one of the "
                    "site's files (AGENTS.md -> Shape). If it isn't part of the site, keep it out of the repo or "
                    "add it to exclude in _config.yml; if it is, add it to SITE_TOP_LEVEL in site-check.py".format(
                        "folder" if folder else "file", SITE, urllib.parse.quote(name), "/" if folder else ""))


# ---------------------------------------------------------------------------
# 8. No email addresses

EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.([A-Za-z]{2,})\b")
NOT_TLDS = {"png", "jpg", "jpeg", "gif", "svg", "webp", "avif", "ico", "css", "js", "html", "woff", "woff2"}


def tracked_files():
    listed = git("ls-files", "-z")
    if listed.returncode != 0:
        return sorted(list_files())
    return sorted(f for f in listed.stdout.split("\0") if f)


def served(rel):
    # GitHub Pages builds with Jekyll here (no .nojekyll), which skips dot paths.
    return not any(part.startswith(".") for part in rel.split("/"))


def check_email(report):
    for rel in tracked_files():
        path = os.path.join(ROOT, rel)
        if not os.path.isfile(path):
            continue
        with open(path, "rb") as f:
            data = f.read()
        if b"\0" in data[:8192]:
            continue  # binary
        text = data.decode("utf-8", errors="replace")
        for number, line in enumerate(text.split("\n"), 1):
            for m in EMAIL.finditer(line):
                if m.group(1).lower() in NOT_TLDS:
                    continue
                address = m.group(0)
                if "noreply" in address.lower() and not served(rel):
                    continue
                report.error("email", at(rel, number),
                             "email address {}; remove it{}".format(
                                 address, " (this file is published on the site)" if served(rel) else ""))


# ---------------------------------------------------------------------------
# 9. Raid schedule

SCHEDULE_MARKUP = '<dl class="facts facts--row schedule">'
DAY_NAMES = ("sun", "mon", "tue", "wed", "thu", "fri", "sat")
# data-zone -> the label written after the times. raid-times.js drops a slot
# whose zone the browser can't use, so a typo would silently lose "Your time".
# Add a zone and its label here when the schedule starts using one.
SCHEDULE_ZONES = {"America/New_York": "ET"}
# What raid-times.js reads off the schedule element: it needs at least one
# slot, exactly this "Your time" line and this "Next raid" value.
SCHEDULE_PARTS = {
    "schedule__local": '<dd class="facts__note schedule__local" hidden></dd>',
    "schedule__next": '<dd class="facts__value schedule__next">TBD</dd>',
}
# A date in data-raids-start or data-raids-skip, as raid-times.js reads it.
RAIDS_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")

MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")   # datetime.date.weekday() order
WEEKDAY_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
# "Wed, Dec 9", "Dec 9", "Wednesday, December 9th, 2026"
WRITTEN_DATE = re.compile(
    r"(?:\b(mon(?:day)?|tue(?:s(?:day)?)?|wed(?:nesday)?|thu(?:r(?:s(?:day)?)?)?|fri(?:day)?|sat(?:urday)?"
    r"|sun(?:day)?)\.?,?\s+)?"
    r"\b(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?"
    r"|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?\s+([0-9]{1,2})(?:st|nd|rd|th)?\b(?:,?\s+([0-9]{4})\b)?",
    re.I)


def schedule_lines(page, node):
    """[(line number, text without indentation)] for the schedule element,
    from the line of its start tag to the line of its end tag."""
    last = node.end or max([node.line] + [n.line for n in node.walk()])
    return [(number, page.lines[number - 1].strip()) for number in range(node.line, last + 1)]


def clock_minutes(value):
    """"21:00" -> 1260 minutes after midnight; "24:00" (midnight at the end of
    the day) -> 1440. None if it isn't a 24-hour HH:MM time."""
    m = re.fullmatch(r"([0-9]{1,2}):([0-9]{2})", value or "")
    if not m:
        return None
    total = int(m.group(1)) * 60 + int(m.group(2))
    return total if int(m.group(2)) < 60 and total <= 1440 else None


def clock(value, short=False):
    """"21:00" -> "9:00 PM" (short: "9 PM"); "24:00" is midnight, "12:00 AM"."""
    total = clock_minutes(value)
    if total is None:
        return None
    hour, minute = total // 60 % 24, "{:02d}".format(total % 60)
    text = str(hour % 12 or 12)
    if not (short and minute == "00"):
        text += ":" + minute
    return text + (" AM" if hour < 12 else " PM")


def squash(text):
    return " ".join(text.split())


def raids_date(value):
    """The date written "YYYY-MM-DD" (data-raids-start, an entry of
    data-raids-skip), or None if it isn't written exactly that way or isn't a
    real date. The form is checked first: date.fromisoformat also takes
    "20261209"."""
    if not RAIDS_DATE.fullmatch(value or ""):
        return None
    try:
        return datetime.date(int(value[:4]), int(value[5:7]), int(value[8:]))
    except ValueError:
        return None


def written_dates(text, today):
    """[(date, weekday)] for the calendar dates written in text ("Wed, Dec 9",
    "December 9, 2026"); weekday is the one written with the date, as
    datetime.date.weekday() counts them, or None.
    A date with no year is read as the one nearest to today, out of last
    year, this year and next year. So "Sat, Jan 2" seen in late December is
    next year's, and a "Dec 30" left in place is still last year's in
    January. The written weekday never picks the year: it is only compared
    with the date, so "Thu, Dec 9" in a year when Dec 9 is a Wednesday is
    reported instead of being read as some other year's Thursday."""
    found = []
    for m in WRITTEN_DATE.finditer(text):
        weekday, month, day, year = m.groups()
        month = MONTHS.index(month[:3].lower()) + 1
        dates = []
        for y in ([int(year)] if year else [today.year - 1, today.year, today.year + 1]):
            try:
                dates.append(datetime.date(y, month, int(day)))
            except ValueError:
                pass  # Feb 30, or Feb 29 in that year
        if dates:
            found.append((min(dates, key=lambda d: abs((d - today).days)),
                          WEEKDAYS.index(weekday[:3].lower()) if weekday else None))
    return found


def check_schedule(pages, today, report):
    # Each page has exactly one element with the class "schedule" (found by
    # the class, whatever its other classes and attributes), because
    # raid-times.js fills in the first one it finds.
    nodes = {}
    for rel in SCHEDULE_PAGES:
        found = [n for n in pages[rel].nodes if n.has_class("schedule")]
        if len(found) == 1:
            nodes[rel] = found[0]
        else:
            report.error("schedule", at(rel, found[1].line if found else None),
                         'has {} elements with the class "schedule"; it needs exactly one, the raid schedule '
                         "({}), because raid-times.js fills in the first one it finds".format(
                             len(found), SCHEDULE_MARKUP))

    # The same block on every page that has it, compared line by line without
    # the indentation, so the text and every data attribute (data-raids-start
    # on the <dl> too) have to match.
    first_rel = SCHEDULE_PAGES[0]
    blocks = {rel: schedule_lines(pages[rel], node) for rel, node in nodes.items()}
    first = blocks.get(first_rel)
    for rel in SCHEDULE_PAGES[1:]:
        other = blocks.get(rel)
        if not first or not other or [text for _, text in first] == [text for _, text in other]:
            continue
        for k in range(max(len(first), len(other))):
            a = first[k] if k < len(first) else None
            b = other[k] if k < len(other) else None
            if a is None or b is None or a[1] != b[1]:
                break
        report.error("schedule", at(rel, (b or other[-1])[0]),
                     "the raid schedule differs from {}'s; the two <dl>s must be the same (text and data "
                     "attributes), so change both together".format(first_rel),
                     ["{}:{}: {}".format(first_rel, a[0], a[1]) if a else "{}: the block ends here".format(first_rel),
                      "{}:{}: {}".format(rel, b[0], b[1]) if b else "{}: the block ends here".format(rel)])

    # Within a block, the text (what shows without JavaScript) has to agree
    # with the data attributes raid-times.js reads.
    summary_slots = None
    stale, wrong_day, old_skips, old_notes = [], [], [], []
    for rel in SCHEDULE_PAGES:
        if rel not in nodes:
            continue
        page, schedule = pages[rel], nodes[rel]
        inside = list(schedule.walk())
        # A note that says when there's no raid ("No raid Dec 24 or Dec 31",
        # a .facts__note that starts "No raid") is written by hand next to
        # data-raids-skip, and is out of date once its dates have passed.
        for node in inside:
            if node.has_class("facts__note") and squash(node.content()).lower().startswith("no raid"):
                dates = [date for date, _ in written_dates(squash(node.content()), today)]
                if dates and max(dates) < today:
                    old_notes.append((rel, node.line, squash(node.content()), max(dates)))
        # raid-times.js only looks inside the schedule element.
        for node in page.nodes:
            for name in ("schedule__slot",) + tuple(SCHEDULE_PARTS):
                if node.has_class(name) and not any(node is n for n in inside):
                    report.error("schedule", at(rel, node.line),
                                 "this .{} is outside the raid schedule (the <dl> on line {}), so raid-times.js "
                                 "never reads it; move it inside".format(name, schedule.line))
        slots = [n for n in inside if n.has_class("schedule__slot")]
        ranges = [n for n in inside if n.has_class("schedule__range")]

        parts = {}
        for name, markup in SCHEDULE_PARTS.items():
            found = [n for n in inside if n.has_class(name)]
            if len(found) == 1:
                parts[name] = found[0]
            else:
                report.error("schedule", at(rel, found[1].line if found else schedule.line),
                             "the raid schedule has {} .{} elements; it needs exactly one ({}), or raid-times.js "
                             "stops and shows no local times".format(len(found), name, markup))

        # data-raids-start, when it's there, is a real date written the one
        # way raid-times.js reads it. (A date it can't read leaves "Next raid"
        # as written, without a word; an impossible one rolls over into the
        # next month.)
        raids_start = schedule.get("data-raids-start")
        first_raid_day = raids_date(raids_start)
        if raids_start is not None and first_raid_day is None:
            report.error("schedule", at(rel, schedule.line),
                         'data-raids-start="{}" isn\'t a real date written YYYY-MM-DD (2026-12-09, for '
                         'example); raid-times.js would ignore it or show the wrong day. Fix it, or remove '
                         'the attribute until raids have a start date'.format(raids_start))

        # data-raids-skip, when it's there, lists the raids that won't happen
        # (holidays): dates in the same form with commas between them, each
        # one a raid night on or after data-raids-start. raid-times.js passes
        # over a raid that starts on a listed date and ignores the rest of the
        # list without a word, so a mistyped date would show the holiday's
        # raid as the next one. (It reads the list only with data-raids-start,
        # so one left in place without it is harmless.)
        raids_skip = schedule.get("data-raids-skip")
        if raids_skip is not None:
            raid_days = [d for d in ((s.get("data-day") or "").lower() for s in slots) if d in DAY_NAMES]
            entries = [entry.strip() for entry in raids_skip.split(",")]
            skipped = []
            for entry in entries:
                date = raids_date(entry)
                if date is None:
                    report.error("schedule", at(rel, schedule.line),
                                 'data-raids-skip="{}" has {}; raid-times.js would ignore it, so "Next raid" '
                                 'could show a raid that won\'t happen. Write real dates as YYYY-MM-DD with '
                                 'commas between them (data-raids-skip="2026-12-24,2026-12-31")'.format(
                                     raids_skip, '"{}", which isn\'t a real date written YYYY-MM-DD'.format(entry)
                                     if entry else "an empty entry (a stray comma, or no dates at all)"))
                    continue
                skipped.append(date)
                if raid_days and WEEKDAYS[date.weekday()] not in raid_days:
                    report.error("schedule", at(rel, schedule.line),
                                 'data-raids-skip has {}, a {}, but the raid nights are {}: there is no raid '
                                 'to skip on that date. Fix the date or take it out'.format(
                                     entry, WEEKDAY_NAMES[date.weekday()],
                                     ", ".join(d.capitalize() for d in raid_days)))
                if first_raid_day is not None and date < first_raid_day:
                    report.error("schedule", at(rel, schedule.line),
                                 'data-raids-skip has {}, which is before data-raids-start="{}": no raid shows '
                                 'before the start date, so there is nothing to skip. Fix the date or take it '
                                 'out'.format(entry, raids_start))
            if len(skipped) == len(entries) and max(skipped) < today:
                old_skips.append((rel, schedule.line, raids_skip, max(skipped)))

        # "Next raid": plain text only, because raid-times.js puts back the
        # text it found (as textContent).
        next_raid = parts.get("schedule__next")
        fallback = None   # with data-raids-start: the text to compare with the slots, below
        if next_raid is not None:
            written = squash(next_raid.content())
            if next_raid.children:
                report.error("schedule", at(rel, next_raid.line),
                             "\"Next raid\" (.schedule__next) has markup inside it (<{}>); keep it plain text, "
                             "because raid-times.js puts the text back without the tags. Detail goes in a "
                             "<dd class=\"facts__note\"> after it".format(next_raid.children[0].tag))
            elif not written:
                report.error("schedule", at(rel, next_raid.line),
                             '"Next raid" (.schedule__next) is empty; write the nights and start time ("Tue, Thu '
                             'and Sun, 9 PM ET") when data-raids-start is set, a one-off raid\'s date and time, '
                             'or TBD while raids have no start date')
            elif raids_start is None and written.upper() != "TBD":
                # A one-off raid written in by hand: its weekday has to be
                # that date's, and a reminder is due once the date has passed.
                dates = written_dates(written, today)
                for date, weekday in dates:
                    if weekday is not None and date.weekday() != weekday:
                        wrong_day.append((rel, next_raid.line, written, date, weekday))
                        break
                if dates and max(date for date, _ in dates) < today:
                    stale.append((rel, next_raid.line, written, max(date for date, _ in dates)))
            elif raids_start is not None:
                fallback = written

        if not slots:
            report.error("schedule", at(rel, schedule.line), "the raid schedule has no .schedule__slot")
            continue
        times = set()
        told = set()   # the nights usually share their times and zone: say each problem once
        for slot in slots:
            day = (slot.get("data-day") or "").lower()
            if day not in DAY_NAMES:
                report.error("schedule", at(rel, slot.line), 'data-day="{}" isn\'t one of {}'.format(
                    slot.get("data-day"), ", ".join(DAY_NAMES)))
            elif squash(slot.content()).lower()[:3] != day:
                report.error("schedule", at(rel, slot.line), 'the slot says "{}" but has data-day="{}"'.format(
                    squash(slot.content()), slot.get("data-day")))
            for name in ("data-start", "data-end"):
                if clock(slot.get(name)) is None:
                    report.error("schedule", at(rel, slot.line), '{}="{}" isn\'t a 24-hour HH:MM time'.format(
                        name, slot.get(name)))
            starts, ends = clock_minutes(slot.get("data-start")), clock_minutes(slot.get("data-end"))
            if starts is not None and ends is not None and ends <= starts and (starts, ends) not in told:
                # raid-times.js puts the end on the same calendar day as the start.
                told.add((starts, ends))
                report.error("schedule", at(rel, slot.line),
                             'data-end="{}" is not after data-start="{}"; midnight at the end of the night is '
                             '24:00, and a raid that runs past midnight needs a change to raid-times.js first '
                             '(AGENTS.md -> Raid schedule)'.format(slot.get("data-end"), slot.get("data-start")))
            zone = slot.get("data-zone")
            if not zone:
                report.error("schedule", at(rel, slot.line), "the slot has no data-zone")
            elif zone not in SCHEDULE_ZONES and zone not in told:
                told.add(zone)
                report.error("schedule", at(rel, slot.line),
                             'data-zone="{}" isn\'t a time zone this check knows ({}); raid-times.js drops a '
                             'slot whose zone the browser can\'t use. Fix the typo, or add the zone and its '
                             'label to SCHEDULE_ZONES in site-check.py'.format(
                                 zone, ", ".join('{} with the label "{}"'.format(z, label)
                                                 for z, label in SCHEDULE_ZONES.items())))
            times.add((slot.get("data-start"), slot.get("data-end"), zone))
        if len(times) != 1 or len(ranges) != 1:
            # Nights with different times need one range each; that layout has
            # no rule here yet, so say so instead of guessing.
            report.error("schedule", at(rel, slots[0].line),
                         "the slots have {} different time ranges and the block has {} .schedule__range; this "
                         "check knows one range shared by every slot, so update check_schedule with the "
                         "schedule".format(len(times), len(ranges)))
            continue
        start, end, zone = next(iter(times))
        if clock(start) is None or clock(end) is None or zone not in SCHEDULE_ZONES:
            continue
        label = SCHEDULE_ZONES[zone]
        shown = squash(ranges[0].content())
        wanted = "{} – {} {}".format(clock(start), clock(end), label)
        if shown != wanted:
            report.error("schedule", at(rel, ranges[0].line),
                         'the times read "{}", but the slots say data-start="{}" data-end="{}" data-zone="{}": '
                         'expected "{}"'.format(shown, start, end, zone, wanted))
            continue
        if rel == SCHEDULE_SUMMARY_PAGE:
            summary_slots = ([squash(s.content()) for s in slots], start, end, label)
        # With data-raids-start set, raid-times.js works out "Next raid", and
        # the text in the HTML is what shows without JavaScript: the nights in
        # slot order and the start time ("Tue, Thu and Sun, 9 PM ET").
        if fallback is not None:
            days = [squash(s.content()) for s in slots]
            nights = " and ".join(([", ".join(days[:-1])] if days[:-1] else []) + days[-1:])
            wanted = "{}, {} {}".format(nights, clock(start, short=True), label)
            if fallback != wanted:
                report.error("schedule", at(rel, next_raid.line),
                             '"Next raid" reads "{}" in the HTML, but the schedule\'s slots give "{}": with '
                             'data-raids-start set, that text is what shows without JavaScript, so it lists '
                             'the nights in order and the start time'.format(fallback, wanted))

    if wrong_day:
        rel, line, written, date, weekday = wrong_day[0]
        report.warn("schedule", at(rel, line),
                    '"Next raid" reads "{}", but {} is a {}, not a {}: fix the weekday or the date on both pages '
                    '(a date with no year is read as the one nearest to today, {}; if that raid is over, put '
                    'data-raids-start and the nights and start time back, or write "TBD" if the regular raids '
                    'aren\'t running)'.format(written, date.isoformat(), WEEKDAY_NAMES[date.weekday()],
                                                        WEEKDAY_NAMES[weekday], today.isoformat()),
                    ["{}:{}: {}".format(r, n, w) for r, n, w, _, _ in wrong_day])
    if stale:
        rel, line, written, date = stale[0]
        report.warn("schedule", at(rel, line),
                    '"Next raid" still reads "{}", and that date has passed ({}; today is {}, Eastern time): '
                    'if the regular raids are running, put data-raids-start and the nights and start time '
                    '("Tue, Thu and Sun, 9 PM ET") back; if they aren\'t, write "TBD". Remove its note too, on '
                    'both pages (README.md -> Editing the raid schedule)'.format(
                        written, date.isoformat(), today.isoformat()),
                    ["{}:{}: {}".format(r, n, w) for r, n, w, _ in stale])

    if old_skips:
        rel, line, raids_skip, latest = old_skips[0]
        report.warn("schedule", at(rel, line),
                    'every date in data-raids-skip="{}" has passed (the last was {}; today is {}, Eastern '
                    'time): take the old dates out on both pages, and the attribute with them if no raid '
                    'night off is coming up (README.md -> Editing the raid schedule)'.format(
                        raids_skip, latest.isoformat(), today.isoformat()),
                    ["{}:{}".format(r, n) for r, n, _, _ in old_skips])

    if old_notes:
        rel, line, written, latest = old_notes[0]
        report.warn("schedule", at(rel, line),
                    'the note "{}" names only dates that have passed (the last was {}; today is {}, Eastern '
                    'time; a date with no year is read as the one nearest to today): remove the note on both '
                    'pages, along with those dates in data-raids-skip (README.md -> Editing the raid '
                    'schedule)'.format(written, latest.isoformat(), today.isoformat()),
                    ["{}:{}: {}".format(r, n, w) for r, n, w, _ in old_notes])

    # The short copy of the schedule ("Tue · Thu · Sun, 9 PM – 12 AM ET.").
    page = pages[SCHEDULE_SUMMARY_PAGE]
    summaries = [n for n in page.nodes if "data-schedule-summary" in n.attrs]
    if len(summaries) != 1:
        report.error("schedule", SCHEDULE_SUMMARY_PAGE,
                     "has {} elements with data-schedule-summary; it needs exactly one, on the short copy of "
                     "the raid schedule".format(len(summaries)))
    elif summary_slots:
        days, start, end, label = summary_slots
        wanted = "{}, {} – {} {}.".format(" · ".join(days), clock(start, short=True), clock(end, short=True), label)
        shown = squash(summaries[0].content())
        if shown != wanted:
            report.error("schedule", at(SCHEDULE_SUMMARY_PAGE, summaries[0].line),
                         'the short schedule reads "{}", but the schedule\'s slots give "{}"'.format(shown, wanted))


# ---------------------------------------------------------------------------
# 10. Reminders

def eastern_today():
    """Today's date in US Eastern time."""
    try:
        from zoneinfo import ZoneInfo
        return datetime.datetime.now(ZoneInfo("America/New_York")).date()
    except Exception:
        pass
    # No time zone database (e.g. Windows without tzdata): the US rule since
    # 2007, DST from 2:00 on the second Sunday of March to 2:00 on the first
    # Sunday of November.
    now = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)

    def sunday(year, month, n):
        first = datetime.datetime(year, month, 1)
        return first + datetime.timedelta(days=(6 - first.weekday()) % 7 + 7 * (n - 1))

    start = sunday(now.year, 3, 2) + datetime.timedelta(hours=7)   # 2:00 EST
    end = sunday(now.year, 11, 1) + datetime.timedelta(hours=6)    # 2:00 EDT
    offset = -4 if start <= now < end else -5
    return (now + datetime.timedelta(hours=offset)).date()


def check_reminders(pages, today, report):
    # The footer's written year: script.js updates it, but 404.html has no
    # scripts and visitors without JavaScript see the HTML, so it's bumped by
    # hand each January.
    behind = []
    for rel, page in pages.items():
        for node in page.nodes:
            if node.has_class("year") and node.closest(lambda a: a.has_class("site-footer")):
                written = node.content().strip()
                if not written.isdigit() or int(written) < today.year:
                    behind.append((rel, node.line, written))
    if behind:
        rel, line, written = behind[0]
        report.warn("reminders", at(rel, line),
                    'the footer year ({}) is behind the current year ({}): bump the year in every footer '
                    '(<span class="year">{}</span>), since 404.html and visitors without JavaScript show the '
                    'written year'.format(written, today.year, today.year),
                    ["{}:{}: {}".format(r, n, w) for r, n, w in behind])


# ---------------------------------------------------------------------------
# 11. Page head: canonical, og:url and scripts

# The scripts each page loads, all in <head>, and whether each has defer
# (AGENTS.md -> Shape, "Scripts per page"). script.js and legacy-links.js run
# before the first paint, so they have no defer; every other script has it.
# A new script, or a script on another page, goes in here and in AGENTS.md.
PAGE_SCRIPTS = {
    "index.html": [("legacy-links.js", False), ("script.js", False), ("raid-times.js", True),
                   ("memory-count.js", True)],
    "about/index.html": [("script.js", False)],
    "join/index.html": [("script.js", False), ("raid-times.js", True)],
    "classic/index.html": [("script.js", False), ("gallery.js", True), ("eras.js", True), ("lightbox.js", True)],
    "forever/index.html": [("script.js", False), ("memory-count.js", True), ("gallery.js", True),
                           ("lightbox.js", True)],
    "404.html": [],
}
# Wherever these are on a page they load in this order: lightbox.js opens a
# linked image as soon as it runs, and gallery.js and eras.js have to be
# listening by then (AGENTS.md -> Gallery, "Load order").
SCRIPT_ORDER = ["gallery.js", "eras.js", "lightbox.js"]


def check_head(pages, report):
    for rel, page in pages.items():
        # The page's own address; 404.html's is /404.html (AGENTS.md -> Head
        # and metadata). lightbox.js builds "Copy link" from the canonical.
        address = SITE + PAGES[rel]
        canonical = [n for n in page.nodes
                     if n.tag == "link" and "canonical" in (n.get("rel") or "").lower().split()]
        og_url = [n for n in page.nodes if n.tag == "meta" and (n.get("property") or "").lower() == "og:url"]
        for found, attr, markup in ((canonical, "href", '<link rel="canonical" href="{}">'),
                                    (og_url, "content", '<meta property="og:url" content="{}">')):
            name = markup.split(" {}=".format(attr))[0] + ">"
            if len(found) != 1:
                report.error("head", at(rel, found[1].line if found else None),
                             "has {} {} tags; it needs exactly one: {}".format(len(found), name, markup.format(address)))
            elif found[0].get(attr) != address:
                report.error("head", at(rel, found[0].line),
                             '{} is "{}", but this page\'s address is "{}"{}'.format(
                                 name, found[0].get(attr), address,
                                 "; Copy link in the viewer shares the canonical"
                                 if attr == "href" and rel in GALLERY_PAGES else ""))

        wanted = dict(PAGE_SCRIPTS[rel])
        listed = ", ".join(n + (" (defer)" if d else "") for n, d in PAGE_SCRIPTS[rel]) or "none"
        seen = []
        for node in page.nodes:
            if node.tag != "script":
                continue
            name = local_path(node.get("src") or "", page.url)
            if name is None:
                continue  # inline, or from another site: check 4 reports it
            where = at(rel, node.line)
            if name not in wanted:
                report.error("head", where,
                             "loads {}, which isn't one of this page's scripts ({}). If it belongs here, add it "
                             'to PAGE_SCRIPTS in site-check.py and to "Scripts per page" in AGENTS.md'.format(name, listed))
                continue
            if name in seen:
                report.error("head", where, "loads {} twice".format(name))
                continue
            seen.append(name)
            if not node.closest(lambda a: a.tag == "head"):
                report.error("head", where, "{} is loaded outside <head>; every script goes in <head>".format(name))
            if "async" in node.attrs:
                report.error("head", where, "{} has async, which runs it in no fixed order; use {}".format(
                    name, "defer" if wanted[name] else "neither async nor defer"))
            elif wanted[name] and "defer" not in node.attrs:
                report.error("head", where, "{} needs defer: without it the script runs before the page it "
                                            "works on has been read".format(name))
            elif not wanted[name] and "defer" in node.attrs:
                report.error("head", where, "{} must not have defer: it has to run before the first paint "
                                            "(AGENTS.md -> Shared header and footer, Old links)".format(name))
        for name, defer in PAGE_SCRIPTS[rel]:
            if name not in seen:
                report.error("head", rel, 'doesn\'t load {}; its <head> needs <script src="/{}"{}></script> '
                                          "(this page's scripts: {})".format(name, name, " defer" if defer else "", listed))
        ordered = [name for name in seen if name in SCRIPT_ORDER]
        if ordered != sorted(ordered, key=SCRIPT_ORDER.index):
            report.error("head", rel, "loads {}; they must load in the order {}, because lightbox.js opens a "
                                      "linked image as soon as it runs and the others have to be listening "
                                      "by then".format(", ".join(ordered), ", ".join(
                                          n for n in SCRIPT_ORDER if n in ordered)))


# ---------------------------------------------------------------------------
# 12. Raid progress

# Where the counts are written out ([data-raid-progress], one per raid), how
# they read there, and an example. /join/ also has each raid's boss list,
# <ol class="friends bosses">, in the same <div class="raid"> as its count.
# A difficulty is optional, for a raid that has several: "Name: 1/9 Heroic" on
# Home is "Name, Heroic: 1 of 9 bosses" on /join/, where it's read as part of
# the raid's name.
PROGRESS_LIST_PAGE = "join/index.html"
PROGRESS_TEXT = {
    "index.html": (re.compile(r"(?P<raid>.+): (?P<killed>[0-9]+)/(?P<total>[0-9]+)(?: (?P<difficulty>[A-Za-z]+))?"),
                   "Hyjal Summit: 10/13"),
    "join/index.html": (re.compile(r"(?P<raid>.+): (?P<killed>[0-9]+) of (?P<total>[0-9]+) boss(?:es)?"),
                        "Hyjal Summit: 10 of 13 bosses"),
}
# Each boss's state is this text in a <span> after the name -> whether that
# <span> has the class bosses__killed, which only colors it.
BOSS_STATES = {"Killed": True, "Not yet": False}


def count_bosses(node, report):
    """(killed, total) for one raid's boss list, or None if it can't be
    counted (reported here)."""
    killed, names, readable = 0, set(), True
    bosses = [n for n in node.children if n.tag == "li"]
    for boss in bosses:
        where = at(PROGRESS_LIST_PAGE, boss.line)
        name = squash(boss.content())
        if not name:
            report.error("progress", where, "a boss in the raid progress list has no name")
        elif name.lower() in names:
            report.error("progress", where, "{} is in the raid progress list twice".format(name))
        names.add(name.lower())
        spans = [n for n in boss.walk() if n.tag == "span"]
        state = squash(spans[0].content()) if len(spans) == 1 else None
        if state not in BOSS_STATES:
            readable = False
            report.error("progress", where,
                         '{} needs exactly one state after its name: <span class="bosses__killed">Killed</span> '
                         'or <span>Not yet</span>'.format(name or "a boss"))
            continue
        killed += BOSS_STATES[state]
        if spans[0].has_class("bosses__killed") != BOSS_STATES[state]:
            report.error("progress", where,
                         '{} reads "{}" but {} the class bosses__killed; write <span class="bosses__killed">'
                         'Killed</span> or <span>Not yet</span>'.format(
                             name, state, "is missing" if BOSS_STATES[state] else "has"))
    if not bosses:
        report.error("progress", at(PROGRESS_LIST_PAGE, node.line), "the raid progress list has no bosses")
        return None
    return (killed, len(bosses)) if readable else None


def check_progress(pages, report):
    # The raids written on each page: "Name" or "Name, Difficulty" -> (where,
    # text, (killed, total)). A page with a line that can't be read isn't compared
    # with the other one, so one typo gives one message.
    raids, keys, unread = {}, {}, False
    for rel, (pattern, example) in PROGRESS_TEXT.items():
        raids[rel] = {}
        found = [n for n in pages[rel].nodes if "data-raid-progress" in n.attrs]
        if not found:
            unread = True
            report.error("progress", rel, "has no element with data-raid-progress; it needs one for each raid's "
                                          'count ("{}")'.format(example))
        for node in found:
            where, text = at(rel, node.line), squash(node.content())
            m = pattern.fullmatch(text)
            if not m:
                unread = True
                report.error("progress", where, 'the raid progress reads "{}"; write it like "{}"'.format(text, example))
                continue
            difficulty = m.groupdict().get("difficulty")
            key = m.group("raid") + (", " + difficulty if difficulty else "")
            if key in raids[rel]:
                report.error("progress", where, "{} is in the raid progress twice on this page".format(key))
                continue
            raids[rel][key] = (where, text, (int(m.group("killed")), int(m.group("total"))))
            keys[node] = key

    # Each raid on /join/ is a block with its count and its boss list, and the
    # list is what both written counts are compared with.
    page = pages[PROGRESS_LIST_PAGE]
    counted = {}
    for node in page.nodes:
        if (node.has_class("bosses") or "data-raid-progress" in node.attrs) \
                and not node.closest(lambda a: a.has_class("raid")):
            report.error("progress", at(page.rel, node.line),
                         'a raid\'s count and its boss list both go inside that raid\'s <div class="raid">')
    for block in (n for n in page.nodes if n.has_class("raid")):
        titles = [n for n in block.walk() if "data-raid-progress" in n.attrs]
        lists = [n for n in block.walk() if n.has_class("bosses")]
        if len(titles) != 1 or len(lists) != 1:
            report.error("progress", at(page.rel, block.line),
                         'this <div class="raid"> has {} counts (data-raid-progress) and {} boss lists '
                         '(<ol class="friends bosses">); it needs exactly one of each'.format(len(titles), len(lists)))
        for node in lists:
            bosses = count_bosses(node, report)
            if bosses and len(titles) == len(lists) == 1 and titles[0] in keys:
                counted[keys[titles[0]]] = bosses

    for rel in PROGRESS_TEXT:
        for key, (where, text, written) in raids[rel].items():
            if key in counted and written != counted[key]:
                report.error("progress", where,
                             'the raid progress reads "{}", but the boss list on /join/ has {} of {} bosses killed: '
                             "change them together (README.md -> Updating raid progress)".format(text, *counted[key]))
    if not unread:
        home, join = raids["index.html"], raids[PROGRESS_LIST_PAGE]
        for here, there, missing in ((home, join, "/join/"), (join, home, "Home's WoW Forever card")):
            for key, (where, _, _) in here.items():
                if key not in there:
                    report.error("progress", where, "{} is in the raid progress here but not on {}: every raid goes "
                                                    "on both pages, with the same name (and the same difficulty, if "
                                                    "one is written)".format(key, missing))


# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Check the Theramore Guard website before a PR.")
    parser.add_argument("--base", metavar="REF",
                        help="git ref to compare memories with (e.g. origin/main); enables check 6")
    parser.add_argument("--today", metavar="YYYY-MM-DD", type=datetime.date.fromisoformat,
                        help="pretend today (Eastern) is this date, for the reminders (the footer year, "
                             "a one-off Next raid whose date has passed, a data-raids-skip list whose "
                             "dates have all passed)")
    args = parser.parse_args()

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    started = time.perf_counter()
    report = Report()

    today = args.today or eastern_today()
    files = Files()
    pages = {}
    for rel in PAGES:
        try:
            pages[rel] = Page(rel, read_text(rel))
        except OSError as e:
            print("Can't read {}: {}. Run this from the repository.".format(rel, e))
            return 1

    print("Theramore Guard site check" + (" (memory parity against {})".format(args.base) if args.base else ""))
    print()
    check_sync(pages, report)
    check_paths(pages, files, report)
    check_gallery(pages, files, report)
    check_csp(pages, report)
    check_links(pages, files, report)
    if args.base:
        check_parity(pages, args.base, report)
    else:
        report.skip("parity", "run with --base <git ref> (CI does on pull requests)")
    check_meta(files, report)
    check_email(report)
    check_schedule(pages, today, report)
    check_reminders(pages, today, report)
    check_head(pages, report)
    check_progress(pages, report)

    report.print(time.perf_counter() - started)
    return 1 if report.count("ERROR") else 0


if __name__ == "__main__":
    sys.exit(main())
