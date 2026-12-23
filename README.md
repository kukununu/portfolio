# Nurlan Baitleuov · Applied AI

A personal engineering site with project case studies, a hands-on speech evaluation lab, and a professional profile. It focuses on bilingual speech recognition, evidence-based evaluation, and applied AI in education.

- **Work:** OquAI, QazaqSpeech, and LLM Evaluation.
- **Lab:** browser-side edit-distance alignment and error metrics on synthetic Kazakh/Russian examples. It does not run a speech model or send input to a server.
- **About:** contact through public professional profiles and a printable résumé.

## Run locally

From the repository root, run `python -m http.server 8000` and open `http://localhost:8000/`.

The site uses relative paths so it can also be served under a GitHub Pages project path. No app server, API key, student data, or build dependency is required.

## Publish

In the repository, open **Settings → Pages → Deploy from a branch**, and choose **main → / (root)**. The `.nojekyll` file tells Pages to publish the static files as-is. Incremental updates follow the normal reviewed Git commit and push flow.
