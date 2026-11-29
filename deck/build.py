"""Render deck/deck.md to a 16:9 HTML deck and print it to deck/deck.pdf.

Usage (from the repo root or anywhere):
    uv run --with playwright==1.58.0 --with markdown python deck/build.py

playwright 1.58.0 drives the chromium-1208 build already in ~/.cache/ms-playwright.
If the browser is missing:  uv run --with playwright==1.58.0 playwright install chromium

Deck format (deck.md):
  * Slides are separated by a line containing only '---'.
  * An optional '<!-- class: NAME -->' line sets the slide layout (title, sources).
  * Footnote markers like [S3] become superscripts.
  * HTML comments are stripped; raw HTML blocks pass through (text only, no images).
"""

from __future__ import annotations

import html
import re
import sys
from pathlib import Path

import markdown

HERE = Path(__file__).resolve().parent
SRC = HERE / "deck.md"
OUT_HTML = HERE / "deck.html"
OUT_PDF = HERE / "deck.pdf"

CSS = r"""
@page { size: 13.333in 7.5in; margin: 0; }
:root {
  --ink: #0f172a; --muted: #334155; --line: #cbd5e1; --bg: #ffffff;
  --accent: #b45309; --accent-bg: #fff7ed; --teal: #0f766e; --teal-bg: #ecfdf5;
  --stop: #b91c1c; --stop-bg: #fef2f2; --head: #e2e8f0;
}
* { box-sizing: border-box; }
html, body { margin: 0; padding: 0; background: var(--bg); color: var(--ink);
  font-family: "Noto Sans", "Segoe UI", "Helvetica Neue", Arial, "Noto Sans Devanagari", sans-serif;
  -webkit-print-color-adjust: exact; print-color-adjust: exact; }
.slide { width: 13.333in; height: 7.5in; padding: 0.45in 0.6in 0.5in; position: relative;
  overflow: hidden; page-break-after: always; break-after: page; display: flex; flex-direction: column; }
.slide:last-child { page-break-after: auto; break-after: auto; }
.slide::before { content: ""; position: absolute; left: 0; top: 0; bottom: 0; width: 0.14in; background: var(--accent); }
h1 { font-size: 30pt; margin: 0 0 0.12in; line-height: 1.1; letter-spacing: -0.01em; }
h2 { font-size: 15pt; margin: 0.06in 0 0.06in; color: var(--teal); }
p, li { font-size: 13pt; line-height: 1.35; margin: 0.04in 0; }
ul, ol { margin: 0.04in 0 0.06in; padding-left: 0.28in; }
blockquote { margin: 0.06in 0; padding: 0.08in 0.16in; border-left: 4px solid var(--accent);
  background: var(--accent-bg); font-size: 13pt; }
blockquote p { margin: 0; }
code { font-family: "JetBrains Mono", Consolas, monospace; font-size: 0.92em; background: #f1f5f9; padding: 0 3px; border-radius: 3px; }
sup.fn { font-size: 0.62em; color: var(--accent); font-weight: 700; vertical-align: super; line-height: 0; }
table { border-collapse: collapse; width: 100%; margin: 0.06in 0; font-size: 10.5pt; }
th, td { border: 1px solid var(--line); padding: 4px 7px; text-align: left; vertical-align: top; line-height: 1.25; }
th { background: var(--head); font-weight: 700; }
tr:nth-child(even) td { background: #f8fafc; }
.cols { display: flex; gap: 0.35in; flex: 1; min-height: 0; }
.col { flex: 1; min-width: 0; }
.col table { font-size: 10pt; }
.note { font-size: 11pt; color: var(--muted); background: #f8fafc; border: 1px solid var(--line);
  border-radius: 6px; padding: 0.06in 0.12in; margin-top: 0.08in; }
.formula { font-family: "JetBrains Mono", Consolas, monospace; font-size: 11.5pt; background: var(--teal-bg);
  border: 1px solid var(--teal); border-radius: 6px; padding: 0.06in 0.12in; margin: 0.04in 0; }
.footer { position: absolute; bottom: 0.18in; left: 0.6in; right: 0.6in; display: flex; justify-content: space-between;
  font-size: 9pt; color: var(--muted); border-top: 1px solid var(--line); padding-top: 0.05in; }

/* Title slide */
.slide.title { justify-content: center; }
.slide.title h1 { font-size: 48pt; }
.kicker { font-size: 13pt; color: var(--teal); font-weight: 700; text-transform: uppercase; letter-spacing: 0.04em; }
.lead { font-size: 22pt; line-height: 1.3; max-width: 10.5in; margin: 0.18in 0 0.25in; }
.row { display: flex; flex-wrap: wrap; gap: 0.12in; }
.pill { border: 2px solid var(--accent); background: var(--accent-bg); color: var(--ink); border-radius: 999px;
  padding: 0.06in 0.18in; font-size: 13pt; font-weight: 600; }
.meta { margin-top: 0.35in; font-size: 13pt; color: var(--muted); }

/* Demo steps */
.steps { display: grid; grid-template-columns: repeat(3, 1fr); gap: 0.16in; margin: 0.08in 0 0.14in; }
.step { border: 2px solid var(--teal); border-radius: 8px; padding: 0.1in 0.14in; background: var(--teal-bg); }
.step b { display: block; font-size: 14pt; margin-bottom: 0.04in; }
.step span { font-size: 12pt; line-height: 1.3; }
.step:nth-child(5) { border-color: var(--stop); background: var(--stop-bg); }

/* Architecture */
.arch { display: flex; align-items: stretch; gap: 0.12in; margin: 0.06in 0 0.12in; }
.zone { flex: 1; border: 2px solid var(--ink); border-radius: 8px; padding: 0.08in; display: flex; flex-direction: column; gap: 0.07in; }
.zone:nth-child(3) { flex: 1.35; }
.zone.dashed { border-style: dashed; border-color: var(--muted); }
.zone-title { font-size: 10.5pt; font-weight: 700; color: var(--muted); text-transform: uppercase; letter-spacing: 0.03em; }
.box { border: 1px solid var(--line); background: #f8fafc; border-radius: 6px; padding: 0.06in 0.1in; font-size: 12pt; font-weight: 600; }
.box small { display: block; font-weight: 400; font-size: 10pt; color: var(--muted); margin-top: 2px; }
.box.strong { border: 2px solid var(--accent); background: var(--accent-bg); }
.arrow { align-self: center; font-size: 12pt; font-weight: 700; color: var(--muted); white-space: nowrap; }

/* State strip */
.states { display: flex; align-items: center; flex-wrap: wrap; gap: 0.08in; margin: 0.04in 0 0.12in; }
.state { border: 2px solid var(--line); border-radius: 6px; padding: 0.06in 0.14in; font-weight: 700; font-size: 13pt; }
.state.key { border-color: var(--teal); background: var(--teal-bg); }
.state.stop { border-color: var(--stop); background: var(--stop-bg); }
.sarrow { font-size: 16pt; color: var(--muted); }

/* Sources */
.slide.sources li { font-size: 9.6pt; line-height: 1.25; margin: 0.025in 0; overflow-wrap: anywhere; }
.slide.sources ul { list-style: none; padding-left: 0; }
.slide.sources p { font-size: 11pt; color: var(--muted); }
.slide.sources sup.fn { vertical-align: baseline; font-size: 1em; line-height: inherit; }
/* Unfilled slots stay loud so nobody exports them by accident */
.gap { background: #fef08a; color: #713f12; font-weight: 700; padding: 0 3px; border-radius: 3px; }
"""

FN_RE = re.compile(r"\[(S\d+)\]")
GAP_RE = re.compile(r"\[(needs source:[^\]]*|confirm[^\]]*|Team name|Members)\]")
CLASS_RE = re.compile(r"^\s*<!--\s*class:\s*([\w-]+)\s*-->\s*$", re.M)
COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
SPLIT_RE = re.compile(r"^---\s*$", re.M)


def split_slides(text: str) -> list[tuple[str, str]]:
    slides = []
    for chunk in SPLIT_RE.split(text):
        cls_match = CLASS_RE.search(chunk)
        cls = cls_match.group(1) if cls_match else ""
        body = COMMENT_RE.sub("", chunk).strip()
        if body:
            slides.append((cls, body))
    return slides


def render_slide(md: markdown.Markdown, cls: str, body: str, idx: int, total: int) -> str:
    md.reset()
    inner = md.convert(body)
    inner = FN_RE.sub(r'<sup class="fn">[\1]</sup>', inner)
    inner = GAP_RE.sub(r'<span class="gap">[\1]</span>', inner)
    if "<img" in inner.lower():
        raise SystemExit(f"slide {idx}: images are not allowed (the PDF is judged on text only)")
    footer = (
        f'<div class="footer"><span>Helpline Hold Agent · Round 2 · India Runs on Voice</span>'
        f"<span>{idx} / {total}</span></div>"
    )
    return f'<section class="slide {html.escape(cls)}">\n{inner}\n{footer}\n</section>'


def build_html() -> tuple[str, int]:
    text = SRC.read_text(encoding="utf-8")
    slides = split_slides(text)
    md = markdown.Markdown(extensions=["tables", "md_in_html", "sane_lists"])
    sections = [render_slide(md, c, b, i + 1, len(slides)) for i, (c, b) in enumerate(slides)]
    doc = (
        "<!doctype html>\n<html lang=\"en\"><head><meta charset=\"utf-8\">"
        "<title>Helpline Hold Agent: Round 2 deck</title>"
        f"<style>{CSS}</style></head><body>\n" + "\n".join(sections) + "\n</body></html>\n"
    )
    return doc, len(slides)


def print_pdf() -> int:
    from playwright.sync_api import sync_playwright

    overflow = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 720})
        page.goto(OUT_HTML.as_uri())
        page.emulate_media(media="print")
        # Report any slide whose content runs past the slide box (it would be clipped).
        overflow = page.evaluate(
            """() => [...document.querySelectorAll('.slide')].map((s, i) => {
                 const limit = s.getBoundingClientRect().bottom - 0.42 * 96;  // keep clear of footer
                 let maxBottom = 0;
                 s.querySelectorAll('*').forEach(el => {
                   if (el.closest('.footer')) return;
                   maxBottom = Math.max(maxBottom, el.getBoundingClientRect().bottom);
                 });
                 return maxBottom > limit ? [i + 1, Math.round(maxBottom - limit)] : null;
               }).filter(Boolean)"""
        )
        page.pdf(
            path=str(OUT_PDF),
            width="13.333in",
            height="7.5in",
            print_background=True,
            margin={"top": "0", "right": "0", "bottom": "0", "left": "0"},
            prefer_css_page_size=True,
        )
        browser.close()
    for n, px in overflow:
        print(f"WARNING: slide {n} overflows by ~{px}px; shorten it", file=sys.stderr)
    return len(overflow)


def main() -> None:
    doc, n = build_html()
    OUT_HTML.write_text(doc, encoding="utf-8")
    print(f"wrote {OUT_HTML.name} ({n} slides)")
    bad = print_pdf()
    print(f"wrote {OUT_PDF.name} ({OUT_PDF.stat().st_size / 1024:.0f} KB)")
    if bad:
        sys.exit(1)


if __name__ == "__main__":
    main()
