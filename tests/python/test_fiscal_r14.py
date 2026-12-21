"""R14 for the public budgets (D-357): tools/brief_check.py fiscal_bundle_problems finds no problem in the committed
fiscal bundles and catches a changed value, a left-out caution, a value not in the source and a changed source; the
generated outputs' public-budgets figures are anchored to the fiscal bundle and pass; a document that shows a sum across
levels of government fails. Offline: reads committed files only."""

import importlib.util
import json
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("brief_check", ROOT / "tools/brief_check.py")
bc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bc)

REPORT = "docs/generated/outputs/pa-hb2185-state/report.html"


def _bundle_tree(tmp: Path, abbr: str = "ks", fips: str = "20") -> Path:
    (tmp / "validation/fiscal").mkdir(parents=True)
    shutil.copy(ROOT / f"validation/fiscal/fiscal_{fips}.json", tmp / f"validation/fiscal/fiscal_{fips}.json")
    d = tmp / "app/public/bundles" / abbr
    d.mkdir(parents=True)
    shutil.copy(ROOT / f"app/public/bundles/{abbr}/fiscal.json", d / "fiscal.json")
    return d / "fiscal.json"


def test_committed_fiscal_bundles_clean():
    probs, n, files = bc.fiscal_bundle_problems(ROOT)
    assert probs == []
    assert files == len(list((ROOT / "app/public/bundles").glob("*/fiscal.json"))) + len(list((ROOT / "app/public/bundles").glob("*/fiscal_districts/*.json"))) and n > 50000  # D-545: every state's bundle  # D-402: the district files are checked too; D-406: four states (New Hampshire added); five with Oklahoma (after D-415)


def test_changed_value_dropped_caution_and_extra_key_caught(tmp_path):
    p = _bundle_tree(tmp_path)
    doc = json.loads(p.read_text())
    doc["scenarios"]["current_law"]["state"]["annual_net_by_level_at_build_out"]["county"]["p50"] += 1
    doc["cautions"].pop(2)
    doc["scenarios"]["current_law"]["state"]["invented"] = {"p10": 1, "p50": 2, "p90": 3}
    del doc["scenarios"]["current_law"]["state"]["by_attribution"]
    p.write_text(json.dumps(doc))
    probs, _, _ = bc.fiscal_bundle_problems(tmp_path)
    assert any("annual_net_by_level_at_build_out/county/p50 differs" in x for x in probs)
    assert any("/cautions differs in length" in x for x in probs)
    assert any("/invented is not in the source" in x for x in probs)
    assert any("by_attribution is in the source but left out" in x for x in probs)


def test_changed_source_caught(tmp_path):
    p = _bundle_tree(tmp_path)
    src = tmp_path / "validation/fiscal/fiscal_20.json"
    src.write_text(src.read_text().replace('"draws": 2000', '"draws": 2001'))
    probs, _, _ = bc.fiscal_bundle_problems(tmp_path)
    assert any("SHA-256 differs" in x for x in probs)
    assert p.is_file()


def test_outputs_anchor_fiscal_figures_and_pass():
    raw = (ROOT / REPORT).read_text()
    meta = json.loads(re.search(r'name="glassbox-sources" content="([^"]+)"', raw).group(1).replace("&quot;", '"'))
    assert meta["fiscal"] == "app/public/bundles/pa/fiscal.json"
    assert raw.count('data-src="fiscal"') > 40
    cited: set = set()
    probs, n, _ = bc.check_text_file(ROOT, ROOT / REPORT, {}, cited=cited)
    assert probs == [] and n > 40
    assert bc.no_all_levels_net(REPORT, cited) == []


def test_a_sum_across_levels_or_a_changed_fiscal_figure_fails(tmp_path):
    for d in ("app/public/bundles", "knowledge/econ-style", "knowledge/traps"):
        (tmp_path / d).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / d).symlink_to(ROOT / d)
    (tmp_path / REPORT).parent.mkdir(parents=True, exist_ok=True)
    raw = (ROOT / REPORT).read_text()
    # Source titles may follow the rule. Change only the pointer, then only the visible figure.
    m = re.search(r'data-src="fiscal" data-path="(/scenarios/hb2185/state/annual_revenue_at_build_out/county/total/p50)" data-rule="sig3"[^>]*>([^<]+)<', raw)
    assert m
    total = "/scenarios/hb2185/state/annual_revenue_at_build_out/sum_across_levels_not_a_budget_result/p50"
    bad = raw[:m.start(1)] + total + raw[m.end(1):]
    (tmp_path / REPORT).write_text(bad)
    cited: set = set()
    probs, _, _ = bc.check_text_file(tmp_path, tmp_path / REPORT, {}, cited=cited)
    assert any(total in p and "is not" in p for p in probs)
    assert bc.no_all_levels_net(REPORT, cited)

    # Changing the amount with the correct citation must also fail on its own.
    (tmp_path / REPORT).write_text(raw[:m.start(2)] + "999" + raw[m.end(2):])
    probs, _, _ = bc.check_text_file(tmp_path, tmp_path / REPORT, {})
    assert any(m.group(1) in p and "is not" in p for p in probs)


def test_gross_net_missing_or_unordered_caught(tmp_path):
    p = _bundle_tree(tmp_path)
    src = tmp_path / "validation/fiscal/fiscal_20.json"
    doc = json.loads(src.read_text())
    sc = next(iter(doc["scenarios"].values()))
    del sc["state"]["by_attribution"]["gross"]["annual_net_at_build_out"]["school_district"]
    c = next(iter(sc["counties"].values()))["gross_reading"]["annual_net_at_build_out"]["county"]
    c["p10"], c["p90"] = c["p90"] + 1, c["p10"] - 1
    src.write_text(json.dumps(doc))
    import hashlib
    b = json.loads(p.read_text())
    b["_bundle"]["source"]["sha256"] = hashlib.sha256(src.read_bytes()).hexdigest()
    p.write_text(json.dumps(b))
    probs, _, _ = bc.fiscal_bundle_problems(tmp_path)
    assert any("by_attribution/gross/annual_net_at_build_out is missing" in x for x in probs)
    assert any("gross_reading/annual_net_at_build_out/county is not ordered" in x for x in probs)
