"""Render deck/talk/talk.md to a 16:9 presentation deck: talk.html + talk.pdf.

Usage (from the repo root):
    uv run --with playwright==1.58.0 --with markdown python deck/talk/build.py [--png]

playwright 1.58.0 drives the chromium-1208 build already in ~/.cache/ms-playwright.
If the browser is missing:  uv run --with playwright==1.58.0 playwright install chromium

Source format (talk.md):
  * Slides are separated by a line containing only '---'.
  * '<!-- class: NAME -->' sets the layout: title, main (default), appx (appendix), sources.
  * Footnote markers like [S3] become superscripts that point to the Sources pages.
  * [needs source: ...] / [confirm ...] / [Team name] / [Members] stay visible as yellow gaps.
  * Diagrams are raw HTML boxes or inline SVG with real <text> (so the PDF text layer has them).
  * At most 3 screenshots (<img>) in the whole deck; their message must also be in slide text.

Besides the PDF the build writes talk.report.json (per-slide word counts, SVG labels,
font-size problems) for check.py, and with --png renders every slide to png/slide-NN.png.
"""

from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path

import markdown

HERE = Path(__file__).resolve().parent
SRC = HERE / "talk.md"
OUT_HTML = HERE / "talk.html"
OUT_PDF = HERE / "talk.pdf"
REPORT = HERE / "talk.report.json"
PNG_DIR = HERE / "png"
MAX_IMAGES = 3
MIN_MAIN_PX = 28  # smallest allowed text on a presented slide (footer, sources excluded)

CSS = r"""
@page { size: 13.333in 7.5in; margin: 0; }
:root {
  --ink: #0f172a; --muted: #475569; --line: #cbd5e1; --bg: #ffffff; --soft: #f1f5f9;
  --accent: #4338ca; --accent-bg: #eef2ff;
  --nav: #1d4ed8; --nav-bg: #dbeafe;
  --hold: #92400e; --hold-line: #d97706; --hold-bg: #fef3c7;
  --auth: #b91c1c; --auth-bg: #fee2e2;
  --hand: #15803d; --hand-bg: #dcfce7;
}
* { box-sizing: border-box; }
html, body { margin: 0; padding: 0; background: var(--bg); color: var(--ink);
  font-family: "Ubuntu Sans", "DejaVu Sans", "Noto Sans", Arial, sans-serif;
  -webkit-print-color-adjust: exact; print-color-adjust: exact; }
.slide { width: 1280px; height: 720px; padding: 52px 72px 64px; position: relative; overflow: hidden;
  page-break-after: always; break-after: page; display: flex; flex-direction: column; }
.slide:last-child { page-break-after: auto; break-after: auto; }
.eyebrow { font-size: 28px; font-weight: 700; color: var(--accent); letter-spacing: 0.02em; margin: 0 0 10px; }
h1 { font-size: 56px; line-height: 1.12; font-weight: 800; margin: 0 0 22px; letter-spacing: -0.015em; }
p, li { font-size: 34px; line-height: 1.3; margin: 0 0 14px; }
.body { flex: 1; min-height: 0; display: flex; flex-direction: column; justify-content: center; }
.src { font-size: 18px; color: var(--muted); margin: 18px 0 0; line-height: 1.3; }
sup.fn { font-size: 16px; color: var(--accent); font-weight: 700; vertical-align: super; line-height: 0; margin-left: 2px; }
.gap { background: #fef08a; color: #713f12; font-weight: 700; padding: 0 6px; border-radius: 4px; }
.footer { position: absolute; bottom: 18px; left: 72px; right: 72px; display: flex; justify-content: space-between;
  font-size: 16px; color: var(--muted); }
code { font-family: "Ubuntu Sans Mono", "DejaVu Sans Mono", monospace; font-size: 0.92em; background: var(--soft);
  padding: 0 6px; border-radius: 4px; }
svg { display: block; width: 100%; height: auto; overflow: visible; }
svg text { font-family: "Ubuntu Sans", "DejaVu Sans", sans-serif; fill: var(--ink); }

/* Title slide */
.slide.title { justify-content: center; }
.slide.title h1 { font-size: 92px; margin-bottom: 26px; }
.slide.title .lead { font-size: 42px; line-height: 1.25; font-weight: 600; max-width: 1080px; margin-bottom: 30px; }
.slide.title .promise { font-size: 32px; color: var(--muted); max-width: 1080px; border-left: 8px solid var(--accent);
  padding-left: 22px; }
.slide.title .team { font-size: 28px; margin-top: 34px; }

/* Big number */
.big { font-size: 150px; font-weight: 800; line-height: 1; color: var(--accent); letter-spacing: -0.03em; margin: 0 0 12px; }
.big-label { font-size: 40px; font-weight: 600; margin: 0 0 18px; max-width: 1050px; }
.quote { font-size: 34px; border-left: 8px solid var(--auth); background: var(--auth-bg); padding: 16px 24px;
  margin: 18px 0 0; max-width: 1080px; }

/* Generic cards */
.cards { display: grid; gap: 28px; }
.cards.c3 { grid-template-columns: repeat(3, 1fr); }
.cards.c2 { grid-template-columns: repeat(2, 1fr); }
.card { border: 3px solid var(--line); border-radius: 18px; padding: 24px 26px; }
.card h3 { font-size: 36px; margin: 0 0 12px; line-height: 1.15; }
.card p { font-size: 30px; margin: 0; color: var(--ink); }
.card .num { font-size: 76px; font-weight: 800; color: var(--accent); line-height: 1; margin-bottom: 10px; }
.card.accent { border-color: var(--accent); background: var(--accent-bg); }
.card.real { border-color: var(--hand); background: var(--hand-bg); }
.card.sim { border-color: var(--muted); border-style: dashed; }
.card ul { margin: 0; padding-left: 34px; }
.card li { font-size: 30px; margin: 0 0 6px; }
.tag { display: inline-block; font-size: 28px; font-weight: 700; padding: 2px 14px; border-radius: 999px;
  background: var(--auth-bg); color: var(--auth); }

/* Screenshot + caption */
.shot-row { display: flex; gap: 44px; align-items: center; }
.shot { flex: none; width: 700px; overflow: hidden; border: 2px solid var(--line); border-radius: 14px;
  box-shadow: 0 6px 22px rgba(15, 23, 42, 0.12); }
.shot img { display: block; width: 700px; }
.shot-text p { font-size: 34px; }
.shot-text .strong { font-weight: 800; }

/* Market formula */
.mkt { display: grid; grid-template-columns: 44px 1fr 300px; column-gap: 14px; row-gap: 10px; align-items: center; }
.mkt .op { font-size: 40px; font-weight: 800; color: var(--muted); text-align: center; }
.mkt .k { font-size: 32px; border-bottom: 2px solid var(--soft); padding: 4px 0; }
.mkt .v { font-size: 32px; font-weight: 800; color: var(--accent); }

/* Dependency rows */
.deps { display: grid; grid-template-columns: 270px 1fr 60px 300px; row-gap: 14px; column-gap: 16px; align-items: center; }
.deps .h { font-size: 28px; font-weight: 700; color: var(--muted); }
.deps .role { font-size: 32px; font-weight: 700; }
.deps .prim { font-size: 32px; border: 3px solid var(--accent); border-radius: 12px; padding: 10px 16px; background: var(--accent-bg); }
.deps .arr { font-size: 40px; text-align: center; color: var(--muted); font-weight: 800; }
.deps .fb { font-size: 32px; border: 3px dashed var(--muted); border-radius: 12px; padding: 10px 16px; }
.free { font-size: 32px; margin: 0 0 16px; padding: 12px 20px; border-radius: 12px; background: var(--hand-bg);
  border: 3px solid var(--hand); font-weight: 600; }

/* Timeline */
.timeline { display: grid; grid-template-columns: repeat(4, 1fr); gap: 22px; position: relative; padding-top: 50px; }
.timeline::before { content: ""; position: absolute; top: 18px; left: 18px; right: 18px; height: 6px; background: var(--line); }
.tl { position: relative; }
.tl::before { content: ""; position: absolute; top: -44px; left: 0; width: 30px; height: 30px; border-radius: 50%;
  background: var(--accent); border: 5px solid #fff; box-shadow: 0 0 0 3px var(--accent); }
.tl.done::before { background: var(--hand); box-shadow: 0 0 0 3px var(--hand); }
.tl .when { font-size: 34px; font-weight: 800; margin-bottom: 8px; }
.tl p { font-size: 30px; margin: 0; }

/* Contributions */
.contrib { list-style: none; padding: 0; margin: 0; }
.contrib li { font-size: 38px; font-weight: 600; padding: 14px 0 14px 60px; position: relative; border-bottom: 2px solid var(--soft); }
.contrib li::before { content: attr(data-n); position: absolute; left: 0; top: 14px; width: 42px; height: 42px; border-radius: 50%;
  background: var(--accent); color: #fff; font-size: 26px; font-weight: 800; text-align: center; line-height: 42px; }
.cta { font-size: 34px; margin-top: 26px; }

/* Appendix: a reference handout, read rather than presented */
.slide.appx, .slide.sources { padding: 40px 56px 50px; }
.slide.appx .eyebrow, .slide.sources .eyebrow { font-size: 18px; color: var(--muted); text-transform: uppercase; margin-bottom: 4px; }
.slide.appx h1, .slide.sources h1 { font-size: 32px; margin-bottom: 12px; }
.slide.appx p, .slide.appx li { font-size: 16px; line-height: 1.35; margin: 0 0 6px; }
.slide.appx h2 { font-size: 19px; color: var(--accent); margin: 8px 0 6px; }
.slide.appx ul, .slide.appx ol { margin: 0 0 6px; padding-left: 24px; }
.slide.appx sup.fn { font-size: 11px; }
.slide.appx table { border-collapse: collapse; width: 100%; margin: 4px 0 8px; font-size: 14.5px; }
.slide.appx th, .slide.appx td { border: 1px solid var(--line); padding: 4px 7px; text-align: left; vertical-align: top; line-height: 1.25; }
.slide.appx th { background: #e2e8f0; }
.slide.appx tr:nth-child(even) td { background: #f8fafc; }
.slide.appx .cols { display: flex; gap: 28px; }
.slide.appx .col { flex: 1; min-width: 0; }
.slide.appx .note { font-size: 14.5px; color: var(--muted); background: #f8fafc; border: 1px solid var(--line); border-radius: 6px; padding: 6px 10px; }
.slide.appx .formula { font-family: "Ubuntu Sans Mono", monospace; font-size: 15px; background: var(--accent-bg);
  border: 1px solid var(--accent); border-radius: 6px; padding: 6px 10px; margin: 0 0 6px; }
.slide.sources ul { list-style: none; padding: 0; margin: 0; columns: 2; column-gap: 28px; }
.slide.sources li { font-size: 11.6px; line-height: 1.25; margin: 0 0 4px; overflow-wrap: anywhere; break-inside: avoid; }
.slide.sources p { font-size: 13px; color: var(--muted); margin: 0 0 6px; }
.slide.sources sup.fn { vertical-align: baseline; font-size: 1em; line-height: inherit; }
.slide.appx .footer, .slide.sources .footer { left: 56px; right: 56px; font-size: 13px; bottom: 14px; }
"""

FN_RE = re.compile(r"\[(S\d+)\]")
GAP_RE = re.compile(r"\[(needs source[^\]]*|confirm[^\]]*|Team name|Members)\]")
CLASS_RE = re.compile(r"^\s*<!--\s*class:\s*([\w-]+)\s*-->\s*$", re.M)
COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
SPLIT_RE = re.compile(r"^---\s*$", re.M)


def split_slides(text: str) -> list[tuple[str, str]]:
    slides = []
    for chunk in SPLIT_RE.split(text):
        m = CLASS_RE.search(chunk)
        cls = m.group(1) if m else "main"
        body = COMMENT_RE.sub("", chunk).strip()
        if body:
            slides.append((cls, body))
    return slides


def render_slide(md: markdown.Markdown, cls: str, body: str, idx: int, total: int) -> str:
    md.reset()
    inner = md.convert(body)
    inner = FN_RE.sub(r'<sup class="fn">[\1]</sup>', inner)
    inner = GAP_RE.sub(r'<span class="gap">[\1]</span>', inner)
    label = "Appendix · reference handout" if cls in ("appx", "sources") else "Helpline Hold Agent · Round 2"
    footer = f'<div class="footer"><span>{label}</span><span>{idx} / {total}</span></div>'
    return f'<section class="slide {html.escape(cls)}">\n{inner}\n{footer}\n</section>'


def build_html() -> tuple[str, list[str]]:
    slides = split_slides(SRC.read_text(encoding="utf-8"))
    md = markdown.Markdown(extensions=["tables", "md_in_html", "sane_lists"])
    sections = [render_slide(md, c, b, i + 1, len(slides)) for i, (c, b) in enumerate(slides)]
    doc = (
        '<!doctype html>\n<html lang="en"><head><meta charset="utf-8">'
        "<title>Helpline Hold Agent: talk deck</title>"
        f"<style>{CSS}</style></head><body>\n" + "\n".join(sections) + "\n</body></html>\n"
    )
    imgs = doc.lower().count("<img")
    if imgs > MAX_IMAGES:
        raise SystemExit(f"{imgs} images; at most {MAX_IMAGES} screenshots allowed")
    return doc, [c for c, _ in slides]


# Runs in the page. For every slide: overflow, body word counts, SVG labels, text smaller than the minimum.
INSPECT_JS = r"""
(minPx) => [...document.querySelectorAll('.slide')].map((s, i) => {
  const box = s.getBoundingClientRect();
  const limit = box.bottom - 46;  // keep clear of the footer
  let maxBottom = 0, maxRight = 0;
  s.querySelectorAll('*').forEach(el => {
    if (el.closest('.footer') || el.matches('.shot img')) return;  // screenshots are cropped by .shot
    const r = el.getBoundingClientRect();
    if (r.width === 0 && r.height === 0) return;
    maxBottom = Math.max(maxBottom, r.bottom);
    maxRight = Math.max(maxRight, r.right);
  });
  const words = t => (t.replace(/\[S\d+\]/g, ' ').match(/[\p{L}\p{N}₹][\p{L}\p{N}₹%.,'’\/+–−-]*/gu) || []).length;
  const clone = s.cloneNode(true);
  // The team byline is names, not prose, so it doesn't count against the word budget.
  clone.querySelectorAll('.footer, h1, .eyebrow, sup.fn, .src, .team').forEach(e => e.remove());
  // Diagrams: inline SVG and HTML box diagrams marked class="diagram".
  const svgText = [...clone.querySelectorAll('svg text, .diagram')].map(t => t.textContent).join(' ');
  clone.querySelectorAll('svg, .diagram').forEach(e => e.remove());
  const prose = clone.textContent;
  const labels = [...s.querySelectorAll('svg text')].map(t => t.textContent.trim()).filter(Boolean);
  const small = [];
  if (s.classList.contains('main') || s.classList.contains('title')) {
    const walker = document.createTreeWalker(s, NodeFilter.SHOW_TEXT);
    let n;
    while ((n = walker.nextNode())) {
      const el = n.parentElement;
      if (!n.textContent.trim() || el.closest('.footer, sup.fn, .src, .shot')) continue;
      let px = parseFloat(getComputedStyle(el).fontSize);
      const svg = el.closest('svg');
      if (svg && svg.viewBox && svg.viewBox.baseVal && svg.viewBox.baseVal.width) {
        px = px * svg.getBoundingClientRect().width / svg.viewBox.baseVal.width;
      }
      if (px < minPx - 0.5) small.push([n.textContent.trim().slice(0, 40), Math.round(px * 10) / 10]);
    }
  }
  return {
    n: i + 1, cls: s.className.replace('slide ', ''),
    title: (s.querySelector('h1') || {}).textContent || '',
    eyebrow: (s.querySelector('.eyebrow') || {}).textContent || '',
    prose_words: words(prose), diagram_words: words(svgText),
    labels, small,
    overflow_px: Math.max(0, Math.round(maxBottom - limit)),
    overflow_x_px: Math.max(0, Math.round(maxRight - box.right + 30)),
  };
})
"""


def render(classes: list[str], want_png: bool) -> list[dict]:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 720})
        page.goto(OUT_HTML.as_uri())
        page.wait_for_load_state("networkidle")
        page.emulate_media(media="print")
        info = page.evaluate(INSPECT_JS, MIN_MAIN_PX)
        page.pdf(path=str(OUT_PDF), width="13.333in", height="7.5in", print_background=True,
                 margin={"top": "0", "right": "0", "bottom": "0", "left": "0"}, prefer_css_page_size=True)
        if want_png:
            PNG_DIR.mkdir(exist_ok=True)
            for old in PNG_DIR.glob("slide-*.png"):
                old.unlink()
            page.emulate_media(media="screen")
            for i, el in enumerate(page.query_selector_all(".slide"), start=1):
                el.screenshot(path=str(PNG_DIR / f"slide-{i:02d}.png"))
        browser.close()
    return info


def main() -> None:
    doc, classes = build_html()
    OUT_HTML.write_text(doc, encoding="utf-8")
    print(f"wrote {OUT_HTML.name} ({len(classes)} slides)")
    info = render(classes, "--png" in sys.argv)
    REPORT.write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"wrote {OUT_PDF.name} ({OUT_PDF.stat().st_size / 1024:.0f} KB), {REPORT.name}")
    bad = 0
    for s in info:
        if s["overflow_px"] or s["overflow_x_px"]:
            print(f"WARNING: slide {s['n']} overflows by ~{s['overflow_px']}px down / {s['overflow_x_px']}px right",
                  file=sys.stderr)
            bad += 1
        for text, px in s["small"]:
            print(f"WARNING: slide {s['n']} text below {MIN_MAIN_PX}px ({px}px): {text!r}", file=sys.stderr)
            bad += 1
    if bad:
        sys.exit(1)


if __name__ == "__main__":
    main()
