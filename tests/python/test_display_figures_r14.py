"""R14 for the figures shown beside ranges that no other bundle carries (D-360): the committed
app/public/bundles/display_figures.json passes; a changed figure, a changed source or an unlisted source fails."""

import importlib.util
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("brief_check", ROOT / "tools/brief_check.py")
bc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bc)


def _tree(tmp_path: Path) -> Path:
    for rel in (bc.DISPLAY_FIGURES, *bc.DISPLAY_FIGURE_SOURCES):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, tmp_path / rel)
    return tmp_path


def test_committed_display_figures_pass():
    p, n = bc.display_figures_problems(ROOT)
    assert p == []
    assert n == 31  # D-429: plus the earlier model version's three medians; D-480: the measured back-test hit rates and the fee response; D-486: the all-origins statewide coverage; D-535: the eleven calm-and-bust shares and counts


def test_a_changed_value_fails(tmp_path):
    """D-480: the numeric value the app anchors must equal its source too, not only the printed text."""
    root = _tree(tmp_path)
    p = root / bc.DISPLAY_FIGURES
    doc = json.loads(p.read_text())
    doc["figures"]["fee_response_p50"]["value"] = 1.6
    p.write_text(json.dumps(doc))
    probs, _ = bc.display_figures_problems(root)
    assert any("fee_response_p50" in x for x in probs)


def test_the_figures_are_the_disclosed_ones():
    doc = json.loads((ROOT / bc.DISPLAY_FIGURES).read_text())
    f = {k: v["text"] for k, v in doc["figures"].items()}
    # the same rounding the answer bundles' sensitivity and alternative-estimate notes print
    rules = json.loads((ROOT / "app/display_rules.json").read_text())["confidence"]["validation"]["mechanisms"]["missing_middle"]
    assert f"HB 2185 near {f['census_basis_pa_hb2185']}" in rules["sensitivity_note"]
    assert f"PA missing middle near {f['census_basis_pa_middle']}" in rules["sensitivity_note"]
    assert f"about {f['retuned_pa_middle']} homes" in rules["alternative_estimate"]["42"]
    assert f"about {f['retuned_nh_middle']} homes" in rules["alternative_estimate"]["33"]
    # the bust-window coverage as the weaknesses record states it
    weak = (ROOT / "docs/WEAKNESSES.md").read_text()
    for k in ("bust_state_y1_5", "bust_state_y2_6", "bust_county_y1_5", "bust_county_y2_6"):
        assert f">{f[k]}</span>" in weak, k


def test_a_changed_figure_fails(tmp_path):
    root = _tree(tmp_path)
    p = root / bc.DISPLAY_FIGURES
    doc = json.loads(p.read_text())
    doc["figures"]["census_basis_pa_hb2185"]["text"] = "1,400"
    p.write_text(json.dumps(doc))
    probs, _ = bc.display_figures_problems(root)
    assert any("census_basis_pa_hb2185" in x for x in probs)


def test_a_changed_or_unlisted_source_fails(tmp_path):
    root = _tree(tmp_path)
    src = root / "validation/revision1/sensitivity.json"
    src.write_text(src.read_text() + " ")
    probs, _ = bc.display_figures_problems(root)
    assert any("SHA-256 differs" in x for x in probs)
    p = root / bc.DISPLAY_FIGURES
    doc = json.loads(p.read_text())
    doc["sources"]["sens"]["path"] = "docs/WEAKNESSES.md"
    p.write_text(json.dumps(doc))
    probs, _ = bc.display_figures_problems(root)
    assert any("not a listed committed record" in x for x in probs)
