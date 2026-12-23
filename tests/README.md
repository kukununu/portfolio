# Portfolio release checks

Run from the repository root:

```text
python tests/check_static.py
node --test tests/lab.test.cjs
python tests/check_browser.py --screens
```

Static checks require Python 3.10+; unit tests use Node 18+. Browser checks require Python Playwright and Chrome or Edge (or a Playwright Chromium installation); they open an isolated headless window and run a loopback HTTP server mounted at `/portfolio/`. To verify a real published build, pass `--base https://<owner>.github.io/portfolio/` to the browser check. Add `--partial` to static/browser checks only during work in progress, not release.

The checks cover project-site links, case-sensitive asset paths and fragments, accidental third-party requests and common secret patterns, required semantic structure, responsive overflow at 320/390/768/1280 CSS pixels, basic keyboard navigation, and functional WER/CER behavior including sample changes, blank reference, long text and reset. These are smoke and regression checks, not a comprehensive accessibility or security certification. The screenshot folder is temporary and is not deployed.
