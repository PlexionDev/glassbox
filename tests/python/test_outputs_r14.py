"""R14 for the dashboard's generated outputs (Phase I, D-352): the committed samples in docs/generated/outputs pass with
every digit anchored to the app bundles; a changed figure, a changed quoted string, a bare digit or a bill number outside
its literal list each fails; str_plain quotes a stored string with its dashes in words and nothing else."""

import importlib.util
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("brief_check", ROOT / "tools/brief_check.py")
bc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bc)

SAMPLE = "docs/generated/outputs/pa-hb2185-house-012/report.html"


def _tree(tmp_path: Path) -> Path:
    for d in ("app/public/bundles", "knowledge/econ-style", "knowledge/traps"):
        (tmp_path / d).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / d).symlink_to(ROOT / d)
    (tmp_path / SAMPLE).parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(ROOT / SAMPLE, tmp_path / SAMPLE)
    return tmp_path


def _check(root: Path) -> tuple[list[str], int]:
    p, n, _ = bc.check_text_file(root, root / SAMPLE, {})
    return p, n


def test_committed_samples_pass():
    samples = sorted((ROOT / "docs/generated/outputs").rglob("*.html"))
    assert len(samples) == 48
    for s in samples:
        p, n, _ = bc.check_text_file(ROOT, s, {})
        assert p == [], (s, p[:3])
        assert n >= 3, s


def test_a_changed_figure_or_quote_fails(tmp_path):
    root = _tree(tmp_path)
    assert _check(root)[0] == []
    html = (root / SAMPLE).read_text()
    # Locate the visible text even when a source title follows the rule.
    i = html.index(">", html.index('data-rule="int"')) + 1
    j = html.index("<", i)
    bad = html[:i] + ("9" if html[i:j] != "9" else "8") + html[j:]
    (root / SAMPLE).write_text(bad)
    assert any("is not" in p for p in _check(root)[0])
    i = html.index(">", html.index('data-rule="str_plain"')) + 1
    (root / SAMPLE).write_text(html[:i] + "Edited: " + html[i:])
    assert any("dashes in words" in p for p in _check(root)[0])


def test_a_bare_digit_or_unlisted_bill_fails(tmp_path):
    root = _tree(tmp_path)
    html = (root / SAMPLE).read_text()
    (root / SAMPLE).write_text(html.replace("</main>", "<p>about 500 more homes</p></main>"))
    assert any("number without an anchor" in p for p in _check(root)[0])
    (root / SAMPLE).write_text(html.replace("</main>", '<p><span class="k" data-lit="bill">HB 9999</span></p></main>'))
    assert any("not an allowed 'bill' literal" in p for p in _check(root)[0])


def test_str_plain_rule():
    assert bc.check_rule("str_plain", "2 to 4 unit buildings", "2–4 unit buildings", pointer="/choices/2/headline_caution") is None
    assert bc.check_rule("str_plain", "Bottleneck: Rules, No deadline.", "Bottleneck: Rules — No deadline.", pointer="/choices/0/lenses/bottleneck") is None
    assert bc.check_rule("str_plain", "2–4 unit", "2–4 unit", pointer="/choices/2/headline_caution") is not None
    assert bc.check_rule("str_plain", "plan 2040", "plan 2040", pointer="/x/unlisted_field") is not None
    assert bc.check_rule("str_plain", "mm_u2", "mm_u2", pointer="/variants/mm_u2_x/lever_settings/3/id") is None
