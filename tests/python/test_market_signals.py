"""Market conditions now (D-359; pipeline/market_signals.py, tools/brief_check.py market_bundle_problems).

The committed bundle is exactly what `make data` rebuilds from the committed extracts; the splice keeps each later survey
series from its first quarter and drops suppressed values; every number in the bundle is checked against the extracts
(R14), and a changed value, a figure in the plain words, or any field or phrase tying a signal to an economy fails.
No network; reads committed files only.
"""

import copy
import json
import shutil
from pathlib import Path

import yaml

from pipeline import market_signals as M
from tools import brief_check as B

ROOT = Path(__file__).resolve().parents[2]


def test_committed_bundle_is_the_rebuild_of_the_committed_extracts():
    assert (ROOT / "app/public/bundles/market.json").read_text() == M.bundle_text(M.bundle_doc()), \
        "run: uv run python -m pipeline.market_signals build"


def test_extracts_are_small_and_under_data_sample():
    for p in (M.SLOOS_EXTRACT, M.NRS_EXTRACT):
        assert p.is_file() and p.stat().st_size < 100_000
        assert p.relative_to(ROOT).as_posix().startswith("data/sample/market_signals/")


def test_splice_starts_each_later_series_at_its_first_quarter_and_drops_suppressed_values():
    def series(name, obs):
        return f'<kf:Series SERIES_NAME="{name}" UNIT="Percentage">' + "".join(
            f'<frb:Obs OBS_STATUS="A" OBS_VALUE="{v}" TIME_PERIOD="{d}" />' for d, v in obs) + "</kf:Series>"
    xml = "".join([
        series("H0.SUBLPDHMS_N.Q", [("2006-12-31", "1.9"), ("2007-03-31", "16.4"), ("2007-06-30", "99.0")]),
        series("SUBLPDHMSP_N.Q", [("2007-06-30", "15.1"), ("2014-12-31", "-9999")]),
        series("SUBLPDHMSE_N.Q", [("2015-03-31", "-12.5")]),
        series("SUBLPDRCS_N.Q", [("1989-12-31", "5.0"), ("2013-09-30", "-19.2"), ("2013-12-31", "77.0")]),
        series("SUBLPDRCSC_N.Q", [("2013-12-31", "-25.9")]),
    ])
    rows = M.sloos_rows(xml)
    got = [(r["signal"], r["quarter"], r["series"], r["value"]) for r in rows]
    assert got == [
        ("construction", "2013 Q3", "SUBLPDRCS_N.Q", -19.2), ("construction", "2013 Q4", "SUBLPDRCSC_N.Q", -25.9),
        ("mortgage", "2006 Q4", "H0.SUBLPDHMS_N.Q", 1.9), ("mortgage", "2007 Q1", "H0.SUBLPDHMS_N.Q", 16.4),
        ("mortgage", "2007 Q2", "SUBLPDHMSP_N.Q", 15.1), ("mortgage", "2015 Q1", "SUBLPDHMSE_N.Q", -12.5),
    ]


def test_sources_are_registered_market_only_with_open_terms_and_never_fred():
    reg = {s["id"]: s for s in yaml.safe_load((ROOT / "pipeline/sources.yaml").read_text())["sources"]}
    for sid, (url, _name) in M.FILES.items():
        s = reg[sid]
        assert s.get("market_only") is True and s["url"] == url and s["license_status"] == "ok"
        assert s["url"].startswith(("https://www.federalreserve.gov/", "https://www.census.gov/"))
    assert all("stlouisfed" not in json.dumps(v) for v in M.SOURCES.values())
    from pipeline.run import load_sources
    assert not any(s.get("market_only") for s in load_sources())


def test_r14_market_bundle_has_no_problems_and_checks_every_number():
    probs, n = B.market_bundle_problems(ROOT)
    assert probs == []
    doc = json.loads((ROOT / B.MARKET_BUNDLE).read_text())
    assert n == sum(len(s["history"]) + 1 for s in doc["signals"]) > 500


def _tree(tmp_path: Path, doc: dict) -> Path:
    (tmp_path / "app/public/bundles").mkdir(parents=True)
    shutil.copytree(ROOT / "data/sample/market_signals", tmp_path / "data/sample/market_signals")
    (tmp_path / B.MARKET_BUNDLE).write_text(json.dumps(doc))
    return tmp_path


def test_r14_market_check_fails_on_changed_numbers_figures_in_words_and_economy_mapping(tmp_path):
    base = json.loads((ROOT / B.MARKET_BUNDLE).read_text())
    cases = []
    d = copy.deepcopy(base); d["signals"][0]["latest"]["value"] += 0.1; cases.append(("latest", d))
    d = copy.deepcopy(base); d["signals"][2]["history"][5][1] = 99.0; cases.append(("history", d))
    d = copy.deepcopy(base); d["signals"][1]["meaning"] += " Readings above 20 have come before falls."; cases.append(("figure", d))
    d = copy.deepcopy(base); d["signals"][0]["economy"] = "downturn"; cases.append(("economy key", d))
    d = copy.deepcopy(base); d["about"] += " The model expects a downturn."; cases.append(("economy words", d))
    d = copy.deepcopy(base); d["caution"] = "Context."; cases.append(("caution", d))
    d = copy.deepcopy(base); d["_bundle"]["used_in_estimates"] = True; cases.append(("used", d))
    for i, (what, doc) in enumerate(cases):
        probs, _ = B.market_bundle_problems(_tree(tmp_path / str(i), doc))
        assert probs, what


def test_plain_words_are_neutral_without_dashes_or_banned_words():
    doc = json.loads((ROOT / B.MARKET_BUNDLE).read_text())
    texts = [doc[k] for k in B.MARKET_PROSE] + [s[k] for s in doc["signals"] for k in B.MARKET_SIGNAL_PROSE]
    # the copy guide's words (Rules Gate R19 holds the full list), plus advice words: the panel informs, never recommends
    banned = ("engine", "predict", "algorithm", "smart", "proprietary", "guarantee", "magic", "black box", "ai-powered",
              "recommend", "should")
    for t in texts:
        assert "–" not in t and "—" not in t
        assert not any(b in t.lower() for b in banned), t
    assert "not a forecast" in doc["caution"] and "2006" in doc["caution"]


def test_r14_allows_the_same_as_typical_note_reference():
    note = (ROOT / "app/lib/market.ts").read_text()
    # D-396: the code is no longer on screen (the sources view lists D-173); the reference stays allowed for R14
    assert "own stress path (D-173)." not in note
    assert B.literal_ok("ref", "D-173")
