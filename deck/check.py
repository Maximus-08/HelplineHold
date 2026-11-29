"""Check deck/deck.pdf against the Round 2 deck gates (text-only judging).

Usage:
    uv run --with pypdf python deck/check.py [path/to/deck.pdf]

Passes only if: page count <= 30, size <= 10 MB, no images, every pillar title,
key number and provider name appears in the extracted text. Also lists any
unfilled [needs source] / [confirm] / [Team name] / [Members] slots as warnings.
"""

from __future__ import annotations

import re
import sys
import unicodedata
from pathlib import Path

from pypdf import PdfReader

PDF = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent / "deck.pdf"
MAX_PAGES = 30
MAX_BYTES = 10 * 1024 * 1024

PILLARS = [
    "Problem & solution",
    "Addressable market",
    "Third-party dependencies (voice providers, models, APIs)",
    "Go-to-market",
]
NUMBERS = ["₹0.49/min", "₹0.38/min", "₹31.32", "₹16.50", "−47 %", "₹17.64", "₹2.82", "₹13.68",
           "$0.0048/min", "$0.0699", "$0.0044"]
PROVIDERS = ["Plivo", "Twilio", "Exotel", "Sarvam", "Deepgram", "Claude Haiku 5.5",
             "Web Speech", "Silero VAD", "faster-whisper", "Wispr Flow", "Google STT"]
SLIDES_EXPECTED = ["Cost per call", "Real vs simulated", "Safety guardrails", "Sources"]


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s)
    s = s.replace("−", "-").replace("–", "-").replace("‑", "-")
    s = s.replace(" ", " ").replace(" ", " ")
    return re.sub(r"\s+", " ", s)


def main() -> int:
    failures: list[str] = []
    size = PDF.stat().st_size
    reader = PdfReader(str(PDF))
    pages = len(reader.pages)
    text = "\n".join(p.extract_text() or "" for p in reader.pages)
    flat = norm(text)
    images = sum(len(p.images) for p in reader.pages)

    print(f"file: {PDF}  pages: {pages}  size: {size / 1024:.0f} KB  images: {images}")
    if pages > MAX_PAGES:
        failures.append(f"{pages} pages > {MAX_PAGES}")
    if size > MAX_BYTES:
        failures.append(f"size {size} > 10 MB")
    if images:
        failures.append(f"{images} embedded images (judges read text only)")

    for group, items in (("pillar title", PILLARS), ("number", NUMBERS),
                         ("provider", PROVIDERS), ("slide", SLIDES_EXPECTED)):
        for item in items:
            ok = norm(item) in flat
            print(f"  [{'ok' if ok else 'MISSING'}] {group}: {item}")
            if not ok:
                failures.append(f"missing {group}: {item}")

    gaps = sorted(set(re.findall(r"\[(needs source:[^\]]*|confirm[^\]]*|Team name|Members)\]", flat)))
    if gaps:
        print(f"\nWARNING: {len(gaps)} unfilled slot(s) still in the deck:")
        for g in gaps:
            print(f"  - [{g}]")

    if failures:
        print("\nFAIL:\n  " + "\n  ".join(failures))
        return 1
    print("\nPASS: all hard checks")
    return 0


if __name__ == "__main__":
    sys.exit(main())
