"""Brief generator and number validator (D-170; Rules Gate R14).

- The validator passes a correct brief and fails a deliberately wrong number, a number without an anchor, a
  literal outside its listed kind, a missing JSON path, too many significant figures, a source outside the
  committed run files, and a title that differs from the heading.
- The committed docs/generated/ tree passes the validator, and rendering again from the committed run files
  reproduces it byte for byte (text, tables and run files cannot drift apart).
- Tampering one number in a committed brief fails the validator.
- The generator refuses no-inspection states before opening any run file, and rejects digits in template text.
No network; reads committed files only.
"""

import importlib.util
import json
import shutil
from pathlib import Path

import pytest

from pipeline import briefs

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("brief_check", ROOT / "tools/brief_check.py")
bc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bc)

RUN = {
    "run_id": "abc123def456",
    "scenarios": [{"increment_vs_baseline": {"five_year_total": {"p10": 2077, "p50": 3655, "p90": 6192,
                                                                 "quantiles": {"p05": 1754, "p95": 6985}}}}],
    "baseline": {"five_year_total": {"p50": 138620}},
    "pins": {"factor_0.65": 3554},
    "key/with slash": 0.4293,
    "model_code_sha256": "f6da0674e802548a",
    "pins_note": "factor 0.65",
}
SRC = '{"run": "docs/generated/runs/t.json"}'


def span(path: str, text: str, rule: str = "sig2", **extra) -> str:
    more = "".join(f' data-{k.replace("_", "-")}="{v}"' for k, v in extra.items())
    return f'<span class="n" data-src="run" data-path="{path}" data-rule="{rule}"{more}>{text}</span>'


def html_doc(body: str, title: str = "T") -> str:
    return (f"<!doctype html><html><head><meta name=\"glassbox-sources\" content='{SRC}'><title>{title}</title></head>"
            f"<body><main><h1>{title}</h1>{body}</main></body></html>")


GOOD = (f"<p>An estimated {span('/scenarios/0/increment_vs_baseline/five_year_total/p10', '2,100')}–"
        f"{span('/scenarios/0/increment_vs_baseline/five_year_total/p90', '6,200')} homes "
        f"(<span class=\"k\" data-lit=\"interval\">80%</span> range; central "
        f"{span('/scenarios/0/increment_vs_baseline/five_year_total/p50', '3,700')}), "
        f"{span('/scenarios/0/increment_vs_baseline/five_year_total/p50', '2.6%', 'pct_of', path2='/baseline/five_year_total/p50', dp=1)} of current law. "
        f"Odds: {span('/scenarios/0/increment_vs_baseline/five_year_total/quantiles/p05', '19 in 20', 'odds_q')}. "
        f"Factor {span('/pins/factor_0.65', '0.65', 'keynum')} gives {span('/pins/factor_0.65', '3,600')}; "
        f"rate {span('/key~1with slash', '0.43', 'dp2')}; run <code>{span('/run_id', 'abc123def456', 'str')}</code>, "
        f"code {span('/model_code_sha256', 'f6da0674e8', 'prefix')}.</p>")


def tree(tmp_path: Path, body: str, title: str = "T", name: str = "brief.html") -> Path:
    (tmp_path / "docs/generated/runs").mkdir(parents=True)
    (tmp_path / "docs/generated/runs/t.json").write_text(json.dumps(RUN))
    (tmp_path / "docs/generated/x").mkdir()
    (tmp_path / f"docs/generated/x/{name}").write_text(html_doc(body, title) if name.endswith(".html") else body)
    return tmp_path


def problems(root: Path) -> list[str]:
    return bc.check_tree(root)[0]


def test_correct_brief_passes(tmp_path):
    root = tree(tmp_path, GOOD)
    assert problems(root) == []
    assert bc.check_tree(root)[1]["numbers"] == 10


def test_deliberately_wrong_number_fails(tmp_path):
    root = tree(tmp_path, GOOD.replace(">3,700<", ">3,800<", 1))
    found = problems(root)
    assert len(found) == 1 and "is not 3655" in found[0]


@pytest.mark.parametrize("bad, why", [
    (GOOD + "<p>About 12,000 more.</p>", "number without an anchor"),
    (GOOD.replace('data-lit="interval">80%', 'data-lit="interval">90%'), "not an allowed 'interval' literal"),
    (GOOD.replace("/pins/factor_0.65", "/pins/factor_0.7", 1), "path not in the source"),
    (GOOD.replace(">3,700<", ">3,655<", 1), "more than 2 significant figures"),
    (GOOD.replace(">19 in 20<", ">9 in 10<"), "odds"),
    (GOOD.replace(">2.6%<", ">2.7%<"), "%"),
    (GOOD.replace(">abc123def456<", ">abc123def457<"), "!= value"),
    (GOOD.replace(">0.65<", ">0.6<"), "key number"),
    (GOOD + span("/pins_note", "factor 0.65", "str"), "not a listed quote field"),
    (GOOD + span("/run_id", "abc123de", "prefix"), "checksums and timestamps only"),
    (GOOD.replace(">3,700<", ">3,700%<", 1), "unit signs"),
])
def test_validator_failures(tmp_path, bad, why):
    found = problems(tree(tmp_path, bad))
    assert found and any(why in p for p in found), found


def test_source_outside_committed_runs_fails(tmp_path):
    root = tree(tmp_path, GOOD)
    page = root / "docs/generated/x/brief.html"
    page.write_text(page.read_text().replace("docs/generated/runs/t.json", "outputs/run_42.json"))
    assert any("not a committed run extract" in p for p in problems(root))


def test_title_must_match_heading(tmp_path):
    root = tree(tmp_path, GOOD)
    page = root / "docs/generated/x/brief.html"
    page.write_text(page.read_text().replace("<title>T</title>", "<title>Other</title>"))
    assert any("differs from the h1" in p for p in problems(root))


def test_markdown_link_targets_are_not_numbers(tmp_path):
    body = GOOD.removeprefix("<p>").removesuffix("</p>")
    md = f"<!-- glassbox-sources: {SRC} -->\n# T\n\n{body}\n\nSee [the bill](https://example.org/bills/2025/sb1346).\n"
    assert problems(tree(tmp_path, md, name="brief.md")) == []
    md_bad = md + "\nAbout 3,700 homes.\n"
    assert any("without an anchor" in p for p in problems(tree(tmp_path / "b", md_bad, name="brief.md")))


def test_markdown_raw_tags_fail(tmp_path):
    md = f"<!-- glassbox-sources: {SRC} -->\n# T\n\nUse --set <id>=<value>.\n"
    assert any("tag <id>" in p for p in problems(tree(tmp_path, md, name="brief.md")))


def test_rules():
    assert bc.check_rule("sig2", "1,000", 995) is None
    assert bc.check_rule("sig2", "990", 995) is None          # within half a unit of the second figure
    assert bc.check_rule("sig2", "1,100", 995) is not None
    assert bc.check_rule("sig2", "0", 0) is None
    assert bc.check_rule("sig2", "0.45", 0.4523) is None
    assert bc.check_rule("int", "67", 67) is None and bc.check_rule("int", "67.0", 67) is not None
    assert bc.check_rule("exact", "2027", 2027) is None and bc.check_rule("exact", "2,027", 2027) is None
    assert bc.check_rule("dp1", "4.3", 4.293) is None and bc.check_rule("dp1", "4.29", 4.293) is not None
    assert bc.check_rule("pct", "17%", 0.17) is None
    assert bc.check_rule("pct_under_log", "17%", 0.184) is None and bc.check_rule("pct_under_log", "18%", 0.184) is not None
    assert bc.check_rule("pct_over_log", "22%", -0.2) is None and bc.check_rule("pct_under_log", "0%", 0.0) is None
    assert bc.check_rule("odds_qle", "1 in 2", 0, pointer="/q/p50") is None
    assert bc.check_rule("str", "x", 5) is not None


CYC = {"windows": {"e058_existing": {"overall": {"median_signed_log_error": 0.184}},
                   "expansion": {"overall": {"median_signed_log_error": 0.188}},
                   "full_cycle": {"overall": {"median_signed_log_error": 0.0}}}}


def cyc_span(path: str, text: str) -> str:
    return f'<span class="n" data-src="cycle" data-path="{path}" data-rule="pct_under_log">{text}</span>'


def test_bias_disclosure_needs_both_figures(tmp_path):
    """Paul (2026-10-19): a file that discloses the baseline bias shows the expansion-period and the full-cycle figure."""
    exp_ = cyc_span("/windows/e058_existing/overall/median_signed_log_error", "17%")
    full = cyc_span("/windows/full_cycle/overall/median_signed_log_error", "0%")
    src = '{"cycle": "validation/baseline_cycle_bias.json"}'
    other = cyc_span("/windows/expansion/overall/median_signed_log_error", "17%")
    for k, (body, ok) in enumerate(((f"<p>{exp_} and {full}</p>", True), (f"<p>{exp_} only</p>", False), (f"<p>{other} only</p>", False))):
        root = tmp_path / str(k)
        (root / "validation").mkdir(parents=True)
        (root / "validation/baseline_cycle_bias.json").write_text(json.dumps(CYC))
        (root / "docs/generated/x").mkdir(parents=True)
        (root / "docs/generated/x/brief.html").write_text(html_doc(body).replace(SRC, src))
        found = problems(root)
        assert (found == []) if ok else any("both the expansion-period and the full-cycle" in p for p in found), found


def test_anchored_docs_check_anchors_but_not_bare_digits(tmp_path):
    exp_ = cyc_span("/windows/e058_existing/overall/median_signed_log_error", "17%")
    full = cyc_span("/windows/full_cycle/overall/median_signed_log_error", "0%")
    root = tmp_path
    (root / "validation").mkdir()
    (root / "validation/baseline_cycle_bias.json").write_text(json.dumps(CYC))
    (root / "docs").mkdir()
    head = '<!-- glassbox-sources: {"cycle": "validation/baseline_cycle_bias.json"} -->\n# T\n\nSee D-176 (2026) and <id>: '
    doc = root / bc.ANCHORED_DOCS[0]
    doc.write_text(head + f"{exp_}, {full}.\n")
    assert problems(root) == []
    doc.write_text(head + f"{exp_.replace('>17%<', '>21%<')}, {full}.\n")
    assert any("!= 16.8%" in p for p in problems(root))
    doc.write_text(head + "about 17% and 0%.\n")
    assert any("both the expansion-period" in p for p in problems(root))


def test_deliverable_docs_are_checked():
    found, stats = bc.check_tree(ROOT)
    assert all((ROOT / d).is_file() for d in bc.CHECKED_DOCS + bc.ANCHORED_DOCS)
    assert found == [], found[:10]


# --------------------------------------------------------------------------- the committed tree


def test_committed_briefs_pass_r14():
    found, stats = bc.check_tree(ROOT)
    assert found == [], found[:10]
    assert stats["files"] >= 30 and stats["numbers"] > 1000


def test_committed_briefs_match_a_fresh_render():
    out, _ = briefs.render_all(lambda name, rel: json.loads((ROOT / rel).read_text()))
    stale = [rel for rel, text in out.items() if (ROOT / rel).read_text() != text]
    assert stale == [], f"docs/generated is stale; run make briefs: {stale[:5]}"


def test_tampered_committed_brief_fails(tmp_path):
    root = tmp_path / "repo"
    shutil.copytree(ROOT / "docs/generated", root / "docs/generated", ignore=shutil.ignore_patterns("*.pdf", "pdf_sources.json"))
    shutil.copytree(ROOT / "bills/definitions", root / "bills/definitions")
    page = root / "docs/generated/pa-sb1346/brief.md"
    text = page.read_text()
    marker = 'data-rule="sig2">'
    k = text.index(marker) + len(marker)
    end = text.index("<", k)
    shown = text[k:end]
    wrong = "9" + shown[1:] if shown[0] != "9" else "8" + shown[1:]
    page.write_text(text[:k] + wrong + text[end:])
    assert any("pa-sb1346/brief.md" in p for p in problems(root))


def test_masked_states_are_refused_before_any_file_is_read(monkeypatch):
    from pipeline import no_inspection
    monkeypatch.setenv(no_inspection.RULE_ENV, str(briefs.ROOT / "tests/fixtures/no_inspection_fixture.json"))  # D-284: fixture rule
    with pytest.raises(SystemExit, match="no-inspection"):
        briefs.refuse_masked("53")
    monkeypatch.setattr(briefs, "specs", lambda: [briefs.Spec("wa-current-law", "state", "wa", "53")])

    def load(name, rel):
        raise AssertionError(f"read {rel} for a masked state")

    for fips in ("53", "37", "26", "30"):
        monkeypatch.setattr(briefs, "specs", lambda f=fips: [briefs.Spec("x", "state", "x", f)])
        with pytest.raises(SystemExit, match="no-inspection"):
            briefs.render_all(load)


def test_template_text_may_not_hold_digits_or_banned_words():
    with pytest.raises(briefs.BriefError, match="digit"):
        briefs.check_template_text("about 12 homes", "t")
    with pytest.raises(briefs.BriefError, match="style-banned"):
        briefs.check_template_text("the bill will build homes", "t")
    with pytest.raises(briefs.BriefError, match="R19"):
        briefs.check_template_text("the model predicts", "t")


def test_prune_keeps_pointers_and_list_positions():
    data = {"a": [{"x": 1, "y": 2}, {"x": 3}], "b": {"c": 4, "d": 5}, "e~f/g": 6}
    out = briefs.prune(data, {"/a/1/x", "/b/c", "/e~0f~1g"})
    assert out == {"a": [None, {"x": 3}], "b": {"c": 4}, "e~f/g": 6}
    for p in ("/a/1/x", "/b/c", "/e~0f~1g"):
        assert bc.pointer_get(out, p) == bc.pointer_get(data, p)


def _district_run(with_balance: bool = True, excluded: bool = False) -> dict:
    rng = lambda a, b, c: {"p10": a, "p50": b, "p90": c}
    def row(d, inc, det):
        out = {"district": d, "parts": [], "homes_added_five_year": {
            "adu_all_types": {"reached": inc is not None, "homes_added_five_year": inc},
            "adu_benchmark": {"reached": det is not None, "homes_added_five_year": det}}}
        if with_balance:
            out["balance_2027_2031"] = {"current_law": rng(-90, -50, -10), "adu_all_types": rng(-80, -40, 0)}
        return out
    counts = {"central": {k: {"short_term_shortage": 1, "areas": 2} for k in ("lower_districts", "upper_districts", "counties")}}
    run = {"district_increments": {"scenarios": ["adu_benchmark", "adu_all_types"],
                                   "lower": [row("001", rng(4, 6, 9), rng(1, 2, 3)), row("181", None, None)],
                                   "upper": [row("01", rng(7, 8, 12), None)]},
           "long_range_context": {"counts": {"baseline": counts, "adu_benchmark": counts}}}
    if excluded:
        run["excluded_places"] = {"places": ["4260000:42101"]}
    return run


@pytest.mark.parametrize("with_balance,excluded", [(True, False), (False, True)])
def test_district_table_renders_and_skips_unreached(with_balance, excluded):
    c = briefs.Ctx({"run": briefs.Src("run", "docs/generated/runs/x.json", _district_run(with_balance, excluded))})
    blocks = briefs.districts_blocks(c, "run", "adu_benchmark", all_types=True)
    html = "\n".join(briefs.blocks_html(blocks, "test"))  # template text is checked here (no digits, no banned words)
    assert "/district_increments/lower/0/homes_added_five_year/adu_all_types/homes_added_five_year/p10" in html
    assert "/district_increments/lower/1/homes_added" not in html, "a district the bill does not reach gets no row"
    # D-246, D-271: the district balance and the counts of areas short of homes are not assessed: never a figure,
    # whether or not the run carries them; the measure is named with the reason
    assert "/balance_2027_2031/" not in html and "short_term_shortage" not in html and "Short of homes" not in html
    assert "Shortage balance by district and county" in html and "not assessed" in html and 'data-lit="ref">D-246' in html


def test_district_quote_field_only_for_district_ids():
    from importlib import util
    spec = util.spec_from_file_location("brief_check", Path(__file__).resolve().parents[2] / "tools" / "brief_check.py")
    bc = util.module_from_spec(spec); spec.loader.exec_module(bc)
    assert bc.check_rule("str", "001", "001", pointer="/district_increments/lower/0/district") is None
    assert bc.check_rule("str", "12 homes", "12 homes", pointer="/district_increments/lower/0/district") is not None
    assert bc.check_rule("str", "001", "001", pointer="/elsewhere/district") is not None


def test_district_section_quotes_the_runs_not_split_reason():
    run = {"district_increments": {"scenarios": ["adu_benchmark"], "lower": [], "upper": [],
                                   "not_split": {"office_conversion_scenario": "estimated for two downtown office markets, not county by county"}},
           "long_range_context": {"counts": {"baseline": {}}}}
    c = briefs.Ctx({"run": briefs.Src("run", "docs/generated/runs/x.json", run)})
    html = "\n".join(briefs.blocks_html(briefs.districts_blocks(c, "run", "office_conversion_scenario"), "test"))
    assert "/district_increments/not_split/office_conversion_scenario" in html and "two downtown office markets" in html


def test_ratio_exp_neg_rule():
    """D-223: a log error shown as a whole-number ratio (the Portland retrocast's about 8x)."""
    spec = importlib.util.spec_from_file_location("brief_check", Path(__file__).resolve().parents[2] / "tools/brief_check.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.check_rule("ratio_exp_neg", "8", -2.0719) is None
    for bad in ("7", "9", "8.0", "8×"):
        assert mod.check_rule("ratio_exp_neg", bad, -2.0719) is not None, bad


def test_run_command_body_strips_the_fixture_data_prefix():
    from pipeline.briefs import run_command_body
    cmd = "node cli/run.ts --state 42 --adu-headline all_types"
    assert run_command_body("make setup && make data && " + cmd) == cmd


def test_run_command_body_strips_the_live_data_prefix():
    """D-234: live runs record `make data-live` (D-218); the comparison-run check must accept it."""
    from pipeline.briefs import run_command_body
    cmd = "node cli/run.ts --state 42 --exclude-places 4260000:42101,4261000:42003 --approval-clock pa_sb1346 --adu-headline all_types"
    assert run_command_body("make setup && make data-live && " + cmd) == cmd
    assert run_command_body(cmd) == cmd


def test_d271_odds_only_for_back_tested_results():
    """Paul (2026-10-22): "Drop '19 in 20' wherever a result isn't back-tested; keep the ranges." The flag follows the
    same records as the "How tested" line: every spec whose line says "not back-tested" gets no odds."""
    for spec in briefs.specs():
        how = "".join(x if isinstance(x, str) else getattr(x, "text", "") for x in briefs.tested_how(spec))
        if briefs.back_tested(spec):
            assert "How tested: back-tested" in how or "current-law baseline is back-tested" in how, spec
        else:
            assert "not back-tested" in how, spec


def test_d271_interim_lenses_never_read_no_bottleneck():
    strip = [{"lens": "rules", "label": "Rules", "outcome": "green", "basis": "full"},
             {"lens": "money", "label": "Money", "outcome": "interim, uncolored", "basis": "interim basis"}]
    doc = {"results": [{"strip": strip, "bottleneck": {"lens": None, "label": None, "lens_band": None}}]}
    c = briefs.Ctx({"lens": briefs.Src("lens", "docs/generated/runs/x_lenses.json", doc)})
    # D-411: with no red lens and a limited lens, the line says why no bottleneck can be named (never "none")
    assert briefs.lens_bottleneck(c, 0) == [briefs.NO_RED_LENS]
    assert briefs.no_bottleneck(c, 0) == "not named (no colored lens reads as a barrier; Money and Builder are limited)"
    doc["results"][0]["strip"] = strip[:1]
    c = briefs.Ctx({"lens": briefs.Src("lens", "docs/generated/runs/x_lenses.json", doc)})
    assert briefs.lens_bottleneck(c, 0) == ["Bottleneck: none (no lens is red)."]


def test_d271_print_body_text_is_at_least_10pt():
    """Paul (A5, 2026-10-22): page limits are met by cutting text, not by shrinking type: the printed body text of every
    document, the one-page briefs included, is no smaller than 10pt."""
    import re
    css = briefs.CSS
    base = re.search(r"\bbody \{[^}]*font: ([\d.]+)pt", css)
    assert base and float(base.group(1)) >= 10, "base body size"
    sizes = {}
    for media in re.findall(r"@media print \{(.*?\})\s*\}", css, re.S):
        for sel, size in re.findall(r"(body(?:\.\w+)?) \{[^}]*?font-size: ([\d.]+)pt", media):
            sizes[sel] = float(size)
    assert sizes.get("body.brief", 0) >= 10, f"one-page brief print body: {sizes}"
    assert all(v >= 10 for v in sizes.values()), sizes


def test_pa_frequent_bus_sentence_needs_both_agencies_skipped(monkeypatch, tmp_path):
    """D-279: the Pennsylvania sentence is refused once SEPTA's or PRT's feed is kept in the feed basis."""
    import json
    from pipeline import briefs as B
    B.pa_bus_feeds_excluded()  # the committed basis: both skipped
    (tmp_path / "validation").mkdir()
    (tmp_path / "validation/gtfs_feed_basis.json").write_text(json.dumps([{"ntd_id": "30022", "result": "kept"}, {"ntd_id": "30019", "result": "skipped"}]))
    monkeypatch.setattr(B, "ROOT", tmp_path)
    with pytest.raises(B.BriefError, match="Pittsburgh Regional Transit"):
        B.pa_bus_feeds_excluded()


def test_extract_resolves_every_source_of_every_brief():
    """D-424: `briefs --extract` reads each brief source either as committed (read_as_is) or from a full run named by
    run_specs (or the lever pin panel). The freeze-5 lens bundle file added at D-411 was neither, so the freeze
    regeneration stopped with KeyError '42'; every source of every brief must resolve one way or the other."""
    keys = briefs.run_specs()
    for spec in briefs.specs():
        for rel in briefs.source_rels(spec).values():
            stem = Path(rel).stem
            assert briefs.read_as_is(rel) or stem == briefs.PINS or stem in keys, f"{spec.id}: {rel} resolves to no source"


def test_freeze_regeneration_remakes_the_lens_bundle_before_the_briefs():
    """D-424: the published bundles are moved aside before the steps; the briefs (D-411) and the answers' lens line read
    the freeze-5 lens bundle, so `make lenses-f5` runs before both (the answers' other fields are built earlier)."""
    from pipeline import freeze_regenerate as FR
    steps = [" ".join(c) for c in FR.STEPS]
    lens = steps.index("make lenses-f5")
    assert lens < next(i for i, s in enumerate(steps) if "pipeline.briefs --extract" in s)
    assert lens < next(i for i, s in enumerate(steps) if "build-bundles.ts --lenses-only" in s)
