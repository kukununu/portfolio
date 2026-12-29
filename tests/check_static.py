"""Static release checks for the project's standalone Pages subpath.

Run from any directory: python tests/check_static.py
Optional: --partial to QA completed routes before the project is assembled.
"""
from __future__ import annotations

import argparse
import re
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urljoin, urlsplit

ROOT = Path(__file__).resolve().parents[1]
PREFIX = "/portfolio/"
ORIGIN = "https://portfolio.invalid"
EXPECTED = {
    "index.html",
    "work/index.html",
    "work/oquai.html",
    "work/qazaqspeech.html",
    "work/llm-evaluation.html",
    "work/clipfind.html",
    "lab/index.html",
    "about/index.html",
}
TEXT_FILES = {".html", ".css", ".js", ".mjs", ".svg", ".json"}
HIDE = {"tests", "node_modules", ".git", ".github"}
TRACKERS = re.compile(r"googletagmanager\.com|google-analytics\.com|plausible\.io|hotjar\.com|mixpanel\.com|connect\.facebook\.net", re.I)
SECRETS = re.compile(
    r"-----BEGIN\s+(?:RSA |OPENSSH |EC |DSA )?PRIVATE KEY-----|"
    r"\bgh[pousr]_[A-Za-z0-9]{30,}\b|"
    r"\bgithub_pat_[A-Za-z0-9_]{30,}\b|"
    r"\bAKIA[A-Z0-9]{16}\b|\bsk-(?:proj-)?[A-Za-z0-9_-]{25,}\b"
)
PRIVATE = re.compile(r"\burker\.oquai\.kz\b|\b(?:file:///|C:\\\\?Users\\\\?)", re.I)
CSS_URL = re.compile(r"url\(\s*(['\"]?)([^'\")]+)\1\s*\)", re.I)


class Page(HTMLParser):
    def __init__(self, source: str):
        super().__init__(convert_charrefs=True)
        self.tags = Counter()
        self.ids = Counter()
        self.refs = []
        self.flags = []
        self.alt_missing = 0
        self.nameless_controls = 0
        self.meta = {}
        self.lang = ""
        self.title = ""
        self.h1 = ""
        self._inside = set()
        self.feed(source)
        self.close()

    def handle_starttag(self, tag, attrs):
        at = dict(attrs)
        self.tags[tag] += 1
        if at.get("id"):
            self.ids[at["id"]] += 1
        if tag == "html":
            self.lang = at.get("lang", "")
        if tag in ("title", "h1"):
            self._inside.add(tag)
        if tag == "meta" and at.get("name"):
            self.meta[at["name"]] = at.get("content", "")
        if tag == "img" and "alt" not in at:
            self.alt_missing += 1
        if tag in ("iframe", "object", "embed", "base"):
            self.flags.append(f"unexpected <{tag}> in this static site")
        if tag == "form" and at.get("action"):
            self.flags.append("form should not send visitor text to an endpoint")
        if tag == "link" and at.get("rel") in ("preconnect", "dns-prefetch"):
            self.flags.append(f"site should not connect to third-party origins on load: {at.get('href')}")
        if at.get("style"):
            self.refs.extend(("css", m.group(2)) for m in CSS_URL.finditer(at["style"]))
        for attr in ("href", "src", "poster", "xlink:href"):
            if attr in at:
                self.refs.append((("link" if tag in ("a", "area") else "resource"), at[attr] or ""))
        if at.get("srcset") and not at["srcset"].startswith("data:"):
            for item in at["srcset"].split(","):
                if item.strip():
                    self.refs.append(("resource", item.strip().split()[0]))

    def handle_endtag(self, tag):
        self._inside.discard(tag)

    def handle_data(self, data):
        if "title" in self._inside:
            self.title += data
        if "h1" in self._inside:
            self.h1 += data


def public_files():
    return {
        f.relative_to(ROOT).as_posix(): f
        for f in ROOT.rglob("*")
        if f.is_file() and not any(p in HIDE or p.startswith(".") for p in f.relative_to(ROOT).parts)
    }


def verify():
    ap = argparse.ArgumentParser()
    ap.add_argument("--partial", action="store_true")
    args = ap.parse_args()
    files = public_files()
    pages = {name: Page(f.read_text(encoding="utf-8-sig")) for name, f in files.items() if f.suffix == ".html"}
    errors, warnings = [], []
    for p in sorted(EXPECTED - pages.keys()):
        (warnings if args.partial else errors).append(f"{p}: expected public route missing")
    seen_titles = {}
    external = set()
    count_refs = 0
    for name, f in files.items():
        if f.suffix.lower() not in TEXT_FILES:
            continue
        source = f.read_text(encoding="utf-8-sig")
        if SECRETS.search(source):
            errors.append(f"{name}: possible credential")
        if PRIVATE.search(source):
            errors.append(f"{name}: private school host or machine-local file path")
        if TRACKERS.search(source):
            errors.append(f"{name}: analytics/tracking code or URL")
        if f.suffix == ".css":
            refs = [("css", m.group(2)) for m in CSS_URL.finditer(source)]
        elif name in pages:
            page = pages[name]
            for flag in page.flags:
                errors.append(f"{name}: {flag}")
            if not page.lang:
                errors.append(f"{name}: <html lang> missing")
            if not page.title.strip() or not page.h1.strip() or page.tags["h1"] != 1 or page.tags["main"] != 1:
                errors.append(f"{name}: needs a title, one nonempty h1, and one main landmark")
            if "width=device-width" not in page.meta.get("viewport", "").replace(" ", ""):
                errors.append(f"{name}: viewport metadata missing")
            if page.title.strip() in seen_titles:
                errors.append(f"{name}: duplicate title with {seen_titles[page.title.strip()]}")
            seen_titles[page.title.strip()] = name
            if page.alt_missing:
                errors.append(f"{name}: {page.alt_missing} image(s) missing alt")
            for id_, n in page.ids.items():
                if n > 1:
                    errors.append(f"{name}: duplicate id {id_!r}")
            refs = page.refs
        else:
            refs = []
        for kind, href in refs:
            if href.startswith("data:") and kind != "link":
                continue
            if not href or href.startswith(("javascript:", "\\")):
                errors.append(f"{name}: empty/unsupported {kind}: {href!r}")
                continue
            count_refs += 1
            resolved = urlsplit(urljoin(f"{ORIGIN}{PREFIX}{name}", href))
            if resolved.netloc != urlsplit(ORIGIN).netloc:
                if kind != "link":
                    errors.append(f"{name}: external {kind} loaded automatically {href!r}")
                elif resolved.scheme != "https":
                    errors.append(f"{name}: external link should use HTTPS: {href!r}")
                else:
                    external.add(urlsplit(href).netloc)
                continue
            if not resolved.path.startswith(PREFIX):
                errors.append(f"{name}: link escapes GitHub Pages mount {href!r}")
                continue
            path = unquote(resolved.path[len(PREFIX):])
            if not path or path.endswith("/"):
                path += "index.html"
            if path not in files:
                line = f"{name}: missing or case-mismatched {href!r} -> {path}"
                (warnings if args.partial and path.split(".")[-1] in ("html", "css", "js") else errors).append(line)
            elif path in pages and resolved.fragment and unquote(resolved.fragment) not in pages[path].ids:
                errors.append(f"{name}: nonexistent anchor {href!r}")
    for w in sorted(set(warnings)):
        print(f"WARN {w}")
    for e in sorted(set(errors)):
        print(f"FAIL {e}")
    print(f"{len(pages)} HTML routes; {count_refs} refs; {len(set(errors))} failures; external link hosts: {', '.join(sorted(external)) or 'none'}")
    return bool(errors)


if __name__ == "__main__":
    raise SystemExit(verify())
