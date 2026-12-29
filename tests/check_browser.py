"""Browser regression checks for portfolio at a real /portfolio/ mount.

Run: python tests/check_browser.py --screens
  --base https://<owner>.github.io/portfolio/   verify the deployed site instead
  --partial                                     skip routes not built yet
Uses a fresh headless Edge/Chrome context, never the user's browser profile.
"""
from __future__ import annotations

import argparse
import functools
import os
import threading
import tempfile
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
PATHS = ("", "work/", "work/oquai.html", "work/qazaqspeech.html", "work/llm-evaluation.html", "work/clipfind.html", "lab/", "about/")
SIZES = [(320, 800), (390, 844), (768, 1024), (1280, 900)]
DEPLOY_DIR = "/portfolio/"


class Mounted(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def translate_path(self, path):
        if path.startswith(DEPLOY_DIR):
            return super().translate_path(path[len(DEPLOY_DIR) - 1:])
        return str(ROOT / "__outside_mount_404__")

    def send_head(self):
        parsed = urlsplit(self.path)
        if parsed.path.startswith(DEPLOY_DIR):
            resolved = Path(self.translate_path(self.path))
            if resolved.is_dir() and not parsed.path.endswith("/"):
                self.send_response(308)
                self.send_header("Location", parsed.path + "/")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return None
        return super().send_head()


def real_file(route):
    return ROOT / (route + "index.html" if not route or route.endswith("/") else route)


def first_visible(locator):
    return next((e for e in locator.all() if e.is_visible()), None)


def run():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base")
    ap.add_argument("--screens", action="store_true")
    ap.add_argument("--partial", action="store_true")
    opt = ap.parse_args()
    server = None
    if not opt.base:
        server = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Mounted, directory=str(ROOT)))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        opt.base = f"http://127.0.0.1:{server.server_port}{DEPLOY_DIR}"
    base = opt.base.rstrip("/") + "/"
    origin = urlsplit(base).netloc
    missing = []
    finish = []
    screenshots = Path(tempfile.mkdtemp(prefix="portfolio-qa-")) if opt.screens else None
    paths = [x for x in PATHS if not opt.partial or real_file(x).is_file()]
    passed = 0

    def check(condition, label):
        nonlocal passed
        if condition:
            passed += 1
        else:
            missing.append(label)

    try:
        with sync_playwright() as pw:
            epaths = [
                Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Google/Chrome/Application/chrome.exe",
                Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)")) / "Microsoft/Edge/Application/msedge.exe",
            ]
            installed = next((p for p in epaths if p.exists()), None)
            browser = pw.chromium.launch(headless=True, executable_path=str(installed) if installed else None)
            for width, height in SIZES:
                c = browser.new_context(viewport={"width": width, "height": height}, reduced_motion="reduce")
                page = c.new_page()
                errors, failures, network = [], [], []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.on("console", lambda e: errors.append("console: " + e.text + " " + str(e.location.get("url", ""))) if e.type == "error" else None)
                page.on("response", lambda e: failures.append(f"{e.status}: {e.url}") if e.status >= 400 else None)
                page.on("requestfailed", lambda e: failures.append(f"{e.failure}: {e.url}") if "ERR_ABORTED" not in str(e.failure) else None)
                page.on("request", lambda e: network.append(e.url) if urlsplit(e.url).netloc and urlsplit(e.url).netloc != origin else None)
                for route in paths:
                    key = f"{width}px {route or '(home)'}"
                    errors.clear(); failures.clear(); network.clear()
                    try:
                        response = page.goto(urljoin(base, route), wait_until="networkidle", timeout=10000)
                        check(response is not None and response.ok, f"{key}: failed HTTP document")
                        check(page.locator("main").count() == 1 and page.locator("h1").is_visible(), f"{key}: missing main or h1")
                        sizes = page.evaluate("""() => ({
                          window: window.innerWidth, root: document.documentElement.scrollWidth,
                          body: document.body.scrollWidth, overflow: Array.from(document.querySelectorAll('main *'))
                            .map(e => [e, e.getBoundingClientRect()])
                            .filter(([e,r]) => r.right > innerWidth+3 && r.width > 5 && getComputedStyle(e).position !== 'absolute')
                            .slice(0,5).map(([e,r]) => [e.tagName,e.id,String(e.className),Math.round(r.right)])
                        })""")
                        check(max(sizes["root"], sizes["body"]) <= sizes["window"] + 1, f"{key}: horizontal overflow {sizes}")
                        nav = first_visible(page.locator("header nav"))
                        check(nav is not None and nav.get_by_role("link").all_text_contents() == ["NB", "Work", "Lab", "About"], f"{key}: navigation differs from the shared menu")
                        current = nav.locator("a[aria-current]") if nav else page.locator("header nav a[aria-current]")
                        expected_current = "NB" if not route else "Work" if route.startswith("work/") else "Lab" if route == "lab/" else "About"
                        check(current.count() == 1 and current.first.inner_text() == expected_current, f"{key}: incorrect current section")
                        check(not errors, f"{key}: JS/console errors: {errors}")
                        check(not failures, f"{key}: resource failures: {failures}")
                        check(not network, f"{key}: automatic third-party connections: {network}")
                        if screenshots and (width in (390, 1280)) and route in ("", "lab/", "work/oquai.html", "about/"):
                            page.screenshot(path=str(screenshots / f"{width}-{route.strip('/').replace('/', '-') or 'home'}.png"), full_page=True)
                    except Exception as exc:
                        missing.append(f"{key}: browser exception {type(exc).__name__}: {exc}")
                if "lab/" in paths:
                    errors.clear(); failures.clear(); network.clear()
                    try:
                        response = page.goto(urljoin(base, "lab/"), wait_until="networkidle", timeout=10000)
                        assert response and response.ok
                        def text(id_):
                            return page.locator("#" + id_).inner_text().strip()
                        first_state = text("lab-wer")
                        check(first_state == "33.3%", f"{width}px lab: wrong initial WER {first_state!r}")
                        for case, score in (("russian", "28.6%"), ("mixed", "14.3%"), ("short", "200%"), ("kazakh", "33.3%")):
                            button = page.locator(f"button[data-case='{case}']")
                            button.focus()
                            page.keyboard.press("Enter")
                            got = text("lab-wer")
                            check(got.rstrip("%").rstrip("0").rstrip(".") == score.rstrip("%").rstrip("0").rstrip(".") and "%" in got,
                                  f"{width}px lab: keyboard select {case} shows {got!r} expected {score!r}")
                            check(button.get_attribute("aria-pressed") == "true", f"{width}px lab: {case} selection not announced")
                        reference = page.locator("#lab-reference")
                        candidate = page.locator("#lab-hypothesis")
                        reference.fill("бір екі үш төрт")
                        candidate.fill("бір бес үш төрт")
                        check(text("lab-wer") == "25%", f"{width}px lab: edited substitution does not show 25%")
                        check(text("lab-sub") == "1" and text("lab-ins") == text("lab-del") == "0", f"{width}px lab: edit counts incorrect")
                        check(page.locator("#lab-alignment").get_by_role("listitem").count() == 4, f"{width}px lab: alignment missing tiles")
                        candidate.fill("")
                        check(text("lab-wer") == "100%" and text("lab-del") == "4", f"{width}px lab: blank hypothesis not counted as deletions")
                        reference.fill("")
                        check("%" not in text("lab-wer"), f"{width}px lab: zero denominator shown as numeric score")
                        # Long continuous but valid word exposes layout and validates no normal typing freeze.
                        reference.fill("сөз " + "қ" * 240)
                        candidate.fill("сөз " + "қ" * 239 + "ғ")
                        check(page.evaluate("document.documentElement.scrollWidth <= innerWidth+1"), f"{width}px lab: long editable word overflows")
                        page.locator("#lab-reset").click()
                        check(text("lab-wer") == first_state, f"{width}px lab: reset does not restore selected sample")
                        check(not errors and not failures and not network, f"{width}px lab: issues during interactions {errors+failures+network}")
                    except Exception as exc:
                        missing.append(f"{width}px lab interactions: browser exception {type(exc).__name__}: {exc}")
                if "" in paths and width in (390, 1280):
                    try:
                        page.goto(base, wait_until="domcontentloaded")
                        page.keyboard.press("Tab")
                        skip = page.evaluate("() => (document.activeElement?.innerText || '').trim()")
                        check("skip" in skip.lower(), f"{width}px home: first tab stop should be skip link, got {skip!r}")
                        if "skip" in skip.lower():
                            page.keyboard.press("Enter")
                            check("#" in page.url, f"{width}px home: skip link did not navigate to its anchor")
                        for part in ("work", "lab", "about"):
                            link = first_visible(page.locator("header nav a").filter(has_text={"work":"Work", "lab":"Lab", "about":"About"}[part]))
                            if link and any(x.startswith(part+"/") for x in paths):
                                href = link.get_attribute("href") or ""
                                dest = page.expect_navigation(wait_until="domcontentloaded")
                                with dest:
                                    link.click()
                                check("/"+part+"/" in page.url and page.url.startswith(base),
                                      f"{width}px home: nav {href!r} did not reach {part}")
                    except Exception as exc:
                        missing.append(f"{width}px keyboard/navigation: browser exception {type(exc).__name__}: {exc}")
                c.close()
                finish.append(width)
            browser.close()
    finally:
        if server:
            server.shutdown()
    for error in missing:
        print("FAIL " + error)
    print(f"{passed} passed checks, {len(missing)} failures on {len(paths)} routes at {finish} widths")
    if screenshots:
        print("Screenshots:", screenshots)
    return bool(missing)


if __name__ == "__main__":
    raise SystemExit(run())
