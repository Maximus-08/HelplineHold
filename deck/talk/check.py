"""Check deck/talk/talk.pdf against the Round 2 deck gates (judged on the PDF's text only).

Usage (after build.py):
    uv run --with pypdf python deck/talk/check.py [path/to/talk.pdf]

Hard checks: <= 30 pages, <= 10 MB, <= 3 embedded images, the four pillar titles, key numbers,
provider names, appendix slide titles, and every SVG diagram label extractable from its own page.
Also prints per-slide word counts (from talk.report.json, written by build.py) and fails if a
presented slide's prose exceeds the word budget or has text below the minimum size.
Unfilled [needs source] / [confirm] / [Team name] / [Members] slots are listed as warnings.
"""

from __future__ import annotations

import json
import re
import sys
import unicodedata
from pathlib import Path

from pypdf import PdfReader

HERE = Path(__file__).resolve().parent
PDF = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "talk.pdf"
REPORT = HERE / "talk.report.json"
MAX_PAGES = 30
MAX_BYTES = 10 * 1024 * 1024
MAX_IMAGES = 3
WORD_BUDGET = 25  # prose words on a presented slide (title, section label, sources, diagram labels excluded)

PILLARS = [
    "Problem & solution",
    "Addressable market",
    "Third-party dependencies (voice providers, models, APIs)",
    "Go-to-market",
]
NUMBERS = ["₹0.49/min", "₹0.38/min", "₹31.32", "₹16.50", "−47 %", "₹17.64", "₹2.82", "₹13.68",
           "$0.0048/min", "$0.0699", "$0.0044", "15 billion", "31,179", "57 %",
           "3 / 3", "406", "87", "0.80", "53 %", "3.8 s", "10.8 s"]
PROVIDERS = ["Plivo", "Twilio", "Exotel", "Sarvam", "Deepgram", "Claude Haiku 5.5",
             "Web Speech", "Silero VAD", "faster-whisper", "Wispr Flow", "Google STT", "Kokoro-82M"]
SLIDES_EXPECTED = ["Cost per call", "Real vs simulated", "Safety guardrails", "Contributions",
                   "Appendix", "Sources", "NAVIGATING", "HOLD", "AUTH_WALL", "HANDOFF"]


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s)
    s = s.replace("−", "-").replace("–", "-").replace("‑", "-")
    s = s.replace(" ", " ").replace(" ", " ")
    return re.sub(r"\s+", " ", s)


def main() -> int:
    failures: list[str] = []
    size = PDF.stat().st_size
    reader = PdfReader(str(PDF))
    pages = [norm(p.extract_text() or "") for p in reader.pages]
    flat = " ".join(pages)
    images = sum(len(p.images) for p in reader.pages)

    print(f"file: {PDF}  pages: {len(pages)}  size: {size / 1024:.0f} KB  images: {images}")
    if len(pages) > MAX_PAGES:
        failures.append(f"{len(pages)} pages > {MAX_PAGES}")
    if size > MAX_BYTES:
        failures.append(f"size {size} > 10 MB")
    if images > MAX_IMAGES:
        failures.append(f"{images} embedded images > {MAX_IMAGES}")

    for group, items in (("pillar title", PILLARS), ("number", NUMBERS),
                         ("provider", PROVIDERS), ("slide/label", SLIDES_EXPECTED)):
        missing = [i for i in items if norm(i) not in flat]
        print(f"  [{'ok' if not missing else 'MISSING'}] {group}s: {len(items) - len(missing)}/{len(items)}"
              + (f"  missing: {missing}" if missing else ""))
        failures += [f"missing {group}: {m}" for m in missing]

    # Pillar titles must be slide titles or section labels, not just words in a sentence.
    if REPORT.exists():
        report = json.loads(REPORT.read_text(encoding="utf-8"))
        heads = [norm(s["title"]) + " | " + norm(s["eyebrow"]) for s in report]
        for p in PILLARS:
            hits = [s["n"] for s, h in zip(report, heads) if norm(p) in h]
            print(f"  pillar '{p}' heads slides {hits}")
            if not hits:
                failures.append(f"pillar title not used as a slide title: {p}")

        # Diagram labels must be in the text layer of their own page.
        lab_total = lab_bad = 0
        for s in report:
            page = pages[s["n"] - 1]
            for lab in s["labels"]:
                lab_total += 1
                if norm(lab) not in page:
                    lab_bad += 1
                    failures.append(f"slide {s['n']}: diagram label not extractable: {lab!r}")
        print(f"  [{'ok' if not lab_bad else 'FAIL'}] SVG diagram labels extractable: {lab_total - lab_bad}/{lab_total}")

        print("\n  slide  layout   prose  diagram  title")
        for s in report:
            presented = s["cls"] in ("main", "title")
            flag = ""
            if presented and s["prose_words"] > WORD_BUDGET:
                flag = f"  <-- over {WORD_BUDGET}"
                failures.append(f"slide {s['n']}: {s['prose_words']} prose words > {WORD_BUDGET}")
            if s["small"]:
                flag += f"  <-- small text {s['small']}"
                failures.append(f"slide {s['n']}: text below minimum size")
            if s["overflow_px"] or s["overflow_x_px"]:
                flag += "  <-- overflow"
                failures.append(f"slide {s['n']}: overflow")
            words = f"{s['prose_words']:>5}  {s['diagram_words']:>7}" if presented else "    -        -"
            print(f"  {s['n']:>5}  {s['cls']:<7} {words}  {s['title'][:70]}{flag}")
    else:
        failures.append("talk.report.json missing: run build.py first")

    gaps = sorted(set(re.findall(r"\[(needs source[^\]]*|confirm[^\]]*|Team name|Members)\]", flat)))
    if gaps:
        print(f"\nWARNING: {len(gaps)} unfilled slot(s) still in the deck (kept visible on purpose):")
        for g in gaps:
            print(f"  - [{g}]")

    if failures:
        print("\nFAIL:\n  " + "\n  ".join(failures))
        return 1
    print("\nPASS: all hard checks")
    return 0


if __name__ == "__main__":
    sys.exit(main())
