"""The layout of a Pennsylvania fiscal note, read from published notes (the housing impact note follows it).

What:   fetches a few fiscal notes the House Appropriations Committee published on palegis.us, through
        pipeline.http.open_url (so pipeline/source_access.py checks terms and robots first; a refusal is final),
        extracts their text with pypdf, and records, for each note, its URL, SHA-256, the date read and the section
        heads in the order they appear. Writes validation/fiscal_note_layout.json, which
        app/scripts/build-fiscal-notes.ts copies into the app bundle and tests/app/fiscal-note.test.ts checks the
        note's order against. Nothing else is kept: no note text is stored.
Run:    uv run --frozen python tools/fiscal_note_layout.py
"""

from __future__ import annotations

import datetime as dt
import hashlib
import io
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pipeline import http  # noqa: E402

NOTES = [
    ("https://www.palegis.us/WU01/LI/BI/FN/2025/0/HB2186P3373.pdf", "House fiscal note on HB 2186, printer's number 3373"),
    ("https://www.palegis.us/WU01/LI/BI/FN/2025/0/SB0160P0529.pdf", "House fiscal note on SB 160, printer's number 529 (as amended)"),
    ("https://www.palegis.us/WU01/LI/BI/FN/2025/0/SB0160P1309.pdf", "House fiscal note on SB 160, printer's number 1309"),
]
# the heads a Pennsylvania fiscal note carries, in the order the published notes give them
HEADS = ["COMMITTEE ON APPROPRIATIONS", "FISCAL NOTE", "BILL NO.", "PRINTER'S NO.", "PRIME SPONSOR:", "SUMMARY:", "ANALYSIS:", "FISCAL IMPACT:", "PREPARED BY:", "DATE:"]
OUT = ROOT / "validation" / "fiscal_note_layout.json"


def heads_in_order(text: str) -> list[str]:
    t = text.replace("’", "'")
    found = []
    for h in HEADS:
        m = re.search(re.escape(h), t)
        if m:
            found.append((m.start(), h))
    return [h for _, h in sorted(found)]


def main() -> None:
    from pypdf import PdfReader

    rows = []
    for url, what in NOTES:
        with http.open_url(url, timeout=60) as r:
            data = r.read()
        text = "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(data)).pages)
        rows.append({"url": url, "what": what, "sha256": hashlib.sha256(data).hexdigest(), "read": dt.date.today().isoformat(), "heads": heads_in_order(text)})
    OUT.write_text(json.dumps({"about": __doc__.split("\n\n")[0].strip(), "heads": HEADS, "notes": rows}, indent=1) + "\n")
    for r in rows:
        print(r["url"], r["sha256"][:12], " > ".join(r["heads"]))


if __name__ == "__main__":
    main()
