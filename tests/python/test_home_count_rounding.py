"""D-549 (rounding lane): a modelled home count reads the same in the documents as in the tool.

The tool rounds home counts with the house display rule (app/lib/stats.ts roundHomes; R14 rule "homes", D-537). Every
anchored home count in the submission documents (the hand-written ones under docs/ and the generated ones under
docs/generated/) must use that rule, never two or three significant figures, so the Overview, the briefs, the
comparison and the tool give the same figure. The pattern below is written here, apart from the generator's own
(pipeline/briefs.py HOME_COUNT), so a generator change that drops a pointer fails here."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPAN = re.compile(r'<span class="n"[^>]*?data-path="([^"]*)"[^>]*?data-rule="([^"]*)"[^>]*>([^<]*)</span>')
HOME_POINTERS = re.compile(
    r"/five_year_total(?:/p\d\d)?$"            # five-year totals: baseline, increments, ADU parts, districts
    r"|/five_year_total_p50(?:_at/[^/]+)?$"     # a variant's central figure, the decisive-assumption pins
    r"|/increment_vs_baseline/"                 # added homes relative to current law
    r"|/result_at_(?:low|high)$"                # the central figure at an assumption's low and high settings
    r"|/pins/[^/]+/reference/value$|/levers/[a-z_]+/reference/value$"
    r"|/from_uncertain/p\d\d$"                  # homes from places whose coverage is uncertain
    r"|/combinations/\d+/typical/clock/p\d\d$"  # the deemed-approval clause's separate homes
    r"|/(?:likely_built|unlocked|fits)/homes/p\d\d$")  # the funnel stages


def submission_docs() -> list[Path]:
    """docs/*.md and every generated document, outside the run files (named, never listed)."""
    out = sorted((ROOT / "docs").glob("*.md"))
    gen = ROOT / "docs/generated"
    for d in sorted(gen.iterdir()):
        if d.name == "runs":
            continue
        out += sorted(p for p in ([d] if d.is_file() else d.rglob("*")) if p.suffix in (".md", ".html"))
    return out


def test_every_anchored_home_count_uses_the_home_rule():
    bad, seen = [], 0
    for p in submission_docs():
        for m in SPAN.finditer(p.read_text()):
            ptr, rule, text = m.groups()
            if not HOME_POINTERS.search(ptr):
                continue
            seen += 1
            if rule in ("sig2", "sig3"):
                bad.append(f"{p.relative_to(ROOT)}: {ptr} shown {text!r} under {rule}")
    assert seen > 500, f"only {seen} anchored home counts found; the scan has lost the documents"
    assert not bad, "home counts not under rule homes:\n" + "\n".join(bad[:40])


def test_overview_headline_ranges_use_the_home_rule():
    s = (ROOT / "docs/MODEL_ASSUMPTIONS_OVERVIEW.md").read_text()
    rules = {(m.group(1), m.group(2)) for m in SPAN.finditer(s)}
    for ptr in ("/baseline/five_year_total/p10", "/baseline/five_year_total/p50", "/baseline/five_year_total/p90",
                "/adu_all_types_scenario/increment_vs_baseline/five_year_total/p90"):
        assert (ptr, "homes") in rules, ptr
        assert (ptr, "sig2") not in rules, ptr


def test_generator_default_rule_follows_the_pointer():
    from pipeline.briefs import HOME_COUNT

    for ptr in ("/scenarios/0/increment_vs_baseline/five_year_total/p90", "/baseline/five_year_total/p50",
                "/sensitivity/scenarios/adu/tornado/0/result_at_high", "/levers/single_stair_scenario/reference/value",
                "/combinations/0/typical/clock/p10", "/from_uncertain/p50",
                "/bills/hb2186/settings/official/likely_built/homes/p90"):
        assert HOME_COUNT.search(ptr) and HOME_POINTERS.search(ptr), ptr
    for ptr in ("/adu_uptake/pooled/observed_over_estimated", "/pa_low", "/parameters/213/draw_median",
                "/sensitivity/scenarios/adu/tornado/0/low_value", "/baseline/recent_annual_mean"):
        assert not HOME_COUNT.search(ptr) and not HOME_POINTERS.search(ptr), ptr
