"""Every reasonable way to run it (D-542): the registered choice list, the run plan, the result file and the page.

Reads committed files only; no model run (the grid itself is `python -m tools.spread run`)."""

from __future__ import annotations

import hashlib
import json
import re
import shlex
import subprocess
from pathlib import Path

import pytest
import yaml

from tools import spread

ROOT = Path(__file__).resolve().parents[2]
REG = json.loads(spread.CHOICES.read_text())
RES = json.loads(spread.RESULT.read_text()) if spread.RESULT.exists() else None
PA_HEADLINES = ["pa_baseline", "hb2186", "sb1346", "hb2185"]
# The banned-word list is read from the Rules Gate's own config, so this file names none of the words.
BANNED = [re.sub(r"\\b|\\w\*|\[- \]", lambda m: " " if m.group(0) == "[- ]" else "", x).strip().lower()
          for x in yaml.safe_load((ROOT / "tools/rules/config.yaml").read_text())["banned_copy_patterns"]]


def test_every_choice_is_complete():
    for cid, c in REG["choices"].items():
        assert c["label"] and c["source"].strip(), cid
        ids = [o["id"] for o in c["options"]]
        assert len(ids) >= 2 and len(set(ids)) == len(ids), cid
        assert sum(1 for o in c["options"] if o.get("production")) == 1, cid
    for h in REG["headlines"]:
        for cid in h.get("choices", []):
            assert cid in REG["choices"], (h["id"], cid)
    assert all(n["choice"] and n["why"] for n in REG["not_run"])


def _flags(argv: list[str]) -> list[tuple[str, str | None]]:
    """argv as (flag, value) pairs, order-free."""
    out, i = [], 0
    while i < len(argv):
        f = argv[i]
        v = argv[i + 1] if i + 1 < len(argv) and not argv[i + 1].startswith("--") else None
        out.append((f, v))
        i += 2 if v is not None else 1
    return sorted(out, key=lambda x: (x[0], x[1] or ""))


@pytest.mark.parametrize("hid,run", [("pa_baseline", "current"), ("hb2186", "hb2186"), ("sb1346", "sb1346"), ("hb2185", "hb2185")])
def test_production_combination_is_the_published_command(hid, run):
    """Every choice at its published setting gives exactly the published command (plus the two reporting-only flags)."""
    h = next(x for x in REG["headlines"] if x["id"] == hid)
    prod = next(r for r in spread.plan(REG) if r["headline"] == hid and r["kind"] == "production")
    cmd = json.loads(spread.ANSWERS.read_text())["runs"][run]["command"]
    published = shlex.split(cmd.split("node cli/run.ts", 1)[1])
    assert _flags(prod["args"]) == _flags(published + REG["common_args"]), (hid, prod["args"], published)
    assert h["base_args"][:2] == ["--state", "42"]


def test_plan_follows_the_registered_sampling():
    runs = spread.plan(REG)
    assert runs == spread.plan(REG), "the plan must be deterministic"
    n = REG["sampling"]["runs"]
    for hid in PA_HEADLINES:
        rs = [r for r in runs if r["headline"] == hid and r["kind"] != "seed"]
        assert rs[0]["kind"] == "production"
        assert len(rs) == n[hid]
        assert len({r["key"] for r in rs}) == len(rs)
        h = next(x for x in REG["headlines"] if x["id"] == hid)
        grid = 1
        for c in h["choices"]:
            grid *= len(REG["choices"][c]["options"])
        oat = sum(len(REG["choices"][c]["options"]) - 1 for c in h["choices"])
        if grid > n[hid]:
            assert sum(1 for r in rs if r["kind"] == "one_at_a_time") == oat
        assert len([r for r in runs if r["headline"] == hid and r["kind"] == "seed"]) == len(REG["simulation_noise"]["seeds"])
    sts = [r for r in runs if r["headline"] == "state_baseline"]
    by = {}
    for r in sts:
        by.setdefault(r["state"], []).append(r)
    assert "MT" not in by and "PA" not in by
    assert len(by) == 49
    for st, rs in by.items():
        assert len(rs) == n["state_baseline"] and rs[0]["kind"] == "production", st
        assert ("law_ledger" in rs[0]["choices"]) == (st in spread.ledger_states()), st


def test_position_rule():
    assert spread.position(5, [1, 2, 3, 4, 6, 7, 8, 9, 10, 11], [1, 11])["edge"] is None
    p = spread.position(1, [1] + list(range(2, 12)), [1, 11])
    assert p["edge"] == "low" and p["lowest_of_all"]
    assert spread.position(20, list(range(1, 21)), list(range(1, 21)))["edge"] == "high"
    assert spread.position(10, [10] * 4, [10] * 4)["percentile"] == 0.5


def test_side_analysis_feeds_nothing_published():
    """No model, pipeline or brief code reads the spread result; it stays a side analysis. The one reader allowed is the
    app's bundle builder for the Methods and evidence page section (coordinator, 2026-12-12)."""
    hits = subprocess.run(["git", "grep", "-l", "validation/spread", "--", "app", "pipeline", "model", "cli", "packages"],
                          cwd=ROOT, capture_output=True, text=True).stdout.split()
    assert [h for h in hits if h not in ("app/scripts/build-spread.ts", "app/lib/spread.ts",
                                     # its outputs name their source; they are not readers
                                     "app/public/bundles/spread.json", "app/public/spread/spread.svg")] == []


@pytest.mark.skipif(not (ROOT / "app/public/bundles/spread.json").exists(), reason="spread bundle not built yet")
def test_app_bundle_copies_the_committed_result():
    b = json.loads((ROOT / "app/public/bundles/spread.json").read_text())
    assert b["source_sha256"] == hashlib.sha256(spread.RESULT.read_bytes()).hexdigest()
    for h in b["headlines"]:
        v = RES["headlines"][h["id"]]
        assert h["published_p50"] == v["published"]["p50"] and h["percentile"] == (v["position"] or {}).get("percentile")
    assert (ROOT / "app/public/spread/spread.svg").read_bytes() == spread.SVG.read_bytes()


needs_result = pytest.mark.skipif(RES is None, reason="validation/spread/result.json not built yet")


@needs_result
def test_registration_unchanged_since_the_runs():
    assert RES["choices_sha256"] == hashlib.sha256(spread.CHOICES.read_bytes()).hexdigest()


@needs_result
def test_production_runs_reproduce_the_published_figures():
    for hid in PA_HEADLINES + ["hb2155"]:
        assert RES["headlines"][hid]["production_reproduces_published"], hid
    assert RES["states_overview"]["all_reproduce_published"]


@needs_result
def test_every_planned_run_is_reported_and_the_position_recomputes():
    planned = spread.plan(REG)
    for hid in PA_HEADLINES:
        v = RES["headlines"][hid]
        assert len(v["rows"]) == sum(1 for r in planned if r["headline"] == hid)
        assert all(r.get("figures") or r.get("failed") or r.get("not_run") for r in v["rows"])
        rep = [r["figures"][hid]["p50"] for r in v["rows"] if r.get("figures") and r["kind"] in ("production", "random", "full_grid")]
        allv = [r["figures"][hid]["p50"] for r in v["rows"] if r.get("figures") and r["kind"] != "seed"]
        assert spread.position(v["published"]["p50"], rep, allv) == v["position"]
    assert sum(len(v["rows"]) for v in RES["states"].values()) == sum(1 for r in planned if r["headline"] == "state_baseline")


@needs_result
def test_page_wording():
    text = spread.PAGE.read_text()
    low = text.lower()
    for w in BANNED:
        assert w not in low and w.replace(" ", "-") not in low, w
    assert "—" not in text and "–" not in text
    assert not re.search(r"\b[DER]-\d{2,3}\b", text)
    assert "likely high" in text
    assert "Tests show the model runs high for this kind of reform. Treat the figure as an upper end; the real effect is likely lower." in text
    assert "no past reform to test against" in text
    assert "died at the end of the 2025 to 2026 session; analyzed as a proposal." in text.replace("Died", "died")
    svg = spread.SVG.read_text()
    assert "#ffffff" in svg and "—" not in svg and "–" not in svg


ADU_SENTENCE = "The spread shows how the figure moves under other reasonable modelling choices; most of them give more homes, but the test record shows past ADU estimates already ran high against what was built, so those choices would move further from what was observed."


def test_adu_record_sentence_pinned():
    assert spread.ADU_RECORD_SENTENCE == ADU_SENTENCE
    ts = (ROOT / "app/lib/spread.ts").read_text()
    assert ADU_SENTENCE in ts, "page and app carry the same sentence"


@pytest.mark.skipif(not spread.PAGE.exists(), reason="page not built yet")
def test_adu_record_sentence_on_page_under_both_bills():
    t = spread.PAGE.read_text()
    assert t.count(ADU_SENTENCE) == 2
