"""Five Lenses sections in the committed full briefs (D-237, D-244): grouped lists render their items (no empty
separators), the mapping is labelled the project mapping, and nothing still reads as awaiting approval."""

from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]


def plain(text: str) -> str:
    return re.sub(r"<[^>]+>", "", text)


def test_lens_sections_render_their_lists_and_approved_mapping():
    fulls = sorted((ROOT / "docs/generated").glob("*/full.md"))
    assert fulls
    for f in fulls:
        t = plain(f.read_text())
        if "## Five Lenses" not in t:
            continue
        sec = t.split("## Five Lenses", 1)[1].split("\n## ", 1)[0]
        assert "; ;" not in sec and ": ;" not in sec and ": ." not in sec, f
        assert "proposed mapping" not in sec and "awaiting review" not in sec, f
        if "What would change it" in sec:
            assert "project mapping" in sec, f
