"""Brief generator — `make briefs` (D-170; CLAUDE.md §14c brief standard, §18 copy guide, §7 experience, Phase 7).

What:   Writes, for a state, a bill or a reform, a one-page Brief and a Full brief, in Markdown and HTML (and PDF
        when a permissive local Chromium is found), into docs/generated/<brief>/. The one-page Brief carries the
        headline range and odds relative to current law, the "why" line, the limits next to the number, the
        economic conditions the run assumes, the decisive-assumption panel and the reproduce line. The Full brief adds
        the method chain with each input's value (show the math), the year-by-year path, where the homes come from,
        the sensitivity table, district results where the run has them, every required disclosure, what skeptics
        argue, sources with vintages and checksums, and how to edit and rerun.
Why:    Every result ships with show-the-math, editable assumptions and reproduce (§18); every number in a generated
        document comes from one run file and is checked by tools/brief_check.py (Rules Gate R14).
Method: Text is assembled from fixed sentence patterns in this file; numbers are never typed into text. Each number is
        an anchor that names its source file, its JSON Pointer and its rounding rule (2 significant figures for
        ranges, per the brief standard). Template text may contain no digit (checked here, and again by R14).
        `--extract` renders once from the full runs in outputs/briefs/runs/ (pipeline/brief_runs.py), records every
        pointer it read, writes the pruned run files docs/generated/runs/<run>.json (same pointers; the full runs are
        about 8 MB each, over the repository's file limit), renders again from the pruned files and fails unless both
        renders are identical. Without `--extract` it renders from the committed files only.
Inputs: docs/generated/runs/*.json (committed run extracts and the lever pin panel), bills/definitions/*.json.
Output: docs/generated/<brief>/{brief,full}.{md,html}[,pdf], docs/generated/README.md, docs/generated/pdf_sources.json.
        With PDFs on, the committed dashboard output samples (docs/generated/outputs/*/*.html, make outputs-samples)
        are printed too, so a release build has a PDF for every HTML page under docs/generated (D-371).
No-inspection rule (D-157): briefs for Washington, North Carolina, Michigan and Montana are refused until masking is
        lifted; the check runs before any run file for the state is opened.
Usage:  uv run python -m pipeline.briefs              (render from the committed run files; make briefs)
        uv run python -m pipeline.briefs --extract    (refresh the run files from outputs/briefs/runs; make briefs-runs)
        uv run python -m pipeline.briefs --no-pdf
"""

from __future__ import annotations

import argparse
import copy
import glob
import hashlib
import html
import functools
import json
import decimal
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from pipeline.brief_runs import LEVER_FLAGS, lever_headline, run_specs
from pipeline.no_inspection import is_masked

ROOT = Path(__file__).resolve().parent.parent
GEN = "docs/generated"
RUNS = f"{GEN}/runs"
FULL_RUNS = "outputs/briefs/runs"
PINS = "lever_pins_42"
# Durability comparison of the two ADU bills, written by the law package's loophole finder (D-194, D-196) as a
# document (schema in the law package); read here as data, like a run extract.
DUR = f"{RUNS}/pa_durability.json"
REACH = f"{RUNS}/pa_hb2185_reach_uncertain.json"  # D-228: HB 2185 paired run (pipeline/reach_uncertain.py)
# Baseline bias (Paul, 2026-10-19): both the expansion-period figure (E-058 start years, the figure E-117 adopted; humming
# criterion 4) and the full-cycle figure (start years 2005-2020), each with its start years, from the regenerated cycle file.
CYCLE = "validation/baseline_cycle_bias.json"
E166 = "validation/experiments/e166/headlines.json"  # D-226: sigma-shape sensitivity (E-166 alternative, not adopted)
E167 = "validation/experiments/e167/sigma_shape_panel_d488.json"  # D-488: the sigma-shape rows of the current sensitivity panel (Pennsylvania)
# Brief -> the (run, scenario) rows of E-166's headline table it reports (Pennsylvania first, New Hampshire where it was run).
SIGMA_SHAPE_ROWS = {
    "pa-adu": [("pa", "adu_benchmark"), ("nh", "adu_benchmark")], "pa-fee": [("pa", "fee_benchmark"), ("nh", "fee_benchmark")],
    "pa-parking": [("pa", "parking_benchmark"), ("nh", "parking_benchmark")], "pa-missing-middle": [("pa", "missing_middle_benchmark"), ("nh", "missing_middle_benchmark")],
    "pa-tod": [("pa", "tod_benchmark"), ("nh", "tod_benchmark")], "pa-hb2186": [("pa_hb2186", "adu_all_types_scenario")],
    "pa-sb1346": [("pa_sb1346", "adu_all_types_scenario"), ("pa_sb1346", "approval_clock_scenario")], "pa-hb2185": [("pa_hb2185", "missing_middle_benchmark")],
    "pa-lever-commercial-by-right": [("pa_levers", "commercial_by_right_scenario")], "pa-lever-lot-size-cap": [("pa_levers", "lot_size_cap_scenario")],
    "pa-lever-manufactured-housing": [("pa_levers", "manufactured_housing_scenario")],
    "pa-lever-single-stair": [("pa_levers", "single_stair_scenario"), ("nh_sb282", "single_stair_scenario")],
    "pa-lever-approval-clock": [("pa_clock", "approval_clock_scenario")],
}
SHAPE_WHAT = {"adu_benchmark": "detached ADUs", "fee_benchmark": "the fee cut", "parking_benchmark": "parking reform", "missing_middle_benchmark": "missing middle",
              "tod_benchmark": "transit-oriented density", "adu_all_types_scenario": "all ADU types", "approval_clock_scenario": "the deemed-approval clause",
              "commercial_by_right_scenario": "housing on commercial land", "lot_size_cap_scenario": "the lot-size cap", "manufactured_housing_scenario": "manufactured housing",
              "single_stair_scenario": "the single-stair rule", "fee_companion_documented_fees": "the documented-fee cut"}
STATE_OF_RUN = lambda run: "New Hampshire" if run.startswith("nh") else "Pennsylvania"


# D-488: the brief's scenario in the Pennsylvania sensitivity panel's sigma-shape rows (validation/experiments/e167)
SHAPE_PANEL_ROW = {"pa-adu": "adu", "pa-fee": "fees", "pa-parking": "parking", "pa-missing-middle": "middle", "pa-tod": "tod"}


def sigma_shape_note(c: Ctx, brief_id: str) -> list[Seg]:
    """D-226 (Paul, 2026-10-19), D-488: sigma's shape as a sensitivity. Since D-488 sigma's draws centre on the fitted value,
    as the lognormal tested in E-166 does, so the two differ in shape only; the move is read from this version's
    Pennsylvania sensitivity panel (E-166's own figures were measured against the earlier draws and are not quoted)."""
    b = f"/parameters/{c.s['med'].v('/index')['yield_dispersion']}"
    out: list[Seg] = ["Sensitivity: σ's shape. σ's draws centre on the fitted ", c.n("med", b + "/stated_central", "sig2"),
                      " (median of the draws ", c.n("med", b + "/draw_median", "sig2"), ": half the draws lie below the centre and "
                      "half above, where the range is wider). The lognormal tested in ", Lit("ref", "E-166"), " has the same centre and a shorter upper tail."]
    row = SHAPE_PANEL_ROW.get(brief_id)
    rows = c.s["e167"].v("/rows") if "e167" in c.s else []
    i = next((j for j, x in enumerate(rows) if x["scenario"] == row), None)
    if i is not None:
        v = rows[i]["change_pct"]
        out += [" With σ drawn from it instead, Pennsylvania's statewide median moves by ", *(["+"] if v > 0 else []),
                c.n("e167", f"/rows/{i}/change_pct", "dp1"), "% on the sensitivity draws."]
    return out + [" A sensitivity result, not a forecast (Model and Assumptions ", Lit("ref", "limit 43"), ")."]


# Five Lenses review (D-237, step V6): the lens results published as a document for each state (strip, bottleneck,
# checks with the threshold register's own text, options and their paired-run effects), read here as data like the
# durability comparison; remade by make lenses-publish.
LENS_DOCS = {"42": f"{RUNS}/pa_lenses.json", "33": f"{RUNS}/nh_lenses.json"}
# freeze-5 (D-411): the freeze-5 lens bundle's statewide file, whose official settings are stored unpacked; a lens result
# with no red lens takes that bundle's bottleneck sentence for the same policy
LENS_F5 = {"42": "app/public/bundles/pa/lenses/state/42.json"}
LENS_F5_POLICY = {"parking_benchmark": "hb2155", "missing_middle_benchmark": "middle", "tod_benchmark": "tod", "fee_benchmark": "fees",
                  "fee_companion_documented_fees": "fees_documented"}
NO_RED_LENS = ("No colored lens reads as a barrier. Money and Builder are limited (they do not test whether the building pays), "
               "so a bottleneck there cannot be named.")
MED = "validation/input_medians.json"  # D-230: stated central values beside the medians of their draws
FEE_LEVELS = "validation/fee_levels.json"  # Paul (2026-12-10): Pennsylvania's documented fee range beside every fee benchmark result
K1 = "validation/evidence/k01_output_response.json"  # D-224: the long-run literature note beside fee and parking results
# D-222 (freeze audit item 7): the missing-middle limits, from the Model and Assumptions limits text, with the Portland
# retrocast (calibration card) and the E-108c power figures anchored to their files.
CARD = "validation/calibration_card.json"
POWER = "validation/experiments/e108c/power.json"
# D-228: the held re-tune's alternative estimate; D-431: rerun unchanged at the current model code (pipeline/e074_rerun.py), one
# run file per state (the run fields the documents read), anchored at the missing-middle benchmark's five-year P50
E074 = {"42": "validation/experiments/e074/rerun/run_42.json", "33": "validation/experiments/e074/rerun/run_33.json"}
E074_P50 = "/scenarios/1/increment_vs_baseline/five_year_total/p50"
# D-549 (rounding lane): pointers to a modelled home count (five-year totals and increments, their parts, the results at an
# assumption's low and high settings and the pinned reference, the deemed-approval clause, the funnel stages); shown under
# the app's home rule (rule homes, app/lib/stats.ts roundHomes) so the documents and the tool give the same figure.
HOME_COUNT = re.compile(r"/five_year_total(?:/p\d\d)?$|/five_year_total_p50(?:_at/[^/]+)?$|/increment_vs_baseline/"
                        r"|/result_at_(?:low|high)$|/reference/value$|/from_uncertain/p\d\d$|/clock/p\d\d$"
                        r"|/(?:likely_built|unlocked|fits)/homes/p\d\d$")
REV1 = "validation/revision1/sensitivity.json"  # D-287: the Census-basis sensitivity (revision candidate 1, not adopted)
E191 = "validation/accuracy/e191/dev_readings.json"  # D-347: the E-191 refit, stopped at its development gate (beside D-287)
MA_DOC = ROOT / "docs/MODEL_AND_ASSUMPTIONS.md"
BIAS_EXP, BIAS_FULL, BIAS_BUST = "/windows/e058_existing", "/windows/full_cycle", "/windows/bust"
BIAS_V = "/overall/median_signed_log_error"
PDF_SOURCES = f"{GEN}/pdf_sources.json"
OUTPUT_SAMPLES = f"{GEN}/outputs"  # dashboard output samples (make outputs-samples), printed with the briefs (D-371)
STATE_NAMES = {"42": "Pennsylvania", "33": "New Hampshire"}

# Style-guide words that never appear in template text (BRIEF standard §10; R19's list is checked by the Rules Gate).
STYLE_BANNED = re.compile(r"\b(massive|huge|dramatic|game-changing|revolutionary|unprecedented|prove[sn]?|definitely|"
                          r"obviously|unfortunately|should|must|critical|crisis|skyrocket\w*|plummet\w*|will build)\b", re.I)
R19 = yaml.safe_load((ROOT / "tools/rules/config.yaml").read_text())["banned_copy_patterns"]


class BriefError(Exception):
    pass


def refuse_masked(state: str) -> None:
    if is_masked(state):
        raise SystemExit(f"state {state} is under the no-inspection rule (D-157): briefs are refused until masking is lifted")


# --------------------------------------------------------------------------- sources


def escape_token(tok: str) -> str:
    return tok.replace("~", "~0").replace("/", "~1")


def ptr(*tokens) -> str:
    return "".join("/" + escape_token(str(t)) for t in tokens)


def pointer_get(doc, pointer: str):
    for raw in pointer[1:].split("/") if pointer else []:
        tok = raw.replace("~1", "/").replace("~0", "~")
        doc = doc[int(tok)] if isinstance(doc, list) else doc[tok]
    return doc


class Src:
    """One source file; records every pointer read so the committed extract keeps exactly those."""

    def __init__(self, name: str, rel: str, data: dict):
        self.name, self.rel, self.data = name, rel, data
        self.used: set[str] = set()

    def v(self, pointer: str):
        value = pointer_get(self.data, pointer)
        self.used.add(pointer)
        return value

    def has(self, pointer: str) -> bool:
        try:
            pointer_get(self.data, pointer)
            return True
        except (KeyError, IndexError, TypeError):
            return False


def prune(data: dict, pointers: set[str]) -> dict:
    """The smallest copy of `data` that still holds every pointer (unread list items become null, so indices stay)."""
    if "" in pointers:
        return copy.deepcopy(data)
    out: dict = {}
    for p in sorted(pointers):
        toks = [t.replace("~1", "/").replace("~0", "~") for t in p[1:].split("/")] if p else []
        src, dst = data, out
        for i, tok in enumerate(toks):
            key = int(tok) if isinstance(src, list) else tok
            nxt = src[key]
            last = i == len(toks) - 1
            if isinstance(src, list):
                while len(dst) <= key:
                    dst.append(None)
            if last:
                dst[key] = copy.deepcopy(nxt)
            else:
                existing = dst[key] if (isinstance(dst, list) and dst[key] is not None) or (isinstance(dst, dict) and key in dst) else None
                if existing is None:
                    existing = [] if isinstance(nxt, list) else {}
                    dst[key] = existing
                dst = existing
            src = nxt
    return out


# --------------------------------------------------------------------------- inline segments


@dataclass(frozen=True)
class Num:
    text: str
    src: str
    path: str
    rule: str
    path2: str | None = None
    dp: int | None = None
    code: bool = False


@dataclass(frozen=True)
class Lit:
    kind: str
    text: str


@dataclass(frozen=True)
class Link:
    text: str
    href: str


def _round_half_up(v: float, places: int) -> float:
    """D-488 (sigma lane): halves round away from zero, as the app's display figures do (Math.round in
    app/scripts/build-display-figures.ts sig2); Python's round() sends a whole-number half to the even side (145 -> 140)."""
    return float(decimal.Decimal(repr(v)).quantize(decimal.Decimal(1).scaleb(-places), rounding=decimal.ROUND_HALF_UP))


def fmt_sig(v: float, n: int = 2) -> str:
    if v == 0:
        return "0"
    if float(v).is_integer() and abs(v) < 10 ** n:
        return f"{int(v):,}".replace("-", "−")  # whole numbers already within n figures are shown as they are
    e = math.floor(math.log10(abs(v)))
    places = -(e - n + 1)
    r = _round_half_up(v, places)
    if r and abs(r) >= 10 ** (e + 1):  # rounding carried to the next power of ten (0.996 -> 1.0, not 1.00; D-363)
        places -= 1
        r = _round_half_up(v, places)
    if places <= 0:
        s = f"{int(round(r)):,}"
    else:
        s = f"{r:,.{places}f}"
    return s.replace("-", "−")


def fmt_homes(v: float) -> str:
    """D-537: a modelled home count rounded for people (app/lib/stats.ts roundHomes; R14 rule "homes"): under 100 the
    whole number, under 1,000 the nearest 10, under 100,000 the nearest 100, from 100,000 three significant figures."""
    a = math.floor(abs(v) + 0.5)
    step = 1 if a < 100 else 10 if a < 1000 else 100 if a < 100000 else 10 ** (math.floor(math.log10(a)) - 2)
    r = int(math.copysign(math.floor(abs(v) / step + 0.5) * step, v))
    return f"{r if r else 0:,}".replace("-", "−")


def fmt_int(v: float) -> str:
    return f"{int(round(v)):,}".replace("-", "−")


def fmt_dp(v: float, n: int) -> str:
    return f"{v:,.{n}f}".replace("-", "−")


def fmt_exact(v) -> str:
    if isinstance(v, int) or (isinstance(v, float) and v == int(v) and abs(v) >= 1):
        return f"{int(v):,}".replace("-", "−")
    return repr(float(v)).replace("-", "−")


Seg = str | Num | Lit | Link


def plain_dashes(s: str) -> str:
    """En and em dashes in words (the same two rules as tools/brief_check.py plain_dashes and the app's plainText)."""
    s = re.sub(r"(\d)\s*[\u2013\u2014]\s*(\d)", r"\1 to \2", s)
    return re.sub(r"\s*[\u2013\u2014]\s*", ", ", s)


class Ctx:
    """Sources for one brief, and anchored-number helpers."""

    def __init__(self, sources: dict[str, Src]):
        self.s = sources

    def n(self, src: str, pointer: str, rule: str | None = None, path2: str | None = None, dp: int = 0, code: bool = False,
          chars: int = 12) -> Num:
        v = self.s[src].v(pointer)
        if rule is None:  # D-549: a modelled home count reads as the app shows it (rule homes); other figures two significant figures
            rule = "homes" if HOME_COUNT.search(pointer) else "sig2"
        if rule == "sig2":
            text = fmt_sig(v, 2)
        elif rule == "sig3":
            text = fmt_sig(v, 3)
        elif rule == "int":
            text = fmt_int(v)
        elif rule == "homes":
            text = fmt_homes(v)
        elif rule == "dp1":
            text = fmt_dp(v, 1)
        elif rule == "dp2":
            text = fmt_dp(v, 2)
        elif rule == "exact":
            text = fmt_exact(v)
        elif rule == "pct":
            text = fmt_dp(100 * v, dp) + "%"
        elif rule == "pct_of":
            b = self.s[src].v(path2)
            text = fmt_dp(100 * v / b, dp) + "%"
        elif rule == "pct_under_log":
            text = fmt_dp(100 * (1 - math.exp(-v)), 0) + "%"
        elif rule == "pct_over_log":
            text = fmt_dp(100 * (math.exp(-v) - 1), 0) + "%"
        elif rule == "str":
            text = str(v)
            if re.search(r"[\u2013\u2014]", text):  # D-366: a quoted string with dashes is shown in words (rule str_plain, D-352)
                rule, text = "str_plain", plain_dashes(text)
        elif rule == "prefix":
            text = str(v)[:chars]
        elif rule == "ratio_exp_neg":
            text = str(round(math.exp(-v)))  # a log error shown as a whole-number ratio (D-223)
        elif rule == "keynum":
            text = re.findall(r"-?\d+(?:\.\d+)?", pointer.rsplit("/", 1)[-1])[-1]
        else:
            raise BriefError(f"rule {rule}")
        return Num(text, src, pointer, rule, path2, dp if rule in ("pct", "pct_of") else None, code)

    def rid(self, src: str, pointer: str = "/run_id") -> Num:
        """A run ID as every surface shows it (pipeline/run_ids.py): where the source is a committed copy of the app's
        run (same figures; the ID differs by reporting flags only), the app's run ID, anchored to the provenance bundle's
        committed_copies (app/scripts/build-provenance.ts, from validation/run_ids.json)."""
        v = self.s[src].v(pointer)
        if "ids" in self.s and self.s["ids"].has(f"/committed_copies/{v}"):
            # r6fix (D-557): the hidden source tag names the tool's own run record, never the copy's ID
            canon = self.s["ids"].v(f"/committed_copies/{v}/run_id")
            if self.s["ids"].has(f"/runs/{canon}/run_id"):
                return self.n("ids", f"/runs/{canon}/run_id", "str", code=True)
            return self.n("ids", f"/committed_copies/{v}/run_id", "str", code=True)
        return self.n(src, pointer, "str", code=True)

    def cmd(self, src: str) -> Num:
        """The command that made a run, as rid names it."""
        v = self.s[src].v("/run_id")
        if "ids" in self.s and self.s["ids"].has(f"/committed_copies/{v}"):
            return self.n("ids", f"/runs/{self.s['ids'].v(f'/committed_copies/{v}/run_id')}/command", "str", code=True)
        return self.n(src, "/reproduce/command", "str", code=True)

    def year(self, src: str, pointer: str) -> Num:
        """A calendar year: rule exact, shown without a thousands separator."""
        v = self.s[src].v(pointer)
        return Num(str(int(v)), src, pointer, "exact")

    def text(self, src: str, pointer: str, code: bool = False) -> Seg:
        """A string from a source, always anchored (rule str): quoted data, not template text."""
        v = self.s[src].v(pointer)
        if not isinstance(v, str):
            raise BriefError(f"{src}{pointer} is not a string")
        return self.n(src, pointer, "str", code=code)

    def odds(self, src: str, pointer: str, rule: str = "odds_q") -> Num:
        self.s[src].v(pointer)
        q = int(re.fullmatch(r"p(\d\d)", pointer.rsplit("/", 1)[-1]).group(1))
        share = 1 - q / 100 if rule == "odds_q" else q / 100
        table = {0.95: "19 in 20", 0.9: "9 in 10", 0.5: "1 in 2", 0.1: "1 in 10", 0.05: "1 in 20"}
        return Num(table[round(share, 2)], src, pointer, rule)

    def rng(self, src: str, base: str, rule: str = "homes") -> list[Seg]:
        return [self.n(src, base + "/p10", rule), " to ", self.n(src, base + "/p90", rule)]


# --------------------------------------------------------------------------- blocks and emitters


@dataclass
class Doc:
    title: list[Seg]
    sources: dict[str, str]
    kind: str  # "brief" | "full" | "index"
    blocks: list[tuple] = field(default_factory=list)

    def add(self, *block):
        self.blocks.append(block)


def check_template_text(seg: str, where: str) -> None:
    if re.search(r"\d", seg):
        raise BriefError(f"digit in template text ({where}): {seg!r}")
    m = STYLE_BANNED.search(seg)
    if m:
        raise BriefError(f"style-banned word {m.group(0)!r} in template text ({where}): {seg!r}")
    for pat in R19:
        if re.search(pat, seg, re.I):
            raise BriefError(f"R19 word in template text ({where}): {seg!r}")


def attrs(seg: Num) -> str:
    a = [f'data-src="{seg.src}"', f'data-path="{html.escape(seg.path, quote=True)}"', f'data-rule="{seg.rule}"']
    if seg.path2:
        a.append(f'data-path2="{html.escape(seg.path2, quote=True)}"')
    if seg.dp is not None:
        a.append(f'data-dp="{seg.dp}"')
    return " ".join(a)


def inline_html(segs: list[Seg], where: str) -> str:
    out = []
    for s in segs:
        if isinstance(s, str):
            check_template_text(s, where)
            out.append(html.escape(s, quote=False))
        elif isinstance(s, Num):
            span = f'<span class="n" {attrs(s)}>{html.escape(s.text, quote=False)}</span>'
            out.append(f"<code>{span}</code>" if s.code else span)
        elif isinstance(s, Lit):
            out.append(f'<span class="k" data-lit="{s.kind}">{html.escape(s.text, quote=False)}</span>')
        elif isinstance(s, Link):
            check_template_text(s.text, where)
            out.append(f'<a href="{html.escape(s.href, quote=True)}">{html.escape(s.text, quote=False)}</a>')
    return "".join(out)


def inline_md(segs: list[Seg], where: str, cell: bool = False) -> str:
    out = []
    for s in segs:
        if isinstance(s, str):
            check_template_text(s, where)
            t = html.escape(s, quote=False)
            out.append(t.replace("|", "\\|") if cell else t)
        elif isinstance(s, Num):
            text = html.escape(s.text, quote=False)
            if cell:
                text = text.replace("|", "&#124;")
            span = f'<span class="n" {attrs(s)}>{text}</span>'
            out.append(f"<code>{span}</code>" if s.code else span)
        elif isinstance(s, Lit):
            out.append(f'<span class="k" data-lit="{s.kind}">{html.escape(s.text, quote=False)}</span>')
        elif isinstance(s, Link):
            check_template_text(s.text, where)
            href = s.href[:-5] + ".md" if s.href.endswith(".html") and "://" not in s.href else s.href
            out.append(f"[{html.escape(s.text, quote=False)}]({href})")
    return "".join(out)


def plain(segs: list[Seg]) -> str:
    return "".join(s if isinstance(s, str) else s.text for s in segs)


CSS = """
:root { --ink:#1b1f24; --muted:#59636e; --rule:#d0d7de; --accent:#0b5cad; --panel:#f6f8fa; --bg:#ffffff; }
@media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) { --ink:#e6edf3; --muted:#9da7b3; --rule:#3d444d; --accent:#6cb6ff; --panel:#161b22; --bg:#0d1117; } }
:root[data-theme="dark"] { --ink:#e6edf3; --muted:#9da7b3; --rule:#3d444d; --accent:#6cb6ff; --panel:#161b22; --bg:#0d1117; }
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--ink); font: 10.5pt/1.42 -apple-system, "Segoe UI", Helvetica, Arial, sans-serif; }
main { max-width: 7.6in; margin: 0 auto; padding: 24px 16px; }
h1 { font-size: 15pt; line-height: 1.25; margin: 0 0 4px; }
h2 { font-size: 11.5pt; margin: 14px 0 4px; border-bottom: 1px solid var(--rule); padding-bottom: 2px; }
h3 { font-size: 10.5pt; margin: 10px 0 2px; }
p { margin: 4px 0; }
ul { margin: 4px 0; padding-left: 18px; }
li { margin: 2px 0; }
.meta { color: var(--muted); font-size: 9pt; }
.headline { font-size: 11pt; font-weight: 600; margin: 8px 0 4px; }
.panel { background: var(--panel); border: 1px solid var(--rule); border-radius: 4px; padding: 6px 10px; margin: 8px 0; }
.panel h3 { margin-top: 2px; }
thead { display: table-row-group; }
table { border-collapse: collapse; width: 100%; margin: 4px 0; font-size: 9.5pt; }
th, td { border-bottom: 1px solid var(--rule); padding: 2px 6px; text-align: left; vertical-align: top; }
td.r, th.r { text-align: right; font-variant-numeric: tabular-nums; }
code { font: 8.5pt/1.3 ui-monospace, Menlo, Consolas, monospace; overflow-wrap: anywhere; }
a { color: var(--accent); }
.n { font-variant-numeric: tabular-nums; }
td > .n[data-rule="prefix"], td > code > .n[data-path$="/source"] { white-space: nowrap; }  /* lane f6/headline (R16): a source id, fetch date or checksum prefix stays on one line */
body.brief { font-size: 9.6pt; line-height: 1.34; }
body.brief main { padding-top: 10px; }
body.brief h2 { margin-top: 8px; }
@media print { body.brief { font-size: 10pt; line-height: 1.28; } body.brief table { font-size: 9pt; } body.brief .meta { font-size: 8.6pt; }
  body.brief p { margin: 3px 0; } body.brief .panel { margin: 5px 0; padding: 4px 8px; } }
@page { size: Letter; margin: 0.45in 0.5in; }
@media print { main { max-width: none; padding: 0; } a { color: inherit; } .panel { break-inside: avoid; } }
@media (max-width: 600px) { table { font-size: 8.5pt; } }
"""


def table_html(headers, rows, numeric_cols, where) -> str:
    cls = lambda i: ' class="r"' if i in numeric_cols else ""
    th = "".join(f"<th{cls(i)}>{inline_html(h, where)}</th>" for i, h in enumerate(headers))
    body = "".join("<tr>" + "".join(f"<td{cls(i)}>{inline_html(c, where)}</td>" for i, c in enumerate(r)) + "</tr>" for r in rows)
    return f"<table><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table>"


def table_md(headers, rows, numeric_cols, where) -> str:
    head = "| " + " | ".join(inline_md(h, where, True) for h in headers) + " |"
    sep = "| " + " | ".join("---:" if i in numeric_cols else "---" for i in range(len(headers))) + " |"
    body = ["| " + " | ".join(inline_md(c, where, True) for c in r) + " |" for r in rows]
    return "\n".join([head, sep, *body])


def blocks_html(blocks, where) -> list[str]:
    out = []
    for b in blocks:
        kind = b[0]
        if kind in ("h2", "h3"):
            out.append(f"<{kind}>{inline_html(b[1], where)}</{kind}>")
        elif kind == "p":
            cls = f' class="{b[2]}"' if len(b) > 2 and b[2] else ""
            out.append(f"<p{cls}>{inline_html(b[1], where)}</p>")
        elif kind == "ul":
            out.append("<ul>" + "".join(f"<li>{inline_html(i, where)}</li>" for i in b[1]) + "</ul>")
        elif kind == "table":
            out.append(table_html(b[1], b[2], b[3] if len(b) > 3 else set(), where))
        elif kind == "panel":
            out.append(f'<section class="panel"><h3>{inline_html(b[1], where)}</h3>' + "".join(blocks_html(b[2], where)) + "</section>")
        else:
            raise BriefError(f"block {kind}")
    return out


def blocks_md(blocks, where, level=2) -> list[str]:
    out = []
    for b in blocks:
        kind = b[0]
        if kind == "h2":
            out.append("## " + inline_md(b[1], where))
        elif kind == "h3":
            out.append("### " + inline_md(b[1], where))
        elif kind == "p":
            text = inline_md(b[1], where)
            out.append(f"**{text}**" if len(b) > 2 and b[2] == "headline" else text)
        elif kind == "ul":
            out.append("\n".join("- " + inline_md(i, where) for i in b[1]))
        elif kind == "table":
            out.append(table_md(b[1], b[2], b[3] if len(b) > 3 else set(), where))
        elif kind == "panel":
            out.append("### " + inline_md(b[1], where))
            out += blocks_md(b[2], where)
    return out


# D-426: the comparison prints at honest settings for a page-limited submission document: 11pt body text, single-spaced,
# US Letter with one-inch margins (tables 10pt). It meets its four-page limit by cutting text, not by shrinking type or
# margins (pipeline/deliverable_pages.py prints and counts it). The rules are scoped to its body class and carried in its
# file only, so the briefs keep their own layout.
PSC_CLASS = "comparison"
PSC_PRINT_CSS = (f"body.{PSC_CLASS} {{ font-size: 11pt; line-height: 1.2; }} body.{PSC_CLASS} table {{ font-size: 10pt; }}\n"
                 f"body.{PSC_CLASS} h2, body.{PSC_CLASS} h3 {{ break-after: avoid; }}\n"
                 f"@media print {{ body.{PSC_CLASS} {{ font-size: 11pt; line-height: 1.2; }} }}\n@page {{ size: Letter; margin: 1in; }}")


def render_html(doc: Doc, where: str, body_class: str = "", extra_css: str = "") -> str:
    title_text = html.escape(plain(doc.title), quote=False)
    sources = html.escape(json.dumps(doc.sources, sort_keys=True), quote=True)
    body = "\n".join(blocks_html(doc.blocks, where))
    return (f'<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
            f'<meta name="viewport" content="width=device-width, initial-scale=1">\n'
            f'<meta name="glassbox-sources" content="{sources}">\n<title>{title_text}</title>\n<style>{CSS}{extra_css}</style>\n</head>\n'
            f'<body class="{doc.kind}{" " + body_class if body_class else ""}">\n<main>\n<h1>{inline_html(doc.title, where)}</h1>\n{body}\n</main>\n</body>\n</html>\n')


def render_md(doc: Doc, where: str) -> str:
    head = f"<!-- glassbox-sources: {json.dumps(doc.sources, sort_keys=True)} -->\n"
    head += "<!-- Generated by pipeline/briefs.py (make briefs). Do not edit: every number is checked against its run file (R14). -->\n\n"
    return head + "# " + inline_md(doc.title, where) + "\n\n" + "\n\n".join(blocks_md(doc.blocks, where)) + "\n"


# --------------------------------------------------------------------------- brief content

SCEN = {
    "adu_benchmark": {
        "name": "the ADU benchmark", "title": "ADU benchmark", "sens": "adu",
        "defn": lambda c, r, i: ["one detached accessory dwelling unit (ADU) of at least ", Lit("def", "600 sq ft"),
                              " on every single-family lot, allowed by right, with no added parking"],
        "why": "Single-family lots with room for a backyard home, times the share where one pays off at local rents and "
               "costs, times an uptake rate borrowed from California and scaled to evidence from Oregon and New Hampshire; "
               "ADUs that local rules already allow, and homes that would have been built anyway, are subtracted.",
        "skeptic": "California's ADU growth followed several rounds of follow-up laws and very high home prices. The "
                   "estimate scales California's uptake down for that reason, and that scaling is the decisive assumption in this brief.",
    },
    "missing_middle_benchmark": {
        "name": "the missing-middle benchmark", "title": "Missing-middle benchmark", "sens": "middle",
        "defn": lambda c, r, i: [Lit("def", "2 to 6"), " homes per building on lots now restricted to single-family use, up to ",
                              Lit("def", "3 stories"), ", with setbacks and lot coverage not binding; current parking rules apply"],
        # D-362: no small multi-home building pays off on its own in the developer-choice layer (Model and Assumptions
        # limit 56), so the observed rate, not a pay-off share, carries the estimate
        "why": "Lots now zoned for single-family homes only, times the permitting rate observed in Portland after its "
               "Residential Infill Project, less homes that would have been built anyway; in the model's builder-return "
               "layer no small multi-home building pays off on its own.",
        "skeptic": "Early results after Portland's and Minneapolis's reforms show small multi-home buildings arriving "
                   "slowly. The estimate uses an observed permitting rate rather than the number of lots that become eligible.",
    },
    "parking_benchmark": {
        "name": "the parking benchmark", "title": "Parking benchmark", "sens": "parking", "understated": True,
        "defn": lambda c, r, i: ["minimum parking requirements removed for buildings of two or more homes"],
        "why": "Removing the cost of spaces builders would no longer provide raises the share of projects that pay off; "
               "builders still provide most spaces, so the saving is partial.",
        "skeptic": "Lenders and buyers often expect parking whatever the rules say. The estimate assumes builders keep "
                   "most spaces, so the saving per home is a fraction of the full cost of the required spaces.",
    },
    "tod_benchmark": {
        "name": "the transit-oriented benchmark", "title": "Transit-oriented benchmark", "sens": "tod",
        "defn": lambda c, r, i: ["higher allowed density within ", c.n(r, ptr("scenarios", i, "radius_miles"), "exact"),
                              " mi of major transit stops (rail and light-rail stations, and bus stops served every ", Lit("def", "15 minutes"),
                              " or better in both weekday peaks), outside tracts already at or above ",
                              c.n(r, ptr("scenarios", i, "excluded_tracts_at_or_above_homes_per_sqmi"), "int"), " homes per square mile"],
        "why": "Homes already near major stops, times added homes from upzoning as a share of those homes, scaled by how "
               "many mid-rise projects pay off locally compared with a strong-market anchor (Montgomery County, Maryland).",
        "skeptic": "Upzoning near stations may move building from elsewhere rather than add to it. The model counts added "
                   "homes where they are built and does not move building between places.",
    },
    "fee_benchmark": {
        "name": "the development-fee benchmark", "title": "Development-fee benchmark", "sens": "fees", "understated": True,
        "defn": lambda c, r, i: ["development fees cut by ", Lit("def", "50%"), " from ", Lit("def", "$50,000"),
                              " per home, a saving of $", c.n(r, ptr("scenarios", i, "saving_per_home"), "exact"), " per home"],
        "why": "A lower fee lowers development cost, so more projects pay off; how many depends on how widely project "
               "returns vary within a county.",
        "skeptic": "Part of a fee cut may go into higher land prices instead of more projects. The model does not include "
                   "that land-price response, and the benchmark's fee level is far above most documented Pennsylvania fees "
                   "(see the companion estimate).",
    },
}
SCEN_ORDER = list(SCEN)

LEVER = {
    "commercial_by_right_scenario": {
        "subject": "if housing were allowed by right on commercial land",
        "short": "housing allowed by right on commercial land",
        "why": "Commercial parcels per county, times a yearly rate of new homes per commercial parcel observed in "
               "Florida's first years under its Live Local Act, scaled by how many mid-rise projects pay off locally "
               "compared with Florida.",
        "skeptic": "Florida's early figures count homes under construction and come from a fast-growing state with strong "
                   "apartment demand; Pennsylvania's commercial parcels may be redeveloped more slowly.",
    },
    "lot_size_cap_scenario": {
        "subject": "under a statewide cap on minimum lot sizes",
        "short": "a statewide cap on minimum lot sizes",
        "why": "Lots that a smaller minimum lot size would let owners split or subdivide, times split and subdivision "
               "rates borrowed from places that allowed smaller lots, weighted by how similar they are in home values, "
               "density and land prices.",
        "skeptic": "Most evidence on smaller lots comes from Houston, which has no use zoning; places with lower land "
                   "prices split fewer lots, so borrowed rates may run high.",
    },
    "approval_clock_scenario": {
        "subject": "under a permit shot clock with deemed approval",
        "short": "a permit shot clock with deemed approval",
        "why": "A deadline after which a permit is deemed approved shortens the slowest approvals; fewer months of "
               "carrying cost and lower approval risk raise the share of projects that pay off.",
        "skeptic": "Municipalities may deny or add conditions to beat a deadline, and the clock does not touch zoning or "
                   "subdivision time; both would shrink the effect.",
    },
    "single_stair_scenario": {
        "subject": "if single-stair apartment buildings were allowed",
        "short": "single-stair apartment buildings",
        "why": "Dropping the second stair in small apartment buildings saves part of construction cost, which raises the "
               "share of those projects that pay off (cost channel only).",
        "skeptic": "Fire-safety reviewers question single-stair buildings above a few stories, and the site-feasibility "
                   "gain on small lots rests on judgment; the headline counts the cost saving only.",
    },
    "manufactured_housing_scenario": {
        "subject": "with the federal permanent-chassis rule removed",
        "short": "the federal permanent-chassis rule removed",
        "why": "Removing the federal permanent-chassis requirement lowers the cost of a HUD-code home once HUD issues "
               "standards; the result is added manufactured homes placed, which are not building permits.",
        "skeptic": "Chassis-free homes need new HUD standards first, and financing, titling and appraisal practice may lag; "
                   "the start date is a judgment range.",
    },
    "office_conversion_scenario": {
        "subject": "with a capped gap grant for office-to-residential conversion",
        "short": "office-to-residential conversion with a capped gap grant",
        "why": "A downtown office building converts when the value of its homes covers purchase and conversion cost; the "
               "programme's grant, capped per home, adds conversions that would not pay off without it.",
        "skeptic": "Conversion costs vary widely by building, and the programme pays exactly each remaining gap in the "
                   "model, so real grants per home may be higher.",
    },
}

BILL_SCEN = {"sb1346": "adu_benchmark", "hb2185": "missing_middle_benchmark"}


@dataclass
class Spec:
    id: str
    kind: str  # state | reform | bill | lever
    run: str
    state: str
    scenario: str | None = None
    bill: str | None = None
    block: str | None = None
    compare: str | None = None
    # D-175 (Paul, 2026-10-18): an ADU bill is headlined on all ADU types, a block of its run (not a scenarios[] entry).
    headline_block: str | None = None


def specs() -> list[Spec]:
    out = [Spec("pa-current-law", "state", "pa", "42")]
    out += [Spec(f"pa-{k.replace('_benchmark', '').replace('_', '-')}", "reform", "pa", "42", scenario=k) for k in SCEN_ORDER]
    out.append(Spec("pa-hb2186", "bill", "pa_hb2186", "42", scenario="adu_benchmark", bill="hb2186", compare="pa_sb1346",
                    headline_block="adu_all_types_scenario"))
    out.append(Spec("pa-sb1346", "bill", "pa_sb1346", "42", scenario="adu_benchmark", bill="sb1346", compare="pa_hb2186",
                    headline_block="adu_all_types_scenario"))
    out.append(Spec("pa-hb2185", "bill", "pa_hb2185", "42", scenario="missing_middle_benchmark", bill="hb2185", compare="pa"))
    for block in LEVER_FLAGS:
        out.append(Spec("pa-lever-" + block.replace("_scenario", "").replace("_", "-"), "lever", "pa_levers", "42", block=block))
    out.append(Spec("nh-current-law", "state", "nh", "33"))
    return out


def scen_index(c: Ctx, r: str, scenario: str) -> int:
    for i in range(len(c.s[r].data["scenarios"])):
        if c.s[r].v(ptr("scenarios", i, "scenario")) == scenario:
            return i
    raise BriefError(f"{scenario} not in run {r}")


def years(c: Ctx, r: str = "run") -> list[Seg]:
    return [c.year(r, "/forecast_years/0"), " to ", c.year(r, "/forecast_years/4")]


def state_name(c: Ctx) -> str:
    return STATE_NAMES[c.s["run"].v("/state_fips")]


def conditions_line(c: Ctx, short: bool = False) -> list[Seg]:
    """D-169 framing: the economy is a chosen condition (default typical), not a forecast of the cycle. short (D-426): the
    comparison's fewer words, same figures."""
    cmd = c.s["run"].v("/reproduce/command")
    if any(f in cmd for f in ("--credit-shock", "--demand-shock", "--stress-lockin")):
        raise BriefError("stressed economic conditions are not templated yet; briefs use the typical condition")
    drift = c.s["run"].v("/conditions/cost_to_value_drift_pct")
    path = c.s["run"].v("/conditions/treasury_10y_path_pct")
    typical = drift == 0 and len(set(path)) == 1
    if short:
        return [f"Economy: {'typical' if typical else 'as set in the run'} (the ", Lit("def", "10-year"), " Treasury at ",
                c.n("run", "/treasury_10y_used/pct", "dp1"), "%, its ", c.year("run", "/treasury_10y_used/year"), " average; construction costs drift ",
                c.n("run", "/conditions/cost_to_value_drift_pct", "exact"), "% a year against home values). Policies are compared under a chosen economy; "
                "the cycle is not forecast."]
    pace = ("grow at the pace of home values (a gap of " if drift == 0 else
            "outpace home values (by " if drift > 0 else "trail home values (by ")
    return [f"Economic conditions: {'typical' if typical else 'as set in the run'}. The ", Lit("def", "10-year"),
            " Treasury is held at ", c.n("run", "/treasury_10y_used/pct", "dp1"), "% (its ", c.year("run", "/treasury_10y_used/year"),
            " average) and construction costs " + pace, c.n("run", "/conditions/cost_to_value_drift_pct", "exact"),
            "% a year). It compares policies under one economy; it does not forecast the cycle."]


def odds_line(c: Ctx, r: str, base: str, noun: str) -> list[Seg]:
    q = base + "/quantiles"
    p05 = c.s[r].v(q + "/p05")
    if p05 != 0:
        return ["Odds: about ", c.odds(r, q + "/p05"), " that the ", noun, " is at least ", c.n(r, q + "/p05", "homes"),
                ", and about ", c.odds(r, q + "/p95"), " that it exceeds ", c.n(r, q + "/p95", "homes"), "."]
    zero = [k for k in ("p50", "p45", "p40", "p35", "p30", "p25", "p20", "p15", "p10", "p05") if c.s[r].v(q + "/" + k) == 0]
    k = zero[0]
    return ["Odds: at least ", c.odds(r, q + "/" + k, "odds_qle"), " that the ", noun, " is zero, and about ", c.odds(r, q + "/p95"), " that it exceeds ", c.n(r, q + "/p95", "homes"), "."]


def baseline_context(c: Ctx, r: str, base: str) -> list[Seg]:
    b = "/baseline/five_year_total"
    share = c.s[r].v(base + "/p50") / c.s["run"].v(b + "/p50")
    dp = 1 if share >= 0.001 else 2
    return ["Under current law, ", *c.rng("run", b), " homes are likely to be permitted over the same years (central estimate ",
            c.n("run", b + "/p50", "homes"), "); the central estimate above is ", c.n(r, base + "/p50", "pct_of", path2=b + "/p50", dp=dp),
            " of that."]


def headline(c: Ctx, r: str, base: str, subject: list[Seg], noun: str = "more homes would be permitted",
             opener: str = "Relative to current law") -> list[Seg]:
    lo, _, hi = c.rng(r, base)
    return [opener + ", between ", lo, " and ", hi, f" {noun} in {state_name(c)} over ", *years(c),
            " ", *subject, f" {range_chance()} (central ", c.n(r, base + "/p50", "homes"), ")."]


# D-458 (Paul, 2026-12-10, option c): the bust-year widening is left out of model version 6; this plain line replaces its
# range label in every brief, in the same place
DOWNTURN_NOTE = "Downturn ranges are not widened for past bust years: that step used data kept back for later tests of the model."


OFFLINE_REPRODUCE = "make setup && make data && make app && make repro-check"  # docs/REPLICATION.md; app/lib/answers.ts
OFFLINE_STATES = ("42", "33")


def reproduce_line(c: Ctx, full_href: str | None, state: str = "42") -> list[Seg]:
    # D-336: a labelled range layer's label (and its sum note) goes with every range, read from the run (baseline.ranges);
    # D-345: production runs use freeze-3's ranges everywhere (one range model) and carry no ranges block, so no label
    g = c.s["run"].data.get("baseline", {}).get("ranges")
    lab: list[Seg] = ([c.n("run", "/baseline/ranges/label", "str"), " "] if g else [DOWNTURN_NOTE, " "]) + ([c.n("run", "/baseline/ranges/sum_note", "str"), " "] if g and "sum_note" in g else [])
    # lane f6/headline (coordinator): the run's recorded command is provenance (R14 ties it to the run), labelled as such;
    # the offline route docs/REPLICATION.md documents goes beside it where one exists
    offline: list[Seg] = ([" To reproduce offline: " + OFFLINE_REPRODUCE + " (docs/REPLICATION.md)."] if state in OFFLINE_STATES
                          else [" There is no offline route for this state yet."])
    segs: list[Seg] = [*lab, "The command that made this run (run ", c.rid("run"), ", model code ",
                       c.n("run", "/reproduce/model_code_sha256", "str", code=True), "): ",
                       c.cmd("run"), ".", *offline]
    if full_href:
        segs += [" The math, assumptions and sources: ", Link("full brief", full_href), "."]
    return segs


def decisive_rows_pins(c: Ctx, r: str, i: int, label: str) -> tuple[list, list]:
    """ADU transfer factor or σ pins from the run's decisive_assumption block."""
    base = ptr("scenarios", i, "decisive_assumption", "five_year_total_p50_at")
    keys = list(c.s[r].v(base).keys())
    rows = [[[label, " at ", c.n(r, base + "/" + escape_token(k), "keynum")], [c.n(r, base + "/" + escape_token(k))]] for k in keys]
    return [["Assumption and setting"], ["Central estimate, homes"]], rows


def decisive_rows_tornado(c: Ctx, r: str, sens: str, top: int = 1) -> tuple[list, list]:
    base = ptr("sensitivity", "scenarios", sens, "tornado")
    rows = []
    for j in range(top):
        t = f"{base}/{j}"
        rows.append([[c.text(r, t + "/label"), " at its low setting (", c.n(r, t + "/low_value"), ")"], [c.n(r, t + "/result_at_low")]])
        rows.append([[c.text(r, t + "/label"), " at its high setting (", c.n(r, t + "/high_value"), ")"], [c.n(r, t + "/result_at_high")]])
    return [["Assumption and setting"], ["Central estimate, homes"]], rows


def input_median_line(c: Ctx, pid: str | None) -> list:
    """D-230: the decisive input's stated central value beside the median of its draws (every headline is a draw median)."""
    if not pid or "med" not in c.s:
        return []
    idx = c.s["med"].v("/index").get(pid)
    if idx is None:
        return []
    b = f"/parameters/{idx}"
    return [("p", ["Its stated central value is ", c.n("med", b + "/stated_central", "sig2"), "; the median of its draws, which the headline reflects, is ",
                   c.n("med", b + "/draw_median", "sig2"), "."])]


def decisive_panel(c: Ctx, spec: Spec, r: str, i: int | None, median: bool = True) -> tuple:
    if spec.kind == "state":
        base = "/sensitivity/baseline"
        rows_all = c.s[r].v("/sensitivity/baseline")
        conf = next(j for j, x in enumerate(rows_all) if x["assumption"] == "as configured")
        ranked = sorted((j for j in range(len(rows_all)) if j != conf),
                        key=lambda j: -abs(rows_all[j]["p50"] - rows_all[conf]["p50"]))[:4]
        rows = [[[c.text(r, f"{base}/{j}/assumption")], [c.n(r, f"{base}/{j}/p50", "homes")]] for j in sorted(ranked)]
        rows.append([["as configured (this run)"], [c.n(r, f"{base}/{conf}/p50", "homes")]])
        intro = ["Current-law homes over five years when one setting changes, others varying. The largest swings are shown."]
        return ("panel", ["Decisive assumptions"], [("p", intro), ("table", [["Setting"], ["Central estimate, homes"]], rows, {1})])
    if spec.kind == "lever":
        lv = f"/levers/{spec.block}"
        stat = c.s["pins"].v(lv + "/statistic")
        top = f"{lv}/pins/0"
        what = "central estimate" if stat == "p50" else "high end of the range"
        rows = [[[c.text("pins", top + "/label"), " at its low setting (", c.n("pins", top + "/low_value"), ")"], [c.n("pins", top + "/result_at_low")]],
                [[c.text("pins", top + "/label"), " at its high setting (", c.n("pins", top + "/high_value"), ")"], [c.n("pins", top + "/result_at_high")]],
                [["all settings varying (reference)"], [c.n("pins", lv + "/reference/value")]]]
        intro = [f"The lever input that moves the {what} most when pinned at its low and high settings, others varying (pinned reruns, ",
                 c.n("pins", "/draws", "int"), " simulated futures each, the lever run on its own, so the reference differs slightly "
                 "from the headline; evidence: ", c.text("pins", top + "/evidence"), ")."]
        return ("panel", ["Decisive assumption"], [("p", intro), ("table", [["Assumption and setting"], [f"Homes, {what}"]], rows, {1}),
                                                   *(input_median_line(c, c.s["pins"].v(top + "/id")) if median else [])])
    if c.s[r].has(ptr("scenarios", i, "decisive_assumption", "five_year_total_p50_at")):
        label = ("ADU uptake relative to California (transfer factor)" if spec.scenario == "adu_benchmark"
                 else "Spread of project returns within a county (σ)")
        heads, rows = decisive_rows_pins(c, r, i, label)
        if spec.headline_block == "adu_all_types_scenario":
            # D-228: the pins are the detached ADU benchmark's, not the all-types headline's.
            heads = [["Assumption and setting"], ["Central estimate, detached ADUs only, homes"]]
        why = c.text(r, ptr("scenarios", i, "decisive_assumption", "why_decisive"))
        pid = str(c.s[r].v(ptr("scenarios", i, "decisive_assumption", "assumption"))).split(":")[0].split(" ")[0]
        return ("panel", ["Decisive assumption"], [("p", ["Why it decides the result: ", why, "."]), ("table", heads, rows, {1}),
                                                   *(input_median_line(c, pid) if median else [])])
    sens = SCEN[spec.scenario]["sens"]
    heads, rows = decisive_rows_tornado(c, r, sens)
    tid = c.s[r].v(ptr("sensitivity", "scenarios", sens, "tornado") + "/0").get("id")
    return ("panel", ["Decisive assumption"], [("p", ["The assumption with the largest swing in the central estimate (",
                                                      "one setting pinned at its low and high values, others varying)."]),
                                               ("table", heads, rows, {1}), *(input_median_line(c, tid) if median else [])])


def decisive_line(c: Ctx, spec: Spec, r: str, i: int | None) -> list[Seg]:
    """D-271 (Paul, A5): the one-page brief's decisive assumption in one line, with the same anchored numbers; the
    panel (table, why, input median) stays in the full brief, so the one page fits at a readable type size."""
    if spec.kind == "state":
        base = "/sensitivity/baseline"
        rows_all = c.s[r].v(base)
        conf = next(j for j, x in enumerate(rows_all) if x["assumption"] == "as configured")
        top = max((j for j in range(len(rows_all)) if j != conf), key=lambda j: abs(rows_all[j]["p50"] - rows_all[conf]["p50"]))
        return ["Decisive assumption: with ", c.text(r, f"{base}/{top}/assumption"), " the current-law central estimate is ",
                c.n(r, f"{base}/{top}/p50", "homes"), " homes, against ", c.n(r, f"{base}/{conf}/p50", "homes"), " as configured; the other settings are in the full brief."]
    if spec.kind == "lever":
        lv = f"/levers/{spec.block}"
        top = f"{lv}/pins/0"
        return ["Decisive assumption: ", c.text("pins", top + "/label"), ", from ", c.n("pins", top + "/result_at_low"), " homes at its low setting (",
                c.n("pins", top + "/low_value"), ") to ", c.n("pins", top + "/result_at_high"), " at its high setting (", c.n("pins", top + "/high_value"), "); panel in the full brief."]
    if c.s[r].has(ptr("scenarios", i, "decisive_assumption", "five_year_total_p50_at")):
        label = ("ADU uptake relative to California (transfer factor)" if spec.scenario == "adu_benchmark"
                 else "Spread of project returns within a county (σ)")
        base = ptr("scenarios", i, "decisive_assumption", "five_year_total_p50_at")
        keys = list(c.s[r].v(base).keys())
        whose = " (detached ADUs only)" if spec.headline_block == "adu_all_types_scenario" else ""
        out: list[Seg] = [f"Decisive assumption: {label}; homes{whose} "]
        for k, key in enumerate(keys):
            out += ([", "] if k else []) + [c.n(r, base + "/" + escape_token(key)), " at ", c.n(r, base + "/" + escape_token(key), "keynum")]
        return out + ["; why and panel in the full brief."]
    t = ptr("sensitivity", "scenarios", SCEN[spec.scenario]["sens"], "tornado") + "/0"
    return ["Decisive assumption: ", c.text(r, t + "/label"), "; ", c.n(r, t + "/result_at_low"), " homes at its low setting (",
            c.n(r, t + "/low_value"), ") and ", c.n(r, t + "/result_at_high"), " at its high setting (", c.n(r, t + "/high_value"), "); panel in the full brief."]


PA_BUS_FEEDS = {"30019": "SEPTA", "30022": "Pittsburgh Regional Transit"}  # NTD ids (D-279)


def pa_bus_feeds_excluded() -> None:
    """D-279: the Pennsylvania transit sentence holds only while both agencies' feeds are skipped in the committed
    feed basis (validation/gtfs_feed_basis.json); a kept feed stops the build until the sentence is revised."""
    kept = {b.get("ntd_id") for b in load_json(ROOT / "validation/gtfs_feed_basis.json") if b.get("result") == "kept"}
    if kept & set(PA_BUS_FEEDS):
        raise BriefError(f"{', '.join(PA_BUS_FEEDS[k] for k in kept & set(PA_BUS_FEEDS))} now kept in validation/gtfs_feed_basis.json: "
                         "revise the Pennsylvania frequent-bus sentence (D-279)")


def limits_for(c: Ctx, spec: Spec, r: str, full: bool) -> list[list[Seg]]:
    out: list[list[Seg]] = []
    if spec.kind == "lever" and spec.block == "manufactured_housing_scenario":
        out.append(["Manufactured homes placed are a separate line: they are not building permits and are never added to permit counts."])
    elif spec.kind == "lever" and spec.block == "office_conversion_scenario":
        out.append(["Homes from office conversion are a separate line: they are not new-construction permits and are never added to permit counts."])
        out.append(["Covers downtown Pittsburgh only; Center City Philadelphia is no longer estimated (no source with cleared terms for its office stock and prices), nor are other downtowns."])
    else:
        out.append(["The estimate counts homes likely to be permitted, not homes completed or capacity on paper."])
    if full and spec.kind == "state":
        # D-228 (red-team H5): the groups where baseline ranges cover too few outcomes (D-207 breakdowns; limit 45).
        eb = c.s["hum"].v("/criteria/0/eval_breakdowns/rows")
        small = next(j for j, x in enumerate(eb) if x["breakdown"].startswith("county size") and x["bin"] == "under 20")
        urban = next(j for j, x in enumerate(eb) if x["breakdown"] == "county type" and x["bin"] == "urban")
        out.append(["Baseline ranges cover too few outcomes in some groups: the range held ",
                    c.n("hum", f"/criteria/0/eval_breakdowns/rows/{small}/coverage_80", "pct", dp=1), " of outcomes in counties with fewer than "
                    "twenty homes permitted in the five years before the start and ", c.n("hum", f"/criteria/0/eval_breakdowns/rows/{urban}/coverage_80", "pct", dp=1),
                    " in urban counties (Model and Assumptions limit forty-five)."])
    if full and (spec.scenario in COST_CHANGE or spec.block in COST_CHANGE):
        out.append(statewide_share_note(spec.block or spec.scenario))
    if spec.scenario == "adu_benchmark":
        out.append(["County and place ADU ranges are still too narrow on the low side; the county-to-county variation term (",
                    Lit("ref", "E-065"), ") was adopted after seeing results, so its scores are exploratory, not confirmatory."])
    if full and (spec.scenario == "adu_benchmark" or spec.bill in ("hb2186", "sb1346") or spec.kind == "state"):
        # D-252: the California rate's base differs from the base the counties apply it to (limit 47).
        out.append([ma_limit(47)[0], " (Model and Assumptions ", Lit("ref", "limit 47"), "): state totals are likely low (about three percent, up to about a tenth in "
                    "Pennsylvania under the alternative fix), counties within about plus or minus three percent; the code fix waits for a registered experiment."])
    if full:
        # D-268: current law is the recent local level; enacted laws still rolling out are not added (limit 51).
        out.append([ma_limit(51)[0], " (Model and Assumptions ", Lit("ref", "limit 51"), "). This matters mainly in states with recently "
                    "enacted laws, such as New Hampshire, not in Pennsylvania."])
    if spec.scenario in ("parking_benchmark", "fee_benchmark") or spec.kind == "state":
        out.append(understatement_note(c))
        if spec.scenario in ("parking_benchmark", "fee_benchmark"):
            out.append(over_side_note(spec.scenario == "fee_benchmark"))
        if full:
            out.append(k1_note(c))
        elif spec.scenario in ("parking_benchmark", "fee_benchmark"):  # one-page fee and parking briefs: a pointer (R16 checked on the PDFs)
            out.append(["Long-run studies put the response higher; see the full brief."])
    if full and spec.scenario == "parking_benchmark" and "med" in c.s:
        out.append(parking_cost_note(c))
    if full and spec.id in SIGMA_SHAPE_ROWS:
        out.append(sigma_shape_note(c, spec.id))
    if spec.headline_block == "adu_all_types_scenario":
        # Where those lots are most common depends on the bill's reach: SB 1346's Planning Code leaves out both cities.
        where = (" where such lots are common" if spec.bill == "sb1346" else ", most of all in Philadelphia and Pittsburgh, where such lots are most common")
        out.append(["Not counted: rowhouse, twin and other attached single-family lots, which the bill also covers (the model counts "
                    f"detached lots only), so the estimate is likely low{where}. House floor areas "
                    "are not in the model, so a size cap tied to the house is not applied, which overstates on small houses."])
        if full:
            out.append(["The decisive-assumption panel and the district results are the detached ADUs' (no panel or district split "
                        "is computed for the all-types total)."])
    if spec.bill in ("hb2186", "sb1346"):
        # The loopholes the bill leaves open that the model does not price push the estimate too high (D-201).
        own = dur_bill(spec)[0]
        hi = [j for j, x in enumerate(c.s["dur"].v("/too_high")) if x["bill"] == own]
        if hi and full:
            out.append(["Not priced by the model, so the estimate is likely too high where towns use them (local practices that limit the permission and that the bill leaves open, from the "
                        "durability scan): ", *join([c.text("dur", f"/too_high/{j}/label") for j in hi], "; "), "."])
        # The one-page brief is at its page limit (R16): the list is in the full brief's limits only.
    if spec.bill == "hb2186":
        out.append([c.text("bill", "/bill"), " covers Philadelphia and Pittsburgh (", Lit("ref", "Title 53"), " reading; project reading ", Lit("ref", "D-175"),
                    ", not a court decision): its definition of a municipality names every city and every home rule municipality; whether the "
                    "cities' charters yield to it (", Lit("ref", "53 Pa.C.S. § 2962"), "; First Class City Home Rule Act ", Lit("ref", "§ 18"),
                    ") is a question for counsel."])
    if spec.bill == "sb1346":
        # The reading the tool uses, from the law package's reach rows (D-204; Paul, 2026-10-19), never "confirmed".
        out.append([c.text("bill", "/bill"), " amends the Municipalities Planning Code: ", c.text("dur", sb1346_reading(c, "dur")), "."])
    if spec.scenario == "missing_middle_benchmark":
        out.extend(mm_limits_note(c, full))
    elif spec.kind == "state":
        # The current-law briefs list every benchmark, missing middle included: the pointer form (its full limits are in
        # the missing-middle brief; the card and power sources are not loaded here).
        out.append(["Missing-middle results likely run high (Model and Assumptions ", Lit("ref", "limit 13"), ", ",
                    Lit("ref", "limit 33"), ", ", Lit("ref", "limit 46"), "); the missing-middle brief lists the limits. ",
                    *mm_sensitivity_state(c, spec.state)])
    if spec.bill == "hb2185":
        # D-228 (red-team H9): the bill's reach, with the hedge the reach guard requires for the cities.
        out.append([c.text("bill", "/bill"), " amends ", Lit("ref", "Title 53"), " and defines a municipality as a city, borough, incorporated town or "
                    "township, so in the project reading (", Lit("ref", "D-228"), ", not a court decision) it covers Philadelphia and Pittsburgh; "
                    "whether the cities' home rule charters yield to it is a question for counsel. The definition does not name home rule, "
                    "optional plan or optional charter municipalities; the run includes those that are not cities or boroughs, and whether "
                    "the bill reaches them is also a question for counsel."])
    if spec.bill == "hb2185":
        # D-428: freeze-5's official run applies section 602(d)'s tiers (--reach-population hb2185), so the old "no model
        # parameter" sentence no longer held; what remains is the district-or-municipality reading of the density test.
        out.append(["The run applies the bill's population and density tiers by whole municipality; a zoning district denser than "
                    "its municipality is not seen (a question for counsel)."])
    if spec.block == "single_stair_scenario":
        b = "/single_stair_scenario/possible_additional_effect"
        out.append(["The result is the cost channel only. Site feasibility on small lots is a possible additional effect, evidence "
                    "limited: ", *c.rng(r, b + "/five_year"), " homes (central ", c.n(r, b + "/five_year/p50", "homes"),
                    "). It may overlap the missing-middle and lot-size levers on the same lots and is not added to their results."])
    if spec.kind == "lever" and c.s[r].has(f"/{spec.block}/what_if"):
        out.append(["Scope: ", c.text(r, f"/{spec.block}/what_if"), "."])
    if full:
        # D-273: ranges come from assumption ranges inside one model structure (limit 53).
        out.append(["Ranges are parametric only, inside one model structure; structural alternatives can fall outside them "
                    "(Model and Assumptions ", Lit("ref", "limit 53"), ")."])
    if full and spec.state == "42" and (spec.scenario == "missing_middle_benchmark" or spec.bill == "hb2185" or spec.kind == "state"):
        # D-273: the P1 trace audit's reality check (item ten), and why the developer-choice layer stays internal (limit 56).
        out.append(["In the trace audit of the developer-choice layer, no duplex or fourplex cleared the return hurdle in any "
                    "Pennsylvania county, even where such buildings are being permitted; production's missing-middle result rests on "
                    "Portland's observed rate rather than on local returns, and the layer's results stay internal until it is rebuilt "
                    "(Model and Assumptions ", Lit("ref", "limit 56"), ")."])
    if full and spec.kind == "state":
        # D-273: the baseline range mapping (limit 58); its test is deferred (Paul, 2026-10-22).
        out.append(["Baseline ranges are measured as errors on the log of homes plus one but applied to the median without the added one, "
                    "which shrinks ranges where the median is near zero; testing the consistent mapping is deferred (Model and Assumptions ",
                    Lit("ref", "limit 58"), ", ", Lit("ref", "D-273"), ")."])
    if spec.state == "42" and (spec.scenario == "tod_benchmark" or spec.kind == "state"):
        # D-279 (Paul, 2026-10-23): neither agency's bus GTFS is available under an open licence through any official
        # channel; checked against the committed feed basis so the sentence cannot outlive the fact.
        pa_bus_feeds_excluded()
        out.append(["Frequent-bus stops are not included for Pennsylvania (SEPTA and Pittsburgh Regional Transit feeds unavailable "
                    "under an open licence); transit-oriented results count rail and other stops only (", Lit("ref", "D-279"), ")."])
    if full and spec.scenario == "tod_benchmark":
        # D-273: the transit-oriented prior (limit 59).
        out.append(["The transit-oriented rate's range rests mainly on Auckland's citywide upzoning (a strong market, not transit-specific) "
                    "and gives little weight to the null results from Los Angeles's transit incentives and Chicago; the effect ramps in "
                    "with no delay for entitlement or land prices, so the result likely leans high (Model and Assumptions ", Lit("ref", "limit 59"), ")."])
    # D-428: public budgets are estimated (the Public budgets panel and the district report; validation/fiscal), so the
    # briefs no longer say they are not. The state line is revenue only; where a local net changes sign is not stored.
    out.append(["Supply alone is not an affordability policy: the tool counts homes, not who can afford them; public budgets: "
                "full brief." if not full else
                "Supply alone is not an affordability policy: the tool counts homes, not who can afford them. Public budgets are "
                "estimated in the Public budgets panel (assumed inputs, not checked against actual budgets); the state line counts "
                "revenue only, and the share of new residents at which a local net changes sign is not reported."])
    return out


def start_years(c: Ctx, window: str) -> list[Seg]:
    """A window's start years from the cycle file, consecutive years joined: 2010–2014, 2016 and 2018–2019."""
    ys = c.s["cycle"].v(window + "/start_years")
    runs: list[list[int]] = []
    for j, y in enumerate(ys):
        if runs and y == ys[runs[-1][-1]] + 1:
            runs[-1].append(j)
        else:
            runs.append([j])
    parts = [[c.year("cycle", f"{window}/start_years/{r[0]}")] + ([" to ", c.year("cycle", f"{window}/start_years/{r[-1]}")] if len(r) > 1 else [])
             for r in runs]
    out: list[Seg] = []
    for k, part in enumerate(parts):
        out += ([" and "] if k == len(parts) - 1 else [", "]) if k else []
        out += part
    return out


def lean(c: Ctx, window: str) -> list[Seg]:
    """The median county's five-year error over a window, as the share it ran under or over the actual."""
    p = window + BIAS_V
    v = c.s["cycle"].v(p)
    if round(100 * (1 - math.exp(-v))) > 0:
        return ["about ", c.n("cycle", p, "pct_under_log"), " under the actual"]
    if round(100 * (math.exp(-v) - 1)) > 0:
        return ["about ", c.n("cycle", p, "pct_over_log"), " over the actual"]
    return ["neither under nor over the actual: about ", c.n("cycle", p, "pct_under_log" if v >= 0 else "pct_over_log")]


def bias_figures(c: Ctx) -> list[Seg]:
    """Both bias figures with their start years (Paul, 2026-10-19), from the cycle file."""
    return ["in back-tests over expansion years (start years ", *start_years(c, BIAS_EXP), ", the ", Lit("ref", "E-058"), " back-test's) the median county's five-year total ran ",
            *lean(c, BIAS_EXP), " after the centring correction (", Lit("ref", "E-117"), "); over the full housing cycle (start years ",
            *start_years(c, BIAS_FULL), "), which includes the ", *start_years(c, BIAS_BUST), " bust when it ran high, it ran ",
            *lean(c, BIAS_FULL), " (validation/baseline_cycle_bias.json, ", Lit("ref", "E-108b"), ")"]


@functools.lru_cache(maxsize=1)
def ma_limits_section() -> str:
    """The numbered limits list of docs/MODEL_AND_ASSUMPTIONS.md (up to the next numbered list's section)."""
    text = MA_DOC.read_text()
    start = text.find("1. **Undevelopable land is not removed.**")
    if start < 0:
        raise BriefError("Model and Assumptions: limits list not found")
    end = text.find("\n## ", start)
    return text[start:end if end > 0 else len(text)]


def ma_limit(n: int) -> tuple[str, str]:
    """(bold title, likely-bias words) of limit n in docs/MODEL_AND_ASSUMPTIONS.md, so the briefs quote the limits text."""
    m = re.search(rf"^\s*{n}\. \*\*(.+?)\*\*(.*)$", ma_limits_section(), re.M)
    if not m:
        raise BriefError(f"Model and Assumptions limit {n} not found")
    b = re.search(r"\*Likely bias: ([^*]+)\*( for [^.;]+)?", m.group(2))
    return m.group(1).strip().rstrip("."), ((b.group(1).strip().rstrip(".") + (b.group(2) or "")) if b else "")


def title_segs(title: str) -> list[Seg]:
    """A limit title with its digit runs as literals (limit 3's '3–6')."""
    out: list[Seg] = []
    title = re.sub(r"(\d)\s*[\u2013\u2014]\s*(\d)", r"\1 to \2", title)
    for part in re.split(r"(\d+ to \d+)", title):
        if part:
            out.append(Lit("lim", part) if re.fullmatch(r"\d+ to \d+", part) else part)
    return out


def mm_portland_row(c: Ctx) -> int:
    rows = c.s["card"].v("/retrocasts")
    hits = [j for j, r in enumerate(rows) if r.get("case") == "portland_rip_2020"]
    if len(hits) != 1:
        raise BriefError("calibration card: one Portland retrocast expected")
    return hits[0]


def mm_power_row(c: Ctx) -> int:
    rows = c.s["power"].v("/rows")
    hits = [j for j, r in enumerate(rows) if r.get("row") == "portland_rip_2020"]
    if len(hits) != 1:
        raise BriefError("E-108c power: one Portland row expected")
    return hits[0]


def mm_lever_bias() -> str:
    """The missing-middle lever's bias direction from the lever library (levers/missing_middle.yaml)."""
    return yaml.safe_load((ROOT / "levers/missing_middle.yaml").read_text())["bias"]["direction"]


def mm_caution(c: Ctx, words: str = "Likely high") -> list[Seg]:
    """D-223 (Paul, 2026-10-19): the caution beside every missing-middle headline: results likely run high; in the
    Portland retrocast the central estimate was about N times the measured outcome (calibration card, anchored)."""
    pc = f"/retrocasts/{mm_portland_row(c)}"
    return [f"{words}: missing-middle results likely run high. In the Portland retrocast the central estimate (",
            c.n("card", pc + "/forecast_80pct/p50", "int"), ") was about ", c.n("card", pc + "/log_error", "ratio_exp_neg"),
            "× the measured outcome in ", Lit("lim", "2 to 4"), " unit buildings (", c.n("card", pc + "/actual", "int"),
            "); part of the gap is measurement (", Lit("ref", "E-074"), ", ", Lit("ref", "D-099"), ")."]


def mm_caution_plain(card: dict) -> str:
    """The D-223 caution as plain text for the app (app/display_rules.json), from the calibration card. The stored text keeps
    its range dash; the app shows it in words (plainDeep at the loader, D-366)."""
    r = next(x for x in card["retrocasts"] if x.get("case") == "portland_rip_2020")
    return (f"Likely high: missing-middle results likely run high. In the Portland retrocast the central estimate "
            f"({fmt_int(r['forecast_80pct']['p50'])}) was about {round(math.exp(-r['log_error']))}× the measured outcome in 2\u20134 unit "
            f"buildings ({fmt_int(r['actual'])}); part of the gap is measurement (E-074, D-099).")


SENS_HEAD = "Sensitivity ("
SENS_TAIL = ("but that correction is untested on unseen cases and overcorrected on the cases checked (four of five now run low); "
             "the true effect likely lies between.")


def mm_sensitivity(c: Ctx) -> list[Seg]:
    """D-287 (Paul, 2026-10-24): beside every Pennsylvania and New Hampshire missing-middle and HB 2185 result, in Paul's
    words: blind tests show these estimates likely run high; the Census-basis uptake rate of revision candidate 1 (D-286,
    not adopted; validation/revision1/sensitivity.json) and how it did on the cases checked."""
    return [SENS_HEAD, Lit("ref", "D-287"), "): blind tests show these estimates likely run high; a Census-basis uptake rate would put "
            "PA missing middle near ", c.n("rev1", "/near/pa_missing_middle", "homes"), " and ", Lit("ref", "HB 2185"), " near ",
            c.n("rev1", "/near/pa_hb2185", "homes"), " (New Hampshire missing middle near ", c.n("rev1", "/near/nh_missing_middle", "homes"),
            "), ", SENS_TAIL]


def mm_sensitivity_block(c: Ctx) -> list[Seg]:
    """Lane f6/headline: the D-287 note as an item of a Pennsylvania brief's "Other ways to estimate this" block: Paul's
    words, Pennsylvania's own figures only (New Hampshire's figure is in New Hampshire's results)."""
    return [SENS_HEAD, Lit("ref", "D-287"), "): blind tests show these estimates likely run high; a Census-basis uptake rate would put "
            "Pennsylvania's missing middle near ", c.n("rev1", "/near/pa_missing_middle", "homes"), " and ", Lit("ref", "HB 2185"), " near ",
            c.n("rev1", "/near/pa_hb2185", "homes"), ", ", SENS_TAIL]


def mm_sensitivity_doc(c: Ctx) -> list[Seg]:
    """D-4xx (docs lane, economist review finding 12): the D-287 note as the two submission documents print it: it names
    missing middle and HB 2185, and says fresh and held-out tests, because Spokane, one of them, was a tuning case."""
    segs = mm_sensitivity(c)
    assert isinstance(segs[2], str) and segs[2].startswith("): blind tests show")
    return ["Missing middle and ", Lit("ref", "HB 2185"), ". ", *segs[:2], segs[2].replace("blind tests show", "fresh and held-out tests show", 1), *segs[3:]]


def _e191_ok(c: Ctx) -> None:
    """D-347: the note below states a stop; refuse to write it if the readings say otherwise."""
    e = c.s["e191"]
    if (e.v("/experiment") != "E-191" or e.v("/development_gate") != "stop" or e.v("/loco_beats_freeze3")
            or not e.v("/folds/portland_rip_2020/chosen") < e.v("/production_rate")
            or sorted(e.v("/folds/portland_rip_2020/fit_on")) != ["austin_home_2023", "mpls_2040_2019"]):
        raise BriefError(f"{E191} no longer reads as a stop with Minneapolis and Austin below freeze-3's rate: rewrite the D-347 note")


def e191_note(c: Ctx, short: bool = False) -> list[Seg]:
    """D-347 (Paul, 2026-11-08, "1, then what's next"): beside the D-287 note, E-191 closed at its development gate.
    Every number from validation/accuracy/e191/dev_readings.json; the rate Minneapolis and Austin point to is the
    Portland fold's choice (fitted on those two cases). short: the same meaning in fewer words, for the Policy
    Scenario Comparison's page limit (R16)."""
    _e191_ok(c)
    if short:
        return ["Refit (", Lit("ref", "E-191"), ", ", Lit("ref", "D-347"), "; stopped): ", Lit("e191", "freeze-3"), "'s rate stays; held out, "
                "a refit did not beat it. Minneapolis and Austin point to a rate a quarter lower (",
                c.n("e191", "/folds/portland_rip_2020/chosen", "exact"), " against ", c.n("e191", "/production_rate", "exact"),
                "); Portland's starting forecast alone runs above its actual."]
    return ["Refit (", Lit("ref", "E-191"), ", ", Lit("ref", "D-347"), "; stopped, not adopted): a refit of the uptake rate on the "
            "three tuning cases did not beat ", Lit("e191", "freeze-3"), " when each case was held out, so ", Lit("e191", "freeze-3"),
            "'s rate stays. Two of the three cases (Minneapolis, Austin) point to a rate about a quarter lower (",
            c.n("e191", "/folds/portland_rip_2020/chosen", "exact"), " against ", c.n("e191", "/production_rate", "exact"), " homes per ",
            Lit("e191", "1,000 eligible lots"), " a year). In Portland the starting forecast before any reform effect already runs above "
            "the actual count, so the rate alone cannot close its gap."]


def e191_plain(e: dict) -> str:
    """D-347: the same note as plain text (the calibration card is JSON, not an anchored document)."""
    assert e["development_gate"] == "stop" and not e["loco_beats_freeze3"]
    return ("Refit (E-191, D-347; stopped, not adopted): a refit of the uptake rate on the three tuning cases did not beat freeze-3 "
            "when each case was held out, so freeze-3's rate stays. Two of the three cases (Minneapolis, Austin) point to a rate about "
            f"a quarter lower ({fmt_exact(e['folds']['portland_rip_2020']['chosen'])} against {fmt_exact(e['production_rate'])} homes "
            "per 1,000 eligible lots a year). In Portland the starting forecast before any reform effect already runs above the actual "
            "count, so the rate alone cannot close its gap.")


def mm_sensitivity_cell(c: Ctx, base: str | None = None) -> list[Seg]:
    """D-287 in a bill row of the comparison's table (R16): the bill's figure, with the full note in the ranking table's
    missing-middle row. base (D-426): the bill's result pointer in the hb2185 run; a figure below its range says so."""
    below = base is not None and c.s["rev1"].v("/near/pa_hb2185") < c.s["hb2185"].v(base + "/p10")
    return [SENS_HEAD, Lit("ref", "D-287"), "): near ", c.n("rev1", "/near/pa_hb2185", "homes"), " on a Census basis",
            *([", below this bill's range"] if below else []), " (note below the scenarios table)."]


def mm_sensitivity_state(c: Ctx, fips: str) -> list[Seg]:
    """D-287 in a current-law brief's missing-middle pointer line (R16): this state's figure; the full note is in the
    missing-middle brief."""
    k = {"42": "pa_missing_middle", "33": "nh_missing_middle"}[fips]
    name = {"42": "PA", "33": "New Hampshire"}[fips]
    return [SENS_HEAD, Lit("ref", "D-287"), "): blind tests show these estimates likely run high; a Census-basis uptake rate would put ",
            name, " missing middle near ", c.n("rev1", f"/near/{k}", "homes"), *([" and ", Lit("ref", "HB 2185"), " near ",
            c.n("rev1", "/near/pa_hb2185", "homes")] if fips == "42" else []), ", ", SENS_TAIL]


def mm_sensitivity_plain(sens: dict) -> str:
    """D-287: the same note as plain text for the app (app/display_rules.json), from validation/revision1/sensitivity.json."""
    b = sens["near"]
    assert sens["cases_checked"]["run_low"] == 4 and sens["cases_checked"]["cases"] == 5
    return (f"Sensitivity (D-287): blind tests show these estimates likely run high; a Census-basis uptake rate would put PA missing "
            f"middle near {fmt_int(b['pa_missing_middle'])} and HB 2185 near {fmt_int(b['pa_hb2185'])} (New Hampshire "
            f"missing middle near {fmt_int(b['nh_missing_middle'])}), {SENS_TAIL}")


def reach_uncertain_share(c: Ctx, short: bool = False) -> list[Seg]:
    """D-228 (Paul, 2026-10-19): beside every HB 2185 headline, the part of its statewide estimate from municipalities where
    its reach is uncertain (pipeline/reach_uncertain.py: the bill run minus a paired run without Philadelphia and Pittsburgh)."""
    s = "reach"
    if short:  # the comparison's table cell (R16): the same figure, the method and the gap named briefly
        return ["From municipalities where reach is uncertain: about ", c.n(s, "/share_of_statewide/p50", "pct", dp=1), " (central ",
                c.n(s, "/from_uncertain/p50", "homes"), " homes; Philadelphia and Pittsburgh, by a paired run; other unnamed classes not separated)."]
    return ["From municipalities where reach is uncertain: about ", c.n(s, "/share_of_statewide/p50", "pct", dp=1),
            " of the statewide estimate (central ", c.n(s, "/from_uncertain/p50", "homes"), " homes; ",
            c.n(s, "/share_range/low", "pct", dp=1), " to ", c.n(s, "/share_range/high", "pct", dp=1), " when the two runs are compared at matching percentiles, not draw by draw), from "
            "Philadelphia and Pittsburgh, by a paired run without them on the same draws. Home rule, optional plan and optional "
            "charter municipalities that are not cities or boroughs are not separated in this figure."]


def mm_alternative_cell(c: Ctx) -> list[Seg]:
    """D-228: the alternative estimate in a bill row of the comparison's table (R16): the same figure and label, fewer words.
    D-431: on the current model version; the Census-basis figure beside it is from an earlier one."""
    return ["Alternative estimate (", Lit("ref", "E-074"), ", held, not adopted): about ",
            c.n("e074pa", E074_P50, "homes"), " homes on the current model version (the Census-basis figure is from an earlier one), "
            "re-tuned to city outcomes; not this bill's figure, no odds."]


def mm_alternative_row(c: Ctx) -> list[Seg]:
    """D-228 in the comparison's ranking-table row (R16, trimmed for D-287): both states' alternative estimates, fewer words."""
    return ["Alternative estimate (", Lit("ref", "E-074"), ", held, not adopted): re-tuned to measured city outcomes, Pennsylvania "
            "would be about ", c.n("e074pa", E074_P50, "homes"), " homes (New Hampshire: about ",
            c.n("e074nh", E074_P50, "homes"), ") on the current model version (the Census-basis figures are from an earlier one); "
            "context only, no odds."]


def mm_alternative_block(c: Ctx, full: bool = True) -> list[Seg]:
    """Lane f6/headline: the alternative as an item of the "Other ways to estimate this" block, whose item name already
    says how it was set (R16: fewer words, same facts; the one-page brief the shortest form)."""
    if not full:
        return ["Held, not adopted (", Lit("ref", "E-074"), "): about ", c.n("e074pa", E074_P50, "homes"), " homes for the missing-middle "
                "benchmark on the current model version (the Census-basis figure below is from an earlier one); a benchmark "
                "figure, not a bill's, with no odds."]
    return ["Held, not adopted (", Lit("ref", "E-074"), "): the missing-middle benchmark's central estimate for Pennsylvania "
            "would be about ", c.n("e074pa", E074_P50, "homes"), " homes on the current model version (the Census-basis figures "
            "are from an earlier one). It was run on the benchmark, not on any bill, so beside a bill it is context only; "
            "no odds are shown for missing-middle results."]


def mm_alternative(c: Ctx, with_nh: bool = False) -> list[Seg]:
    """D-228 (Paul, 2026-10-19, C1): the held E-074 re-tune's missing-middle central estimate, labelled as an alternative
    estimate not adopted; Pennsylvania, and New Hampshire beside it where the row shows both states. Two significant figures
    on every surface (briefs, app, law package). D-431: rerun on the current model version (validation/experiments/e074/rerun);
    the Census-basis figures shown beside it were worked out on an earlier one, and the text says which is which."""
    nh = [" (New Hampshire: about ", c.n("e074nh", E074_P50, "homes"), ")"] if with_nh else []
    return ["Alternative estimate (", Lit("ref", "E-074"), ", held, not adopted): with the missing-middle rate re-tuned to the "
            "measured city outcomes, the missing-middle benchmark's central estimate for Pennsylvania would be about ",
            c.n("e074pa", E074_P50, "homes"), " homes", *nh, ", rerun on the current model version (the Census-basis figures were "
            "worked out on an earlier one). It was run on the benchmark, not on any bill; beside a bill it is "
            "context, not that bill's own figure. No odds are shown for missing-middle results."]


E074_STATE = {"42": "Pennsylvania", "33": "New Hampshire"}


def mm_alternative_plain(run: dict, fips: str) -> str:
    """D-228 (C1): the alternative-estimate line as plain text for the app, per state, from that state's rerun file
    (E074[fips], D-431: the current model version; the Census-basis figure beside it is from an earlier one)."""
    v = pointer_get(run, E074_P50)
    return (f"Alternative estimate (E-074, held, not adopted): with the missing-middle rate re-tuned to the measured city outcomes, "
            f"the missing-middle benchmark's central estimate for {E074_STATE[fips]} would be about {fmt_sig(v, 2)} homes, rerun on the "
            f"current model version (the Census-basis figure was worked out on an earlier one). It was run on the benchmark, not "
            f"on any bill; beside a bill it is context, not that bill's own figure. No odds are shown for missing-middle results.")


def mm_limits_note(c: Ctx, full: bool, portland: bool = True) -> list[list[Seg]]:
    """D-222: the missing-middle limits wherever its results are shown (full brief, Policy Scenario Comparison); the
    one-page brief carries a one-line pointer (R16)."""
    if not full:
        return [["Missing-middle results likely run high (Model and Assumptions ", Lit("ref", "limit 13"), ", ",
                 Lit("ref", "limit 33"), ", ", Lit("ref", "limit 46"), "); the full brief lists the limits."]]
    t13, b13 = ma_limit(13)
    t33, _ = ma_limit(33)
    t46, _ = ma_limit(46)
    lims = [ma_limit(k) for k in (3, 4, 5)]
    j, k = mm_portland_row(c), mm_power_row(c)
    pc, pw = f"/retrocasts/{j}", f"/rows/{k}"
    return [
        [f"Missing-middle results likely run high (lever bias: {mm_lever_bias()}; Model and Assumptions ", Lit("ref", "limit 13"), "): ", t13,
         f" (likely bias: {b13})", *([". In the city retrocasts Portland's outcome, ", c.n("card", pc + "/actual", "int"),
         " units in ", Lit("lim", "2 to 4"), " unit buildings, fell below its range (central ",
         c.n("card", pc + "/forecast_80pct/p50", "int"), "; ", Lit("ref", "D-099"), "); part of the gap is measurement, since that count "
         "misses much of what the model counts as middle housing (", Lit("ref", "E-074"), ", ", Lit("ref", "D-113"), ")."] if portland else
         ["; the Portland retrocast figures are in the ranking table (", Lit("ref", "D-113"), ")."])],
        [t33, " (", Lit("ref", "limit 33"), "; ", Lit("ref", "E-107"), ", ", Lit("ref", "E-108c"), "): measured change ",
         c.n("power", pw + "/effect_share", "dp2"), " of the pre-period level of permits for ", Lit("lim", "2 to 4"), " unit buildings; expected effect over the minimum detectable effect ",
         c.n("power", pw + "/expected_over_mde_placebo", "dp2"), " on the placebo-distribution measure, which governs, and ",
         c.n("power", pw + "/expected_over_mde", "dp2"), " on the diagnostic measure."],
        ["Also simplified (Model and Assumptions ", Lit("ref", "limit 3"), ", ", Lit("ref", "limit 4"), ", ", Lit("ref", "limit 5"), "): ",
         *[seg for i, (t, b) in enumerate(lims) for seg in ([*title_segs(t[0].lower() + t[1:]), f" (likely bias: {b})"] + (["; "] if i < 2 else ["."]))],
         " ", t46, " (", Lit("ref", "limit 46"), "): correcting it alone would raise results; other defects dominate the overstatement",
         *([" (no shared lot inventory, borrowed single-family uptake, existing-stock rents)"] if portland else []), "."],
    ]


FEE_RESPONSE = "implied_output_response_per_1pct_cost_cut"


def model_fee_response(c: Ctx, rng: bool = False) -> list[Seg]:
    """The labels lane's ruling (2026-12-10): the model's fee response is the published run's median (scenarios[fee_benchmark]
    .implied_output_response_per_1pct_cost_cut), with its range; the literature file's own figure is not the model's.
    Each state's brief uses its own run's figure; the literature file's figure only where the run has none."""
    q = None
    if "run" in c.s:
        try:
            q = ptr("scenarios", scen_index(c, "run", "fee_benchmark"), FEE_RESPONSE)
        except Exception:  # noqa: BLE001 (a run without the fee benchmark)
            q = None
    if q and c.s["run"].has(q + "/p50"):
        return ["the model's response in this run, a median of ", c.n("run", q + "/p50", "dp2"), *([" (range ", c.n("run", q + "/p10", "dp2"), " to ",
                                                                  c.n("run", q + "/p90", "dp2"), ")"] if rng else [])]
    return ["the model's marginal response in the literature comparison, ", c.n("k1", "/syntheses/0/glassbox_range/median", "dp2")]


def k1_note(c: Ctx, short: bool = False) -> list[Seg]:
    """Paul's note beside the fee and parking results (D-224): the long-run literature (K1) puts the response higher.
    short (D-426): the same figures and caveats in the comparison's fewer words."""
    g = "/syntheses/0"
    if short:  # D-4xx (docs lane): fewer words for the comparison's page limit, the same figures and caveats
        return ["Long-run studies put the response of construction to cost higher: a median of ", c.n("k1", g + "/result/median", "dp2"),
                " percent more homes per percent of cost removed, against ", *model_fee_response(c),
                " (only ", c.n("k1", g + "/result/n", "int"), " estimates, of the response to price; fees partly fall back on land). σ, the "
                "decisive input here, fails this check; disclosed, its centre kept at the California fit (Model and Assumptions ", Lit("ref", "limit 54"), ")."]
    return ["The long-run literature (", c.n("k1", g + "/result/n", "int"), " US studies) puts the response of construction higher than the "
            "model's: a median of ", c.n("k1", g + "/result/median", "dp2"), " percent more homes for each percent of cost "
            "removed, against ", *model_fee_response(c, rng=True), ". Caveats: only ", c.n("k1", g + "/result/n", "int"),
            " estimates, by different methods, one with standard errors; they measure the response to price, not to development cost; "
            "fees partly fall back on land prices (", Lit("ref", "K7"), "). "
            "σ, the spread of project returns, is the decisive input here and fails this check: the response at its central value and "
            "the median of the model's responses lie below the lowest published estimate, and only the top of the model's range reaches "
            "it; σ is fitted across California counties, not estimated as a cause; disclosed, its centre kept at the California fit "
            "(Model and Assumptions ", Lit("ref", "limit 54"), ", ", Lit("ref", "D-273"), ")."]


def parking_cost_note(c: Ctx) -> list[Seg]:
    """D-273, D-459 (Paul, 2026-12-10: fix the mismatch at the source): the cost-per-space draws now centre on the stated
    central cost, so the note says what that cost assumes (limit 55)."""
    b = f"/parameters/{c.s['med'].v('/index')['parking_cost_per_space']}"
    return ["The parking result uses a central cost of $", c.n("med", b + "/draw_median", "sig2"), " a space, mostly surface parking; "
            "the share of structured parking is a judgment no cited study measures for Pennsylvania (Model and Assumptions ", Lit("ref", "limit 55"), ")."]


COST_CHANGE = ("parking_benchmark", "fee_benchmark", "approval_clock_scenario", "single_stair_scenario",
               "manufactured_housing_scenario", "lot_size_cap_scenario")


def over_side_note(fee: bool) -> list[Seg]:
    """D-228 (Paul, 2026-10-19: fee limits in both directions): what could make the cost-change results run high, shown
    beside the required understatement note. D-4xx (docs lane, economist review finding 2): the sentence names the parking
    and fee results, so it cannot be read as being about the ADU, missing-middle and transit-oriented increments."""
    out: list[Seg] = ["So the parking and fee results run low in an economy like the expansion years and high in one like the bust years; "
                      "no saving is taken up by land prices (Model and Assumptions limit forty-four); no regional household-growth limit caps them (limit eight)"]
    if fee:
        out += ["; and the fee benchmark's ", Lit("def", "$50,000"), " per home is above most documented Pennsylvania fees "
                "(the documented-fee figure is beside the result)"]
    return out + ["."]


def statewide_share_note(key: str) -> list[Seg]:
    """D-228 (red-team H3): the cost-change levers' statewide share of projects that pay today. Manufactured housing and
    the lot-size cap's split channel size the cost change from each county's own costs; the starting share is still one."""
    base = ("The cost change acts on one statewide judgment share of projects that pay today, through the spread of project "
            "returns (σ), applied to each county's current-law homes; each county's own values against its costs do not set "
            "that starting share (Model and Assumptions limit seven).")
    if key == "manufactured_housing_scenario":
        return [base + " The size of the cost change is computed from each county's own cost floor and structure price."]
    if key == "lot_size_cap_scenario":
        return [base + " This applies to the new-subdivision channel; the split channel sizes its change from each county's "
                "own split pro forma against Houston's."]
    return [base]


def fee_basis(c: Ctx, r: str, short: bool = False) -> list[Seg]:
    """D-228 (red-team H4): the fee headline's basis beside it, with the documented-fee companion. short (D-426): the
    comparison states the basis in its benchmark list, so its table cell keeps the companion only."""
    j = scen_index(c, r, "fee_companion_documented_fees")
    b = ptr("scenarios", j, "increment_vs_baseline", "five_year_total")
    head = [] if short else ["Basis: the challenge's assumed fee of ", Lit("def", "$50,000"), " per home, cut by ", Lit("def", "50%"), ". "]
    return [*head, "The same cut on each county's documented (or pooled) fee level adds ", *c.rng(r, b), " homes (central ",
            c.n(r, b + "/p50", "homes"), ").", *(fee_range(c, plain=short) if "fl" in c.s and r in ("run", "pa") and c.s[r].v("/state_fips") == "42" else [])]


def fee_range(c: Ctx, plain: bool = False) -> list[Seg]:
    """Paul (2026-12-10): beside every fee benchmark result, Pennsylvania's documented fee range and its source
    (validation/fee_levels.json, a transform of assumptions/fees_pooled.json level_prior; pipeline/fee_levels.py)."""
    if plain:  # the comparison, for non-technical readers (judging panel): the source in words, the file in the Overview
        return [" Pennsylvania's documented fees run about $", c.n("fl", "/pa_low", "sig2"), " to $", c.n("fl", "/pa_high", "sig2"),
                " per home (medians by density class, from the local fee records the model uses, as of ", c.text("fl", "/as_of"), ")."]
    return [" Pennsylvania's documented fees run about $", c.n("fl", "/pa_low", "sig2"), " to $", c.n("fl", "/pa_high", "sig2"),
            " per home (density-class medians, ", c.text("fl", "/source"), " level_prior, ", c.text("fl", "/as_of"), ")."]


def understatement_note(c: Ctx, lot_based: bool = True) -> list[Seg]:
    """Paul's required note on the parking and fee results (docs/MODEL_AND_ASSUMPTIONS.md limit 23). lot_based=False leaves
    out the closing sentence on the ADU, missing-middle and transit-oriented increments, so a caller can place it after the
    over-side note (D-4xx (docs lane), economist review finding 2); the required wording itself is unchanged."""
    # Paul's ruling of 2026-12-10 on the economist review: the earlier "understated" statement is replaced, everywhere, by
    # PARKING_FEE_LEAN, word for word; the baseline's errors, which these increments carry, stay disclosed with both figures.
    out: list[Seg] = [PARKING_FEE_LEAN, " The parking and fee increments are a change applied to the current-law baseline's homes, "
            "so they also carry its errors: ", *bias_figures(c), " (Model and Assumptions ", Lit("ref", "limit 23"), ")."]
    return out + ([" ", LOT_BASED_NOTE] if lot_based else [])


PARKING_FEE_LEAN = ("Parking and fee effects could run high or low. Higher parking costs would make the effects larger; fee savings "
                    "that partly go into land prices would make them smaller. Net direction uncertain.")


LOT_BASED_NOTE = "The ADU, missing-middle and transit-oriented increments do not depend on the baseline level."


def cycle_offset_note(c: Ctx) -> list[Seg]:
    """D-4xx (docs lane, economist review finding 6): the bias by county type and why the full-cycle figure is near zero.
    Every figure from validation/baseline_cycle_bias.json."""
    e, f, b = BIAS_EXP, BIAS_FULL, BIAS_BUST
    u = lambda w, k: c.n("cycle", f"{w}/{k}/median_signed_log_error", "pct_under_log")  # noqa: E731
    return ["In suburban and urban counties it ran about ", u(e, "suburban"), " and ", u(e, "urban"), " under in expansions and about ",
            u(f, "suburban"), " and ", u(f, "urban"), " under over the full cycle; the full-cycle figure near zero is two opposite errors "
            "cancelling (log +", c.n("cycle", e + BIAS_V, "dp2"), ", about ", c.n("cycle", e + BIAS_V, "pct_under_log"),
            " under, in expansions; ", c.n("cycle", b + BIAS_V, "dp2"), " in the bust), not a forecast without bias."]


def top_counties(c: Ctx, r: str, base: str, n: int = 5) -> tuple[list, list]:
    counties = c.s[r].v(base)
    order = sorted(range(len(counties)), key=lambda j: (-counties[j]["five_year_total"]["p50"], counties[j].get("geoid", "")))[:n]
    rows = []
    for j in order:
        t = f"{base}/{j}/five_year_total"
        rows.append([[c.text(r, f"{base}/{j}/name") if "name" in counties[j] else c.n(r, f"{base}/{j}/geoid", "str")],
                     c.rng(r, t), [c.n(r, t + "/p50", "homes")]])
    return [["County"], ["Range"], ["Central"]], rows


def by_year(c: Ctx, r: str, base: str) -> tuple[list, list]:
    rows = []
    for j in range(5):
        t = f"{base}/by_year/{j}"
        rows.append([[c.year("run", f"/forecast_years/{j}")], [c.n(r, t + "/p10", "homes")], [c.n(r, t + "/p50", "homes")], [c.n(r, t + "/p90", "homes")]])
    return [["Year"], ["Low (", Lit("quantile", "P10"), ")"], ["Central (", Lit("quantile", "P50"), ")"], ["High (", Lit("quantile", "P90"), ")"]], rows


def tornado_table(c: Ctx, r: str, sens: str, n: int = 5) -> tuple[list, list]:
    base = ptr("sensitivity", "scenarios", sens, "tornado")
    rows = []
    for j in range(min(n, len(c.s[r].v(base)))):
        t = f"{base}/{j}"
        rows.append([[c.text(r, t + "/label")], [c.text(r, t + "/evidence")],
                     [c.n(r, t + "/low_value"), " → ", c.n(r, t + "/result_at_low")],
                     [c.n(r, t + "/high_value"), " → ", c.n(r, t + "/result_at_high")]])
    return [["Assumption"], ["Evidence"], ["Low setting → homes"], ["High setting → homes"]], rows


DISTRICT_CAVEAT = "District ranges likely understate uncertainty"  # D-241 (Paul 2026-10-21)
# The experiment id of the adopted within-county district split ("" = none adopted); set only when its one score passed.
ADOPTED_DISTRICT_SPLIT = "E-181"
DISTRICT_TOP = 10  # rows per chamber in the full brief's district table (largest central increments); every district is in the run file and the app


def districts_blocks(c: Ctx, r: str, scenario: str | None, all_types: bool = False, reach: bool = False) -> list[tuple]:
    lr = "/long_range_context/counts"
    di = "/district_increments"
    out: list[tuple] = []
    have_inc = scenario is not None and c.s[r].has(f"{di}/scenarios") and scenario in c.s[r].v(f"{di}/scenarios")
    if scenario is not None and not have_inc and c.s[r].has(f"{di}/not_split/{escape_token(scenario)}"):
        return [("p", ["District results are not split for this lever: ", c.text(r, f"{di}/not_split/{escape_token(scenario)}"), "."])]
    if scenario is not None and not have_inc:  # D-271: no district split, no district section (the balance counts are not assessed)
        return [("p", ["District results are not split for this lever: the run's district results cover the benchmark "
                       "scenarios, the ADU bills and the levers the run splits by district (district_increments)."])]
    if have_inc:
        scen_ids = c.s[r].v(f"{di}/scenarios")
        main = "adu_all_types" if all_types and "adu_all_types" in scen_ids else scenario
        det = all_types and main == "adu_all_types"
        e181 = c.s[r].has(f"{di}/allocation_uncertainty/experiment") and c.s[r].v(f"{di}/allocation_uncertainty/experiment") == "E-181"
        how = ("shared out to its districts by where homes were built in the county in recent years, with a range from how far that rule missed "
               "before (in counties with a place the bill does not reach, only the districts outside that place). Each range is therefore a "
               "county figure allocated by construction history, not an estimate placed where eligible lots or transit stops are. The rule was "
               "tested on all homes permitted, not on the homes a reform adds, so these ranges are likely too narrow (Model and "
               "Assumptions limit fifty-seven). ") if e181 else (
               "shared out to its districts by population (the district balance's shares; in counties with a place the bill does not reach, "
               "only the population outside that place). Each range is therefore a county figure allocated from counties by population, not an "
               "estimate placed where eligible lots or transit stops are. ")
        out.append(("p", ["Homes the reform adds over the five forecast years in each legislative district: each county's added homes, draw by draw, "
                          + how + "The districts with the "
                          "largest central figures are shown; every district is in the run file, and the app's district map covers the two ADU bills only. "
                          "Districts the reform does not reach show no homes added."]))
        adopted = bool(ADOPTED_DISTRICT_SPLIT) and c.s[r].has(f"{di}/allocation_uncertainty/experiment") \
            and c.s[r].v(f"{di}/allocation_uncertainty/experiment") == ADOPTED_DISTRICT_SPLIT
        if not adopted:  # D-241: until the run carries the adopted within-county district split
            out.append(("p", [DISTRICT_CAVEAT + ": each county's homes are shared out to its districts by population, with no allowance for where "
                              "in the county they are built, so district ranges are likely too narrow."]))
        for label, ch in (("State House districts", "lower"), ("State Senate districts", "upper")):
            n = len(pointer_get(c.s[r].data, f"{di}/{ch}"))
            # every pointer the ranking reads is recorded (c.s[r].v), so the pruned extract ranks the same way
            hp = lambda i: f"{di}/{ch}/{i}/homes_added_five_year/{escape_token(main)}"
            reached = [i for i in range(n) if c.s[r].has(hp(i) + "/reached") and c.s[r].v(hp(i) + "/reached") is True]
            p50 = lambda i: c.s[r].v(hp(i) + "/homes_added_five_year/p50")
            top = sorted(reached, key=lambda i: (-p50(i), i))[:DISTRICT_TOP]
            if not top:
                continue
            rows = []
            for i in top:
                b = f"{di}/{ch}/{i}"
                inc = f"{b}/homes_added_five_year/{escape_token(main)}/homes_added_five_year"
                row = [[c.text(r, b + "/district")], [*c.rng(r, inc), " (central ", c.n(r, inc + "/p50", "homes"), ")"]]
                if det:
                    d2 = f"{b}/homes_added_five_year/adu_benchmark/homes_added_five_year"
                    row.append([*c.rng(r, d2)] if c.s[r].has(d2) and c.s[r].v(d2) else ["none"])
                if reach:
                    row.append(reach_cell(c, ch, c.s[r].v(b + "/district")))
                rows.append(row)
            heads = [[label[:-1].replace("districts", "district")], ["Homes added, range"]] + ([["Detached ADUs alone"]] if det else []) + \
                    ([["Reach"]] if reach else [])
            out.append(("table", heads, rows, set(range(1, len(heads) - (1 if reach else 0)))))
        if reach:
            out += reach_district_blocks(c)
    # D-246, D-271: the five-year balance of homes against households is not assessed, so no district balance and no
    # count of areas short of homes is shown, only the measure's name and why.
    out.append(("p", BALANCE_NOT_ASSESSED))
    return out


BALANCE_NOT_ASSESSED: list[Seg] = ["Shortage balance by district and county (household growth against new homes over the five years): not assessed. "
                                   "The five-year market balance failed its registered sanity check (", Lit("ref", "D-246"), "), so no balance and no "
                                   "count of districts or counties short of homes is shown."]


def reach_cell(c: Ctx, ch: str, district: str) -> list[Seg]:
    """D-228: a district's reach state under HB 2185 (pipeline/reach_uncertain.py): uncertain where at least the stated
    share of its people live in Philadelphia or Pittsburgh; its range is shown either way."""
    p = f"/districts/{ch}/{escape_token(district)}"
    if not c.s["reach"].has(p):
        return ["Reached"]
    share = [c.n("reach", p + "/share_of_people_in_the_two_cities", "pct", dp=0), " of its people in the two cities"]
    return ["Reach uncertain (", *share, ")"] if c.s["reach"].v(p + "/reach_uncertain") else ["Reached (", *share, ")"]


def reach_district_blocks(c: Ctx) -> list[tuple]:
    """D-228 (Paul, 2026-10-19): every district flagged "Reach uncertain" under HB 2185, with its range (a third state, distinct
    from "Not reached"; the flag rests on the share of the district's people in Philadelphia or Pittsburgh)."""
    out: list[tuple] = [("p", ["Reach uncertain (a third state, distinct from not reached): districts where at least ",
                               c.n("reach", "/district_threshold", "pct", dp=0), " of the people (latest census) live in Philadelphia or "
                               "Pittsburgh, whose reach under the bill is uncertain (project reading; a question for counsel). Their ranges "
                               "are the bill run's, shared out within counties like every district (pipeline/reach_uncertain.py); the share of each district's people in "
                               "the two cities is in the run file. Home rule, optional plan and optional charter municipalities that are "
                               "not cities or boroughs are not flagged here: no official list of municipal forms is in the project's data."])]
    for label, ch in (("State House district", "lower"), ("State Senate district", "upper")):
        flagged = sorted(d for d, v in c.s["reach"].v(f"/districts/{ch}").items() if v["reach_uncertain"])
        rows = []
        for d in flagged:
            b = f"/districts/{ch}/{escape_token(d)}"
            inc = b + "/homes_added_five_year"
            rows.append([[c.text("reach", b + "/district")], [*c.rng("reach", inc), " (central ", c.n("reach", inc + "/p50", "homes"), ")"],
                         [c.n("reach", b + "/share_of_people_in_the_two_cities", "pct", dp=0)], ["Reach uncertain"]])
        out.append(("table", [[label], ["Homes added, range"], ["People in the two cities"], ["Reach"]], rows, {1, 2}))
    return out


def net_homes_blocks(c: Ctx, r: str, with_mh_lever: bool = False) -> list[tuple]:
    nh = "/value_gap/net_homes_five_year"
    mh = nh + "/manufactured_homes_placed_not_in_permit_counts/five_year"
    items = [["New homes permitted ", *c.rng(r, nh + "/new_permitted"), " plus long-term vacant homes returned to use, net, ",
              *c.rng(r, nh + "/vacant_returned_net"), ", gives net homes of ", *c.rng(r, nh + "/total"), " (central ",
              c.n(r, nh + "/total/p50", "homes"), ")."],
             ["Separate line, not in permit counts: manufactured homes placed, ", *c.rng(r, mh), " (central ", c.n(r, mh + "/p50", "homes"),
              "). They are never added to permit counts."]]
    return [("ul", items)]


def sources_table(c: Ctx) -> tuple[list, list]:
    rows = []
    for j, row in enumerate(c.s["run"].v("/reproduce/data_versions")):
        b = f"/reproduce/data_versions/{j}"
        rows.append([[c.text("run", b + "/source", code=True)],
                     [c.text("run", b + "/version")] if "version" in row else ["not stated"],
                     [c.n("run", b + "/fetched_at", "prefix", chars=10)] if row.get("fetched_at") else ["not stated"],
                     [c.n("run", b + "/table_sha256", "prefix", code=True)] if row.get("table_sha256") else ["not stated"]])
    return [["Source"], ["Vintage"], ["Fetched"], ["Table checksum (first characters)"]], rows


# D-228: digit-free names of the scored retrocasts (validation/calibration_card.json case ids).
RETRO_NAMES = {"ca_adu_2017": "California's ADU laws", "nh_adu_2017": "New Hampshire's ADU law",
               "mpls_2040_2019": "Minneapolis's citywide plan", "portland_rip_2020": "Portland's Residential Infill Project",
               "austin_home_2023": "Austin's HOME rules", "houston_lot_size_2013": "Houston's minimum lot size"}


LEVER_FILES = {"commercial_by_right_scenario": "levers/commercial_land_by_right.yaml", "lot_size_cap_scenario": "levers/min_lot_size_caps.yaml",
               "approval_clock_scenario": "levers/permit_shot_clocks.yaml", "single_stair_scenario": "levers/single_stair.yaml",
               "manufactured_housing_scenario": "levers/manufactured_housing.yaml", "office_conversion_scenario": "levers/adaptive_reuse.yaml"}
LEVER_CHECK_WORDS = {
    "none": "The lever library records no out-of-sample check for it{extra}; humming criterion eight is met by grading its evidence "
            "limited with a stated bias direction, not by a test (validation/humming.json).",
    "not confirmed": "Its one outcome check, a pre-registered sign check, was not confirmed (humming criterion eight, validation/humming.json).",
    "within-pool leave-one-out (not out-of-sample)": "Its pooled split rate passes a leave-one-out check within the places it is pooled "
            "from, which is not out of sample (humming criterion eight, validation/humming.json).",
}
# A check the lever library records that is not out of sample, named beside "no out-of-sample check" (out_of_sample_source).
LEVER_EXTRA = {"commercial_by_right_scenario": " (an in-sample Florida check exists)"}


def lever_check(block: str) -> str:
    """D-228 review: a lever's outcome check in words, from its row in humming criterion eight (out_of_sample)."""
    rows = next(cr for cr in load_json(ROOT / HUMMING)["criteria"] if cr["id"] == 8)["levers"]
    oos = next(r["out_of_sample"] for r in rows if r["file"] == LEVER_FILES[block])
    if oos not in LEVER_CHECK_WORDS:
        raise SystemExit(f"humming criterion eight: no wording for out_of_sample {oos!r} ({block})")
    return LEVER_CHECK_WORDS[oos].replace("{extra}", LEVER_EXTRA.get(block, ""))


def back_tested(spec: Spec) -> bool:
    """D-271 (Paul, 2026-10-22): the result's method was back-tested: the current-law baseline (state brief), or a
    scenario whose mechanism has retrocasts in the app's display rules (as tested_how reads them). Odds are shown only
    then; every other result shows its range alone."""
    if spec.kind == "state":
        return True
    rules = load_json(ROOT / DISPLAY_RULES)["confidence"]["validation"]
    mech = rules["scenario_mechanism"].get(spec.scenario if spec.kind != "lever" else spec.block)
    return bool(mech and rules["mechanisms"].get(mech, {}).get("retrocasts"))


def override_clause(which: str, full: bool = True, city: bool = False) -> list[Seg]:
    """D-273 (from D-252): the scored retrocasts ran with override settings, not production's; rerunning them on production
    settings is deferred and disclosed (Paul, 2026-10-22). The one-page Brief carries the short form (R16)."""
    if not full:
        return [which, " used override settings, not production's (", Lit("ref", "D-252"), ")."]
    if city:  # Paul (2026-10-22): rerunning the city retrocasts on production settings is deferred
        return [which, " ran with retrocast override settings, not production's (", Lit("ref", "D-252"), "); rerunning the city cases on "
                "production settings is deferred (", Lit("ref", "D-273"), "), so no past reform has been scored on production's own settings."]
    return [which, " ran with retrocast override settings, not production's (", Lit("ref", "D-252"), "), so no past reform has been "
            "scored on production's own settings."]


def tested_how(spec: Spec, full: bool = True) -> list[Seg]:
    """D-228: how this scenario's method was tested, from the records: the retrocasts the app's display rules map to its
    mechanism (app/display_rules.json, the calibration card's cases), or a plain "not back-tested"."""
    if spec.kind == "state":
        return ["How tested: the current-law baseline is back-tested on revised historical data for past years in every state "
                "(docs/HUMMING.md). Of the five reforms, the ADU and missing-middle methods were back-tested the same way around past "
                "reforms and scored on what followed, every one used in tuning (calibration card); the parking, transit and fee methods are "
                "not back-tested. Revised historical data means some inputs are later releases than those public at each start or reform date, and parameters were tuned in this project (vintage audit, ", Lit("ref", "D-245"), "). ",
                *override_clause("The ADU and missing-middle retrocasts", full, city=True)]
    rules = load_json(ROOT / DISPLAY_RULES)["confidence"]["validation"]
    key = spec.scenario if spec.kind != "lever" else spec.block
    mech = rules["scenario_mechanism"].get(key)
    cases = rules["mechanisms"].get(mech, {}).get("retrocasts", []) if mech else []
    if cases:
        names = [RETRO_NAMES[k] for k in cases]
        return ["How tested: back-tested on revised historical data around past reforms and scored on what followed (", ", ".join(names),
                "); every one was used in tuning, so none is an independent test (calibration card); some inputs are later releases than those public at each start or reform date, and parameters were tuned in this project (vintage audit, ", Lit("ref", "D-245"), "). ",
                *override_clause("Those retrocasts", full, city=mech == "missing_middle")]
    if spec.block == "lot_size_cap_scenario":
        return ["How tested: the split channel's mechanism was back-tested on revised historical data around Houston's minimum lot size "
                "(a case used in tuning, so not an independent test; calibration card; some inputs are later releases than those public at each start or reform date, and parameters were tuned in this project, vintage audit, ", Lit("ref", "D-245"),
                "); the new-subdivision channel is not back-tested. ", *override_clause("The Houston retrocast", full), " ", lever_check(spec.block)]
    if spec.kind == "lever":
        return ["How tested: not back-tested; no past reform isolates this lever. ", lever_check(spec.block)]
    return ["How tested: not back-tested; no past reform has been scored for this scenario."]


def method_tested() -> list[tuple]:
    # lane f6/headline (R16): the vintage caveat is in the line above, and the fresh cases lead with the test record's verdict
    return [("p", ["Where a scenario has retrocasts (line above), each ran on data from before its reform (in later releases, line above) "
                   "and was scored on what followed (docs/MODEL_AND_ASSUMPTIONS.md, the calibration card and the vintage audit, ", Lit("ref", "D-245"), "). Results "
                   "against published studies are labelled literature benchmark; designers knew the published conclusion "
                   "(docs/LITERATURE-BENCHMARKS.md). " + REFORM_TEST_LINE[:-len(" (test record).")] + ": the fresh cases Raleigh and Grand "
                   "Rapids, scored once (", Lit("ref", "D-083"), "; validation protocol two beside it, ", Lit("ref", "D-281"), "), both fail, running "
                   "high; their difference-in-differences gate (", Lit("ref", "D-084"), ") is kept as registered, though its pre-trend test is "
                   "strict and few cases pass it (", Lit("ref", "D-273"), ")."])]


def editable() -> list[tuple]:
    # D-270 (R16): the same facts in fewer words
    return [("p", ["Editable assumptions: in assumptions/, each with range, source and evidence label; pin one with "
                   "--set <id>=<value> and rerun (new run ID)."])]


def subject_phrase(c: Ctx, spec: Spec) -> list[Seg]:
    if spec.kind == "reform":
        return ["under " + SCEN[spec.scenario]["name"]]
    if spec.kind == "bill":
        return ["under ", c.text("bill", "/bill")]
    return [LEVER[spec.block]["subject"]]


def build(spec: Spec, sources: dict[str, Src], rels: dict[str, str]) -> tuple[Doc, Doc]:
    c = Ctx(sources)
    st = state_name(c)
    full_href = "full.html"
    if spec.kind == "state":
        return build_state(c, spec, rels)
    r = "run"
    if spec.kind in ("reform", "bill"):
        i = scen_index(c, r, spec.scenario)
        if c.s[r].has(ptr("scenarios", i, "not_available")):
            return not_available_docs(c, spec, rels, i, st)
        base = (f"/{spec.headline_block}/increment_vs_baseline/five_year_total" if spec.headline_block
                else ptr("scenarios", i, "increment_vs_baseline", "five_year_total"))
        noun, measure = "more homes would be permitted", "addition"
    else:
        i = None
        base, _ = lever_headline(spec.block)
        if spec.block == "manufactured_housing_scenario":
            noun, measure = "additional manufactured homes are likely to be placed (not building permits)", "addition"
        elif spec.block == "office_conversion_scenario":
            noun, measure = "homes from office conversion are likely to be added by the programme grant (not building permits)", "addition"
        else:
            noun, measure = "more homes would be permitted", "addition"

    if spec.kind == "reform":
        title = [st, ": ", SCEN[spec.scenario]["title"],
                 ", homes likely to be permitted relative to current law, ", *years(c)]
        why = SCEN[spec.scenario]["why"]
    elif spec.kind == "bill":
        title = [st, " ", c.text("bill", "/bill"), ": homes likely to be permitted relative to current law, ", *years(c)]
        why = SCEN[spec.scenario]["why"]
        if spec.headline_block == "adu_all_types_scenario":
            why = ("Every ADU type the bill allows: detached backyard homes on single-family lots with room, plus garage "
                   "conversions, interior conversions and attached additions, each with its own size, cost and rent, times the "
                   "share where one pays off and an uptake rate borrowed from California; ADUs that local rules already allow, "
                   "and homes that would have been built anyway, are subtracted.")
    else:
        ref = "no conversion programme" if spec.block == "office_conversion_scenario" else "current law"
        title = [st, ": ", LEVER[spec.block]["short"].capitalize(), f", estimated effect relative to {ref}, ", *years(c)]
        why = LEVER[spec.block]["why"]

    subject = subject_phrase(c, spec)
    opener = "Relative to no conversion programme" if spec.block == "office_conversion_scenario" else "Relative to current law"
    tested = back_tested(spec)
    if c.s[r].v(base + "/p50") == 0:
        # D-271: odds wording only for a back-tested result
        lead = [opener + ", the estimate is no added homes in at least ", c.odds(r, base + "/quantiles/p50", "odds_qle"),
                " simulated futures. "] if tested else [opener + ", the central estimate is no added homes. "]
        head = [*lead, "The range is ", *c.rng(r, base), f" homes in {st} over ",
                *years(c), " ", *subject, " (not building permits)."]
    else:
        head = headline(c, r, base, subject, noun, opener)
    # D-228 (Paul, C1): missing-middle results carry no odds line (the model's percentiles overstate certainty where the
    # results likely run high); the held E-074 median is shown beside the headline instead, as an alternative not adopted.
    # D-271 (Paul, 2026-10-22): no odds line for a result that is not back-tested; the range above stands alone.
    odds = mm_alternative(c) if spec.scenario == "missing_middle_benchmark" else odds_line(c, r, base, measure) if tested else []
    ctx_line = baseline_context(c, r, base) if spec.kind != "lever" or spec.block not in ("manufactured_housing_scenario", "office_conversion_scenario") else \
        ["These homes are outside the building-permit count; current-law permits over the same years are ", *c.rng("run", "/baseline/five_year_total"), "."]
    meta = meta_line(c, spec)
    panel = decisive_panel(c, spec, r, i)
    panel_brief = ("p", decisive_line(c, spec, r, i))  # D-271 (A5): one line on the one-page brief; the panel is in the full brief
    limits = limits_for(c, spec, r, False)

    mm = spec.scenario == "missing_middle_benchmark"
    brief = Doc(title, rels, "brief")
    brief.add("p", meta, "meta")
    brief.add("p", head, "headline")
    if mm:
        brief.add("p", mm_upper_end(c), "caution")
    if is_adu_spec(spec):
        brief.add("p", adu_high(c), "caution")
    if spec.scenario == "fee_benchmark":
        brief.add("p", fee_basis(c, r))
    if odds and not mm:
        brief.add("p", odds)
    if spec.bill == "hb2185":
        brief.add("p", reach_uncertain_share(c))
    brief.add("p", ctx_line)
    if mm:
        other_estimates(c, brief, odds, intro=False)
    brief.add("p", ["Why: " + why])
    brief.add("p", tested_how(spec, full=False))
    extra_brief_lines(c, spec, brief)
    if spec.bill not in ("hb2186", "sb1346", "hb2185"):  # bill briefs carry it inside their pointer line (R16)
        brief.add("p", lens_brief_line(c, spec))
    brief.add("h2", ["Limits next to the number"])
    brief.add("ul", limits)
    brief.add("p", conditions_line(c))
    brief.add(*panel_brief)
    brief.add("p", reproduce_line(c, full_href, spec.state), "meta")

    full = Doc(title, rels, "full")
    full.add("p", meta, "meta")
    full.add("h2", ["Bottom line"])
    full.add("p", head, "headline")
    if mm:
        full.add("p", mm_upper_end(c), "caution")
    if is_adu_spec(spec):
        full.add("p", adu_high(c), "caution")
    if spec.scenario == "fee_benchmark":
        full.add("p", fee_basis(c, r))
    if not mm:
        full.add("p", odds)
    if spec.bill == "hb2185":
        full.add("p", reach_uncertain_share(c))
    full.add("p", ctx_line)
    full.add("p", conditions_line(c))
    if mm:
        other_estimates(c, full, odds)
    full.add("h2", ["What is modelled"])
    what_is_modelled(c, spec, full, i)
    full.add("h2", ["Method chain and the math"])
    method_chain(c, spec, full, i, why)
    full.add("h3", ["Year by year, additions over current law"])
    full.add("table", *by_year(c, r, base.rsplit("/", 1)[0]), {1, 2, 3})
    full.add("h3", ["Where the homes come from (largest five counties by central estimate)"])
    counties_base = (f"/{spec.headline_block}/counties" if spec.headline_block else ptr("scenarios", i, "counties") if i is not None else
                     "/office_conversion_scenario/homes_added_by_programme/counties" if spec.block == "office_conversion_scenario"
                     else f"/{spec.block}/counties")
    full.add("table", *top_counties(c, r, counties_base), {1, 2})
    full.add("h2", ["Uncertainty: what decides the range"])
    full.add(*panel)
    if spec.kind in ("reform", "bill"):
        full.add("h3", ["Largest swings (one setting pinned at its low and high values, others varying)"])
        full.add("table", *tornado_table(c, r, SCEN[spec.scenario]["sens"]), {2, 3})
    else:
        lever_pin_table(c, spec, full)
        lever_variants(c, spec, full)
    full.add("h2", ["Five Lenses: feasibility review"])
    for b in lens_blocks(c, spec):
        full.add(*b)
    if spec.bill in ("hb2186", "sb1346"):
        full.add("h2", ["Durability: limiting practices side by side"])
        full.add("p", durability_line(c, spec))
        for b in durability_blocks(c, spec):
            full.add(*b)
    full.add("h2", ["District results"])
    for b in districts_blocks(c, r, spec.scenario if spec.kind != "lever" else spec.block, all_types=spec.bill in ("hb2186", "sb1346"),
                              reach=spec.bill == "hb2185"):
        full.add(*b)
    full.add("h2", ["Limits and disclosures"])
    full.add("ul", limits_for(c, spec, r, True) + lever_limits(c, spec))
    full.add("h2", ["What skeptics argue"])
    full.add("p", [(SCEN[spec.scenario] if spec.kind != "lever" else LEVER[spec.block])["skeptic"]])
    full.add("h2", ["How the method was tested"])
    full.add("p", tested_how(spec))
    for b in method_tested():
        full.add(*b)
    full.add("h2", ["Sources and vintages"])
    full.add("table", *sources_table(c))
    full.add("p", ["Assumption files: ", *join([c.text("run", f"/assumptions_versions/{j}") for j in range(len(c.s['run'].v('/assumptions_versions')))]), "."])
    full.add("h2", ["Reproduce and edit"])
    full.add("p", reproduce_line(c, None, spec.state))
    # D-463 (R16): the editable-assumptions line joins the data-mode paragraph, so the full brief keeps its page limit
    # with the downturn note (D-458) beside the reproduce line
    full.add("p", ["Data mode: ", c.text("run", "/reproduce/data_mode"), ". ", c.text("run", "/reproduce/note"), " ",
                   *[seg for _, segs in editable() for seg in segs]])
    return brief, full


def join_groups(groups: list[list[Seg]], sep: str = ", ") -> list[Seg]:
    """Flattened groups of segments with a separator between groups."""
    out: list[Seg] = []
    for k, g in enumerate(groups):
        out += ([sep] if k else []) + g
    return out


def join(items: list[Seg], sep: str = ", ") -> list[Seg]:
    out: list[Seg] = []
    for k, it in enumerate(items):
        if k:
            out.append(sep)
        out.append(it)
    return out


def meta_line(c: Ctx, spec: Spec) -> list[Seg]:
    kind = {"state": "State brief", "reform": "Reform brief", "bill": "Bill brief",
            "lever": "Policy lever brief (one variant shown; others in the run JSON)"}[spec.kind]
    segs: list[Seg] = [f"{kind} · Glassbox · run ", c.rid("run"), " · outcome: ", c.text("run", "/outcome")]
    if spec.kind == "bill":
        # Paul's ruling of 2026-12-10: a bill that died says so in the record's exact words (status.outcome)
        st = "/status/outcome" if "outcome" in (c.s["bill"].v("/status") or {}) else "/status/last_action"
        segs += [" · bill status as of ", c.text("bill", "/status/as_of"), ": ", c.text("bill", st)]
    return segs


def adu_parts_line(c: Ctx, r: str, i: int) -> list[Seg]:
    """D-175: the parts of an all-types ADU headline, each its own line inside the figure. D-288: a run with the shared
    lot ledger carries its parts in adu_all_types_scenario/parts (each type's homes on the shared lots); older runs keep
    the standalone paths."""
    shared = c.s[r].has("/adu_all_types_scenario/parts_on_shared_lots")  # D-288 runs only
    det = "/adu_all_types_scenario/parts_on_shared_lots/detached/five_year_total" if shared else ptr("scenarios", i, "increment_vs_baseline", "five_year_total")
    segs: list[Seg] = ["Included in the figure above: detached ADUs ", *c.rng(r, det), " (central ", c.n(r, det + "/p50", "homes"), ")"]
    for key, name in (("garage_conversion", "garage conversions"), ("interior_conversion_or_junior_adu", "interior conversions"),
                      ("attached_addition", "attached additions")):
        t = f"/adu_all_types_scenario/parts_on_shared_lots/{key}/five_year_total" if shared else f"/adu_types_variant/components/{key}/five_year_total"
        segs += [f"; {name} ", *c.rng(r, t), " (central ", c.n(r, t + "/p50", "homes"), ")"]
    if shared:
        return segs + [". Each part's range is its own; the types share one lot inventory (each lot counted once), so the ranges do not add up."]
    return segs + [". Each part's range is its own; the parts are summed draw by draw, so the ranges do not add up."]


# A run's reproduce command starts with the setup and data steps: `make data` (fixture runs) or `make data-live`
# (live runs, D-218). The model command after them is what a bill's overlay.command names (D-234 bug fix).
REPRODUCE_PREFIXES = ("make setup && make data-live && ", "make setup && make data && ")


def published_run(run: dict, name: str) -> dict:
    """D-247: a run labelled tod_rail_only (made with --allow-rail-only-tod because the frequent-bus-stop table was missing)
    is never published."""
    if run.get("tod_rail_only"):
        raise BriefError(f"{name}: the run counted rail stations only for TOD (tod_rail_only, D-247); rebuild data/processed/frequent_bus_stops.parquet and rerun")
    return run


def run_command_body(cmd: str) -> str:
    """The model command of a run's reproduce string, without its setup and data prefix."""
    for p in REPRODUCE_PREFIXES:
        if cmd.startswith(p):
            return cmd[len(p):]
    return cmd


def extra_brief_lines(c: Ctx, spec: Spec, doc: Doc) -> None:
    if spec.headline_block == "adu_all_types_scenario":
        doc.add("p", adu_parts_line(c, "run", scen_index(c, "run", "adu_benchmark")))
        # The other ADU bill's own run is its overlay command exactly (D-175).
        if run_command_body(c.s["compare"].v("/reproduce/command")) != c.s["bill2"].v("/overlay/command"):
            raise BriefError("the comparison run is not the other ADU bill's own run (bills/definitions/<bill>.json overlay.command)")
        other = "/adu_all_types_scenario/increment_vs_baseline/five_year_total"
        if spec.bill == "sb1346":
            ac = "/approval_clock_scenario/increment_vs_baseline/five_year_total"
            k = next(j for j, cl in enumerate(c.s["bill"].v("/clauses")) if cl["id"] == "approval_deadline")
            doc.add("p", ["The bill's ", c.n("bill", f"/clauses/{k}/values/deadline_days", "exact"), "-day deemed-approval clause adds a "
                          "separate ", *c.rng("run", ac), " ADUs (central ", c.n("run", ac + "/p50", "homes"), "), not included above. "
                          "The House version, ", c.text("bill2", "/bill"), ", covers Philadelphia and Pittsburgh (", Lit("ref", "Title 53"),
                          " reading); its own bill run, on the same all-types measure: ", *c.rng("compare", other), " (central ",
                          c.n("compare", other + "/p50", "homes"), ")."])
        else:
            doc.add("p", ["The Senate version, ", c.text("bill2", "/bill"), ", amends the Municipalities Planning Code (",
                          c.text("dur", sb1346_reading(c, "dur")), "); its own bill run, on the same all-types measure: ", *c.rng("compare", other),
                          " (central ", c.n("compare", other + "/p50", "homes"), "), plus its deemed-approval clause on a separate line."])
    if spec.bill in ("hb2186", "sb1346"):
        # R16 (one page): the one-page brief points to the full brief, which carries the summary line and the table.
        durability_check(c)
        # D-237 (V6): the five-lens strip shares this pointer line, so the page stays within its one-page limit (R16).
        doc.add("p", ["Full brief: durability where ", c.text("bill", "/bill"), " and ", c.text("bill2", "/bill"), " differ (scan "
                      "of limiting practices; not legal advice). ", *lens_brief_line(c, spec)])
    if spec.bill == "hb2185":
        mm = ptr("scenarios", scen_index(c, "compare", "missing_middle_benchmark"), "increment_vs_baseline", "five_year_total")
        doc.add("p", ["The run allows up to ", c.n("bill", "/overlay/set/middle_max_units", "exact"), " homes per building and "
                      "removes parking minimums for them. The missing-middle benchmark, for comparison: ",
                      *c.rng("compare", mm), " (central ", c.n("compare", mm + "/p50", "homes"), "). ", *lens_brief_line(c, spec, short=True)])
    if spec.block == "office_conversion_scenario":
        g = "/office_conversion_scenario/programme_grant_per_added_home"
        doc.add("p", ["Public grant per added home, in draws where the grant adds homes: $", *c.rng("run", g, "sig2"), " (central $",
                      c.n("run", g + "/p50"), ")."])


def sb1346_reading(c: Ctx, src: str) -> str:
    """Pointer to the reading the law package states for SB 1346's reach (pa_durability.json reach_readings, composed
    from the reach rows; D-204)."""
    for j, r in enumerate(c.s[src].v("/reach_readings")):
        if r["bill"] == "SB 1346":
            return f"/reach_readings/{j}/reading"
    raise BriefError("docs/generated/runs/pa_durability.json has no SB 1346 reach reading: rerun make law-loopholes")


def dur_bill(spec: Spec) -> tuple[str, str]:
    """This bill's number and the other's, as the durability document writes them."""
    return ("HB 2186", "SB 1346") if spec.bill == "hb2186" else ("SB 1346", "HB 2186")


def durability_check(c: Ctx) -> None:
    """The durability document must cite the same runs as this brief (its own run and the other ADU bill's)."""
    ids = {c.s["run"].v("/run_id"), c.s["compare"].v("/run_id")}
    for e in c.s["dur"].v("/estimates"):
        if not {r["run_id"] for r in e["runs"]} <= ids:
            raise BriefError("docs/generated/runs/pa_durability.json cites other runs than the bill briefs: rerun make law-loopholes")


def durability_line(c: Ctx, spec: Spec) -> list[Seg]:
    """The durability summary line (D-196; in the full brief since the R16 amendment, the one-page brief points to it):
    where the two bills differ on a loophole, the bill that leaves more open; from the law package's loophole scan
    (docs/generated/runs/pa_durability.json)."""
    durability_check(c)
    items: list[Seg] = []
    for j, d in enumerate(c.s["dur"].v("/differences")):
        b = f"/differences/{j}"
        # The line names the bills only; the sections that close each loophole are in the table below it (D-204).
        seg: list[Seg] = [c.text("dur", b + "/label"), ": ", c.text("dur", b + "/wider/status"), " in ", c.text("dur", b + "/wider/bill"), ", ",
                          c.text("dur", b + "/narrower_status"), " in ", c.text("dur", b + "/closing/bill")]
        if "caveat" in d:
            seg += ["; ", c.text("dur", b + "/caveat")]
        items += (["; "] if items else []) + seg
    return ["Durability, where the two ADU bills differ (scan of both bills' text for limiting practices; not legal advice): ", *(items or ["no difference"]),
            ". Side-by-side table and homes at stake below."]


def durability_blocks(c: Ctx, spec: Spec) -> list[tuple]:
    """Full-brief section (D-196): every loophole type side by side, the sections that address them, and homes at
    stake (model estimates from the bills' own runs, marked while they wait on pending inputs)."""
    durability_check(c)
    rows = []
    for j, r in enumerate(c.s["dur"].v("/rows")):
        cells = []
        for k in ("hb2186", "sb1346"):
            cell: list[Seg] = [c.text("dur", f"/rows/{j}/{k}/status")]
            if "section" in r[k]:
                cell += [" (", c.text("dur", f"/rows/{j}/{k}/section"), ")"]
            cells.append(cell)
        rows.append([[c.text("dur", f"/rows/{j}/label")], *cells, [c.text("dur", f"/rows/{j}/grade")]])
    heads = [["Limiting practice"], [c.text("dur", "/bills/0/bill"), " ", c.text("dur", "/bills/0/version")], [c.text("dur", "/bills/1/bill"), " ", c.text("dur", "/bills/1/version")], ["Evidence grade"]]
    est = []
    for j, e in enumerate(c.s["dur"].v("/estimates")):
        b = f"/estimates/{j}"
        label = ["range "] if e["interval"] == "eighty_percent" else ["approximate range with no stated coverage level (difference of the two runs' percentiles) "]
        # Both directions of bias (D-201): each reason, low or high; conflicting reasons make the direction uncertain.
        why: list[Seg] = []
        for k, x in enumerate(e["biases"]):
            why += (["; "] if why else []) + [f"{x['direction']}: ", c.text("dur", f"{b}/biases/{k}/reason")]
        est.append([c.text("dur", b + "/bill"), ", ", c.text("dur", b + "/label"), ": ", c.n("dur", b + "/p50", "homes"), " homes at stake over five years (",
                    *label, c.n("dur", b + "/p10", "homes"), " to ", c.n("dur", b + "/p90", "homes"), "); ", c.text("dur", b + "/status"), " (pushes it ", *why, ")",
                    "; run ", *join([c.rid("dur", f"{b}/runs/{k}/run_id") for k in range(len(e["runs"]))], " and "), "."])
    return [("p", ["Each bill's text was scanned for the limiting-practice types in the law package's library: practices other states' legislatures "
                   "have since prohibited (snapshot ", c.text("dur", "/as_of"), "). The evidence grade is shown for each: an enacted prohibition "
                   "shows that a legislature acted against a practice, not how often towns used it. A practice is closed or partly open where the "
                   "bill's own text addresses it; the section is shown. This describes effects and tradeoffs; it is not legal advice."]),
            ("table", heads, rows, set()),
            ("p", ["Homes at stake where a practice stays open (model estimates from the bills' own runs):"]),
            ("ul", est)]


def what_is_modelled(c: Ctx, spec: Spec, doc: Doc, i: int | None) -> None:
    if spec.kind == "reform":
        doc.add("p", ["The benchmark: ", *SCEN[spec.scenario]["defn"](c, "run", i), ". It is a contest benchmark, not a pending bill."])
        return
    if spec.kind == "lever":
        doc.add("p", ["Variant run: ", c.text("run", f"/{spec.block}/label"), ". One variant shown; others in the run JSON."])
        if c.s["run"].has(f"/{spec.block}/measure"):
            doc.add("p", ["Measure: ", c.text("run", f"/{spec.block}/measure"), "."])
        return
    b = "bill"
    doc.add("ul", [["Bill: ", c.text(b, "/bill"), ", ", c.text(b, "/title"), "."],
                   ["Prime sponsor: ", c.text(b, "/prime_sponsor"), "; printer's number ", c.n(b, "/printers_number", "exact"),
                    "; ", c.text(b, "/session"), "."],
                   ["Status as of ", c.text(b, "/status/as_of"), ": ",
                    c.text(b, "/status/outcome") if "outcome" in (c.s[b].v("/status") or {}) else c.text(b, "/status/last_action"), " (",
                    Link("official bill page", c.s[b].v("/source/bill_page_url")), ")."],
                   ["How the run reads it: ", c.text(b, "/overlay/note")]])
    kinds = {"default": "the benchmark's default value", "structural": "built into the scenario", "set": "sets a parameter",
             "flag": "a run flag", "not_modeled": "not modeled"}
    rows = []
    for k, cl in enumerate(c.s[b].v("/clauses")):
        rows.append([[c.text(b, f"/clauses/{k}/section")], [c.text(b, f"/clauses/{k}/reading")],
                     [kinds.get(c.s[b].v(f"/clauses/{k}/model/kind"), "see bill file")]])
    doc.add("h3", ["Clauses and how the model uses each"])
    doc.add("table", [["Section"], ["What it does"], ["In the model"]], rows)


def method_chain(c: Ctx, spec: Spec, doc: Doc, i: int | None, why: str) -> None:
    doc.add("p", ["Added homes in each county and year = eligible sites × the share where a project pays off at local rents, "
                  "costs and the required return × uptake × homes per project × how much new supply local demand absorbs × "
                  "builder capacity − homes that would have been built anyway. Counties are summed draw by draw over paired "
                  "simulated futures, so the reform and current law face the same economy."])
    doc.add("p", ["For this result: " + why])
    r = "run"
    items: list[list[Seg]] = []
    if spec.scenario == "adu_benchmark":
        d = ptr("scenarios", i, "decisive_assumption", "transfer_by_type")
        for t in c.s[r].v(d).keys():
            items.append(["Transfer factor from California, ", t, " counties: about ", c.n(r, f"{d}/{escape_token(t)}/factor_geometric_centre", "dp2"),
                          " (", c.n(r, f"{d}/{escape_token(t)}/factor_80pct_normal_approx/0", "dp2"), " to ",
                          c.n(r, f"{d}/{escape_token(t)}/factor_80pct_normal_approx/1", "dp2"), ")."])
        if c.s[r].has(ptr("scenarios", i, "current_law_alone_five_year")):
            cl = ptr("scenarios", i, "current_law_alone_five_year")
            items.append(["ADUs current local rules would bring anyway (not added to the baseline, subtracted from the increment): ",
                          *c.rng(r, cl), " (central ", c.n(r, cl + "/p50", "homes"), ")."])
        sb = ptr("scenarios", i, "side_by_side", "all_adu_types_five_year_total")
        if c.s[r].has(sb):
            items.append(["All ADU types (garage and interior conversions, junior ADUs, attached additions; not the benchmark): ",
                          *c.rng(r, sb), " (central ", c.n(r, sb + "/p50", "homes"), ")."])
    elif spec.scenario == "parking_benchmark":
        items.append(["Spaces required per home today: ", c.n(r, ptr("scenarios", i, "spaces_required_per_home", "p50"), "dp1"),
                      "; spaces builders still provide when minimums are removed: ",
                      c.n(r, ptr("scenarios", i, "spaces_built_anyway_per_home", "p50"), "dp1"), "."])
    elif spec.scenario == "tod_benchmark":
        items.append(["Homes within the radius of major stops today, outside already-dense tracts: ", c.n(r, ptr("scenarios", i, "station_area_homes"), "sig3"), "."])
        sv = ptr("scenarios", i, "sensitivity")
        for j in range(len(c.s[r].v(sv))):
            items.append(["Variant ", c.text(r, f"{sv}/{j}/variant"), ": central ", c.n(r, f"{sv}/{j}/five_year_total_p50", "homes"), "."])
    elif spec.scenario == "fee_benchmark":
        resp = ptr("scenarios", i, "implied_output_response_per_1pct_cost_cut")
        items.append(["Median over the simulation draws: ", c.n(r, resp + "/p50", "dp1"), "% more homes per ", c.n(r, resp, "keynum"),
                      "% cut in development cost (range ", c.n(r, resp + "/p10", "dp1"), " to ", c.n(r, resp + "/p90", "dp1"),
                      "%). The literature note's model figure differs slightly: it is the response to a very small cost change, drawn over two "
                      "inputs (the share of projects that pay and σ), where this is the run's finite cut over all four cost inputs."])
        k = scen_index(c, r, "fee_companion_documented_fees")
        fc = ptr("scenarios", k, "increment_vs_baseline", "five_year_total")
        items.append(["Companion on each county's documented or pooled fee level (same cut, smaller saving): ", *c.rng(r, fc),
                      " (central ", c.n(r, fc + "/p50", "homes"), "); saving per home about $",
                      c.n(r, ptr("scenarios", k, "saving_per_home_by_county_type", "suburban", "p50")), " in suburban counties."])
    elif spec.kind == "lever":
        items.append(["Method: ", c.text(r, f"/{spec.block}/method")])
        if spec.block == "single_stair_scenario":
            ch = "/single_stair_scenario/channels_five_year"
            items.append(["Cost channel (the result): ", *c.rng(r, ch + "/cost"), "; small-lot channel (possible additional effect, evidence limited): ",
                          *c.rng(r, ch + "/small_lots"), "."])
    items = [x for x in items if x]
    if items:
        doc.add("ul", items)
    # lane f6/headline (R16): the same facts in fewer words
    doc.add("p", ["Each county's inputs and increment are in the cited run file (pruned to what this brief reads); the command "
                  "below remakes the full run."])


def lever_pin_table(c: Ctx, spec: Spec, doc: Doc) -> None:
    lv = f"/levers/{spec.block}"
    pins = c.s["pins"].data["levers"][spec.block]["pins"]
    rows = []
    for j in range(min(5, len(pins))):
        t = f"{lv}/pins/{j}"
        rows.append([[c.text("pins", t + "/label")], [c.text("pins", t + "/evidence")],
                     [c.n("pins", t + "/low_value"), " → ", c.n("pins", t + "/result_at_low")],
                     [c.n("pins", t + "/high_value"), " → ", c.n("pins", t + "/result_at_high")]])
    doc.add("h3", ["Largest swings among the lever's inputs (pinned reruns)"])
    doc.add("table", [["Assumption"], ["Evidence"], ["Low setting → homes"], ["High setting → homes"]], rows, {2, 3})


def lever_variants(c: Ctx, spec: Spec, doc: Doc) -> None:
    ov = f"/{spec.block}/other_variants"
    variants = c.s["run"].v(ov) if c.s["run"].has(ov) else []
    rows = []
    for j, v in enumerate(variants):
        key = "five_year_total" if "five_year_total" in v else "homes_added_by_programme"
        if v.get(key) is None:
            continue
        rows.append([[c.text("run", f"{ov}/{j}/variant", code=True)], c.rng("run", f"{ov}/{j}/{key}"), [c.n("run", f"{ov}/{j}/{key}/p50", "homes")]])
    if rows:
        doc.add("h3", ["Other readings of the lever (same run)"])
        doc.add("table", [["Variant"], ["Range"], ["Central"]], rows, {1, 2})


def lever_limits(c: Ctx, spec: Spec) -> list[list[Seg]]:
    if spec.kind != "lever":
        return []
    out = [["Not modeled, from the lever's own record: ", c.text("run", f"/{spec.block}/limits")]]
    if c.s["run"].has(f"/{spec.block}/not_additive"):
        out.append(["Not additive: ", c.text("run", f"/{spec.block}/not_additive"), "."])
    return out


def not_available_docs(c: Ctx, spec: Spec, rels: dict[str, str], i: int, st: str) -> tuple[Doc, Doc]:
    """Paul (2026-11-30): a scenario the run publishes with no figure (rail stop data missing) gets its reason and its
    limits, and no number, range, odds or 0 anywhere in the brief."""
    r = "run"
    title = [st, ": ", SCEN[spec.scenario]["title"], ", homes likely to be permitted relative to current law, ", *years(c)]
    head = [SCEN[spec.scenario]["title"], f" in {st}: ", c.text(r, ptr("scenarios", i, "not_available")), "."]
    lim_ptr = ptr("scenarios", i, "limits")
    lims = [[c.text(r, f"{lim_ptr}/{j}")] for j in range(len(c.s[r].v(lim_ptr)))] if c.s[r].has(lim_ptr) else []
    docs = []
    for kind in ("brief", "full"):
        d = Doc(title, rels, kind)
        d.add("p", meta_line(c, spec), "meta")
        d.add("p", head, "headline")
        d.add("h2", ["Limits"])
        d.add("ul", lims)
        d.add("p", reproduce_line(c, "full.html", spec.state), "meta")
        docs.append(d)
    return docs[0], docs[1]


def build_state(c: Ctx, spec: Spec, rels: dict[str, str]) -> tuple[Doc, Doc]:
    st = state_name(c)
    r = "run"
    b = "/baseline/five_year_total"
    title = [st, ": homes likely to be permitted under current law and five benchmark reforms, ", *years(c)]
    head = ["Under current law, an estimated ", *c.rng(r, b), f" homes are likely to be permitted in {st} over ", *years(c),
            " (range; central estimate ", c.n(r, b + "/p50", "homes"), "), compared with ",
            c.n(r, "/baseline/recent_annual_mean"), " a year recently."]
    odds = odds_line(c, r, b, "total")
    rows = []
    for name in SCEN_ORDER:
        i = scen_index(c, r, name)
        t = ptr("scenarios", i, "increment_vs_baseline", "five_year_total")
        if c.s[r].has(ptr("scenarios", i, "not_available")):  # Paul (2026-11-30): the reason, no figure and no 0
            na = c.text(r, ptr("scenarios", i, "not_available"))
            rows.append([[SCEN[name]["title"]], [na], ["not shown"], ["not shown"]])
            continue
        rows.append([[SCEN[name]["title"]], c.rng(r, t), [c.n(r, t + "/p50", "homes")],
                     [c.n(r, t + "/p50", "pct_of", path2=b + "/p50", dp=1)]])
    table = ([["Reform, relative to current law"], ["Added homes, range"], ["Central"], ["Share of current law"]], rows, {1, 2, 3})
    panel = decisive_panel(c, spec, r, None)
    limits = limits_for(c, spec, r, False)

    brief = Doc(title, rels, "brief")
    brief.add("p", meta_line(c, spec), "meta")
    brief.add("p", head, "headline")
    brief.add("p", odds)
    brief.add("p", ["Why: each county's recent permit level is carried forward with its own past swings, under the stated "
                    "economy; each reform adds homes from eligible sites, the share that pays off and uptake seen after real reforms."])
    brief.add("p", tested_how(spec, full=False))
    brief.add("table", *table)
    brief.add("p", lens_brief_line(c, spec))
    brief.add("h2", ["Limits next to the number"])
    brief.add("ul", limits)
    brief.add("p", conditions_line(c))
    brief.add("p", decisive_line(c, spec, r, None))  # D-271 (A5): one line; the panel is in the full brief
    brief.add("p", reproduce_line(c, "full.html", spec.state), "meta")

    full = Doc(title, rels, "full")
    full.add("p", meta_line(c, spec), "meta")
    full.add("h2", ["Bottom line"])
    full.add("p", head, "headline")
    full.add("p", odds)
    full.add("p", conditions_line(c))
    full.add("h2", ["Five benchmark reforms, relative to current law"])
    full.add("table", *table)
    full.add("p", ["Reforms are run one at a time on the same simulated futures; their results are not additive."])
    full.add("h2", ["Method chain and the math"])
    full.add("p", ["Current law: each county's permits are carried forward from their recent level (fitted to ",
                   c.year(r, "/history_years/0"), " to ", c.year(r, "/history_years/1"), "), with shocks drawn from its own "
                   "history that fade at rate ρ about ", c.n(r, "/persistence/rho_estimate", "dp2"), " a year (estimated from ",
                   c.n(r, "/persistence/counties_used", "int"), " counties), and scaled by the share of projects that pay off "
                   "at the stated rates and costs. Counties are summed draw by draw."])
    full.add("p", ["Napkin check: the central pace is ", c.n(r, "/napkin_check/ratio_to_recent_pace", "dp2"),
                   "× the recent pace (review band one half to one and a half)."])
    full.add("h3", ["Year by year, current law"])
    full.add("table", *by_year(c, r, "/baseline"), {1, 2, 3})
    full.add("h3", ["Net homes and the separate manufactured-homes line"])
    for blk in net_homes_blocks(c, r):
        full.add(*blk)
    full.add("h2", ["Uncertainty: what decides the range"])
    full.add(*panel)
    full.add("h2", ["Five Lenses: feasibility review"])
    for b in lens_blocks(c, spec):
        full.add(*b)
    if spec.bill in ("hb2186", "sb1346"):
        full.add("h2", ["Durability: limiting practices side by side"])
        full.add("p", durability_line(c, spec))
        for b in durability_blocks(c, spec):
            full.add(*b)
    full.add("h2", ["District results"])
    for blk in districts_blocks(c, r, None):
        full.add(*blk)
    full.add("h2", ["Limits and disclosures"])
    full.add("ul", limits_for(c, spec, r, True) + [
        ["County medians do not add up to the state median: each is the middle of its own range; state figures are summed draw by draw."]])
    full.add("h2", ["What skeptics argue"])
    full.add("p", ["A flat recent level held through a long expansion cannot be told apart from a lasting tendency to run low "
                   "with one housing cycle in the data; the back-tests show the current-law estimate running low, and the "
                   "decisive panel shows how much the trend-persistence setting moves it."])
    full.add("h2", ["How the method was tested"])
    full.add("p", tested_how(spec))
    for blk in method_tested():
        full.add(*blk)
    full.add("h2", ["Sources and vintages"])
    full.add("table", *sources_table(c))
    full.add("p", ["Assumption files: ", *join([c.text("run", f"/assumptions_versions/{j}") for j in range(len(c.s['run'].v('/assumptions_versions')))]), "."])
    full.add("h2", ["Reproduce and edit"])
    full.add("p", reproduce_line(c, None, spec.state))
    full.add("p", ["Data mode: ", c.text("run", "/reproduce/data_mode"), ". ", c.text("run", "/reproduce/note")])
    for blk in editable():
        full.add(*blk)
    return brief, full


# --------------------------------------------------------------------------- policy scenario comparison

# The Policy Scenario Comparison deliverable (at most four pages, non-technical; Paul, 2026-10-19): the official
# template's sections, every number anchored to the committed run files, written as Markdown to the deliverable's place
# and as HTML (printed to PDF by make briefs-pdf) beside the briefs.
PSC_MD = "docs/POLICY_SCENARIO_COMPARISON.md"
RUN_IDS = "app/public/bundles/provenance.json"  # one run ID per figure: committed_copies names the app's run for each committed run copy (pipeline/run_ids.py)
PSC_HTML = f"{GEN}/policy-scenario-comparison/comparison.html"
COMBOS_CHECKS = "validation/combos/checks.json"  # D-367 combined bills, D-369: featured in the comparison
PSC_RELS = {"run": f"{RUNS}/pa.json", "nh": f"{RUNS}/nh.json", "hb2186": f"{RUNS}/pa_hb2186.json", "sb1346": f"{RUNS}/pa_sb1346.json",
            "hb2185": f"{RUNS}/pa_hb2185.json", "bill_hb2186": "bills/definitions/hb2186.json", "bill_sb1346": "bills/definitions/sb1346.json",
            "bill_hb2185": "bills/definitions/hb2185.json", "bill_hb2155": "bills/definitions/hb2155.json", "cycle": CYCLE, "dur": DUR,
            "card": CARD, "power": POWER, "k1": K1, "e166": E166, "e074pa": E074["42"], "e074nh": E074["33"], "reach": REACH, "med": MED, "rev1": REV1,
            "e191": E191, "combos": COMBOS_CHECKS,
            # D-426: the Spokane result (E-196, scored once) in "What the Tool Cannot Say"
            "e196": "validation/accuracy/e196/result.json", "e196f": "validation/accuracy/e196/forecast.json",
            # D-4xx (docs lane, economist review finding 4): the locked ADU set's pooled result (scored once at model-freeze-3)
            "fa": "validation/final_accuracy.json", "regen": "validation/regeneration_record.json", "fl": FEE_LEVELS, "ids": RUN_IDS}
# Confidence labels follow the app's published display rules (D-174) and the committed validation results; they are read
# here as words, not numbers.
DISPLAY_RULES = "app/display_rules.json"


def range_chance() -> str:
    """Paul's ruled range words (2026-12-11; app/lib/knownFacts.ts RANGE_CHANCE, published in app/display_rules.json
    known_facts.range_chance): "in four of every five of the model's simulated futures". A range is never called "80%"."""
    return load_json(ROOT / DISPLAY_RULES)["known_facts"]["range_chance"]
HUMMING = "validation/humming.json"
ORDINALS = ["First", "Second", "Third", "Fourth", "Fifth"]
PSC_NOTES = {
    "adu_benchmark": "Uptake outside California is the least certain input.",
    "missing_middle_benchmark": "Ran high in the city retrocasts, so it likely leans over.",
    # freeze-5 (D-383, D-387): every parking and TOD result carries the label "disagrees with published evidence"
    # D-4xx (docs lane, economist review finding 3): one stated lean
    "tod_benchmark": "Disagrees with published evidence; net lean unknown (Auckland's strong-market rate and the null Chicago test point high, five upzoning studies low).",
    "parking_benchmark": "Disagrees with published evidence (builders likely drop more spaces); net direction uncertain (note below).",  # Paul, 2026-12-10
    "fee_benchmark": "Net direction uncertain (note below).",  # Paul, 2026-12-10
}
# D-426: each benchmark as run, in the comparison's fewer words (the briefs keep SCEN[k]["defn"] in full)
PSC_DEFN = {
    # D-4xx (docs lane, economist review finding 15): detached only and by right stated; the parking and lot-size lean named
    "adu_benchmark": lambda c, r, i: ["one detached ADU of at least ", Lit("def", "600 sq ft"), " per single-family lot, by right, no added parking "
                                      "(semi-detached not counted, so it leans low)"],
    "missing_middle_benchmark": lambda c, r, i: [Lit("def", "2 to 6"), " homes per building by right, up to ", Lit("def", "3 stories"),
                                                 ", on single-family-only lots; current parking rules apply, though Portland's rate came without "
                                                 "minimums and four homes with their spaces seldom fit the smallest eligible lot (likely high)"],
    "parking_benchmark": lambda c, r, i: ["minimums removed for buildings of two or more homes"],
    # D-4xx (docs lane, economist review blocker 1): the run counts rail stations only, as the ranking row says
    "tod_benchmark": lambda c, r, i: ["higher density within ", c.n(r, ptr("scenarios", i, "radius_miles"), "exact"),
                                      " mi of rail stations, outside the densest tracts (no bus stops yet, so it reads low on "
                                      "Philadelphia and Pittsburgh bus corridors)"],
    "fee_benchmark": lambda c, r, i: ["fees cut by ", Lit("def", "50%"), " from ", Lit("def", "$50,000"), " per home"],
}
# D-426: what drives each benchmark, in the comparison's fewer words (the briefs keep SCEN[k]["why"] in full)
PSC_WHY = {
    "adu_benchmark": "lots with room, times the share where an ADU pays, times an uptake rate borrowed from California.",
    "missing_middle_benchmark": "single-family-only lots, times the rate Portland permitted after its Residential Infill Project, less homes built anyway.",
    "parking_benchmark": "the cost of spaces builders stop providing (they still provide most).",
    "tod_benchmark": "homes near rail stations, times a five-year upzoning rate, times how well mid-rise projects pay locally.",
    "fee_benchmark": "a lower cost, so more projects pay; how many depends on how widely returns vary in a county.",
}
# The comparison's generated text carries no decision or experiment codes (freeze-5 documents rule); Model and
# Assumptions limit numbers stay as plain pointers. The codes are dropped here, so the shared helpers and every brief
# are unchanged.
PSC_CODE = re.compile(r"[DE]-\d+[a-z]?")
_GONE = "\x00"
_GONE_RUNS = [
    (re.compile(r"\s*\(\s*\x00(?:\s*,\s*\x00)*\s*\)"), ""),             # a parenthesis holding only codes
    (re.compile(r"\(\s*\x00(?:\s*,\s*\x00)*\s*[,;]\s*"), "("),           # codes opening a parenthesis
    (re.compile(r"\s*[,;]\s*\x00(?:\s*,\s*\x00)*(?=\s*\))"), ""),       # codes closing a parenthesis
    (re.compile(r"\s*\x00(?:\s*,)?(?=\s)"), ""),                         # any code left in running text, one space kept
    (re.compile(r"\s*\x00\s*,?"), ""),
    (re.compile(r"  +"), " "),
]


def psc_without_codes(segs: list[Seg]) -> list[Seg]:
    """The segments with every decision or experiment reference literal removed and the punctuation it leaves tidied."""
    merged: list[Seg] = []
    for s in segs:
        if isinstance(s, Lit) and s.kind == "ref" and PSC_CODE.fullmatch(s.text):
            s = _GONE
        if isinstance(s, str) and merged and isinstance(merged[-1], str):
            merged[-1] += s
        else:
            merged.append(s)
    out: list[Seg] = []
    for s in merged:
        if isinstance(s, str) and _GONE in s:
            for rx, sub in _GONE_RUNS:
                s = rx.sub(sub, s)
        if s != "":
            out.append(s)
    return out


# D-4xx (docs lane, judging panel): the comparison is non-technical, so model terms are put in plain words. Each phrase must
# be found (a template change that drops one fails the build rather than leaving jargon in place).
PSC_PLAIN = (
    ("In the Portland retrocast the central estimate", "In a back-test on Portland's past reform the central estimate"),
    ("no scored retrocast's effect yet separates from its placebos", "in back-tests on past reforms, no estimated effect yet stands out "
     "from the ordinary year-to-year swings in permits"),
    ("the scored cases were tuning cases, run with override settings", "the past reforms scored so far were also used to set the model"),
    ("a Census-basis uptake rate", "an uptake rate measured on Census permit counts"),
    ("Census-basis", "Census-count"),
    ("on a Census basis", "with that Census-count rate"),
    ("σ, the decisive input here,", "How much project returns vary within a county, the decisive input here,"),
    # f6 polish lane (judging panel round 2): a ratio in words
    ("× the measured outcome", " times the measured outcome"),
    ("Ranges are parametric only, so uncertainty outside the model's structure is not in them", "Ranges show the uncertainty in the "
     "model's inputs only, not in how the model itself is built"),
    # D-463: "disclosed, not re-centred" only came from the parking sentence, which D-459 removed from the comparison
)


# The decisive-input labels are quoted from the run file; where one carries a symbol, the comparison shows its plain words
PSC_LABEL_PLAIN = {"How much project returns vary within a county (σ of log yield)": "How much project returns vary within a county"}


def psc_plain(doc: Doc) -> Doc:
    hit = {a: 0 for a, _ in PSC_PLAIN}

    def fix(segs: list[Seg]) -> list[Seg]:
        out: list[Seg] = []
        for s in segs:
            if isinstance(s, str):
                for a, b in PSC_PLAIN:
                    if a in s:
                        hit[a] += 1
                        s = s.replace(a, b)
            out.append(s)
        return out
    blocks = []
    for b in doc.blocks:
        kind = b[0]
        if kind == "ul":
            b = (kind, [fix(i) for i in b[1]], *b[2:])
        elif kind == "table":
            b = (kind, [fix(h) for h in b[1]], [[fix(cell) for cell in row] for row in b[2]], *b[3:])
        else:
            b = (kind, fix(b[1]), *b[2:])
        blocks.append(b)
    doc.blocks = blocks
    missed = [a for a, n in hit.items() if not n and a not in ("Census-basis", "σ, the decisive input here,", "In the Portland retrocast the central estimate")]
    if missed:
        raise BriefError(f"comparison plain-language pass: phrases not found {missed}")
    return doc


def psc_strip_codes(doc: Doc) -> Doc:
    blocks = []
    for b in doc.blocks:
        kind = b[0]
        if kind == "ul":
            b = (kind, [psc_without_codes(i) for i in b[1]], *b[2:])
        elif kind == "table":
            b = (kind, [psc_without_codes(h) for h in b[1]], [[psc_without_codes(cell) for cell in row] for row in b[2]], *b[3:])
        else:
            b = (kind, psc_without_codes(b[1]), *b[2:])
        blocks.append(b)
    doc.blocks = blocks
    doc.title = psc_without_codes(doc.title)
    return doc


def confidence(c: Ctx, r: str, base: str, scenario: str) -> str:
    """The app's confidence label (D-174): the lowest of three grades. Range width and the past-reform check are computed
    here; the data-tier grade is needed only when both are above low, which is not templated."""
    rules = load_json(ROOT / DISPLAY_RULES)["confidence"]
    rank = {lv: k for k, lv in enumerate(rules["levels"])}  # high 0, medium 1, low 2
    p10, p90 = c.s[r].v(base + "/p10"), c.s[r].v(base + "/p90")
    rg = rules["range"]
    grades: list[tuple[str, str]] = []
    if p10 <= 0 or p90 / p10 > rg["medium_max_ratio"]:
        grades.append(("low", "wide range"))
    elif p90 / p10 > rg["high_max_ratio"]:
        grades.append(("medium", "moderate range"))
    else:
        grades.append(("high", "narrow range"))
    val = rules["validation"]
    cases = set(val["mechanisms"][val["scenario_mechanism"][scenario]]["retrocasts"])
    c5 = next(x for x in load_json(ROOT / HUMMING)["criteria"] if x["id"] == 5)
    rows = [x for x in c5["retrocasts"] if x["case"] in cases]
    if not rows:
        grades.append(("low", "no past reform of this kind scored"))
    elif not all(x["agrees_descriptively"] for x in rows):
        grades.append(("low", "a past reform went against the model's direction"))
    elif any(x["conclusive"] for x in rows):
        grades.append(("high", "a conclusive past-reform check"))
    else:
        grades.append(("medium", "past reforms agree in direction, none conclusive"))
    worst = max(rank[g] for g, _ in grades)
    if worst < rank["low"]:
        raise BriefError(f"{scenario}: confidence above low needs the data-tier grade (data-catalog ledger), not templated here")
    return "low (" + "; ".join(why for g, why in grades if rank[g] == worst) + ")"


# Paul (2026-12-10): no single confidence label; each result shows three plain facts. The comparison gives the range in its
# own columns (four of every five simulated futures, stated above the table), and these two facts beside it.
PSC_DATA = {
    "adu_benchmark": "county parcel counts where usable, else Census estimates; California's uptake",
    "missing_middle_benchmark": "county parcel counts where usable, else Census estimates; Portland's rate",
    "tod_benchmark": "Census homes near rail stations; Auckland's rate",
    "parking_benchmark": "county costs, baseline homes, parking studies",
    "fee_benchmark": "county costs, baseline homes, the contest's fee",
}


def track_record(scenario: str) -> str:
    """Paul (2026-12-10): whether this kind of reform has been tested against a past one, from the committed past-reform
    checks (validation/humming.json criterion 5) and the app's mechanism map (app/display_rules.json)."""
    val = load_json(ROOT / DISPLAY_RULES)["confidence"]["validation"]
    cases = set(val["mechanisms"][val["scenario_mechanism"][scenario]]["retrocasts"])
    c5 = next(x for x in load_json(ROOT / HUMMING)["criteria"] if x["id"] == 5)
    rows = [x for x in c5["retrocasts"] if x["case"] in cases]
    if not rows:
        return "no past reform of this kind tested"
    if not all(x["agrees_descriptively"] for x in rows):
        return "a past reform went the other way"
    if any(x["conclusive"] for x in rows):
        return "a conclusive past-reform test"
    return "past reforms agree in direction, none conclusive"


def psc_facts(k: str) -> list[Seg]:
    return ["Data: ", PSC_DATA[k], ". Track record: ", track_record(k), "."]


def combo_ptr(c: Ctx, cid: str) -> str:
    """The typical-economy pointer of one combination in validation/combos/checks.json, looked up by id (D-367)."""
    hits = [j for j, x in enumerate(c.s["combos"].v("/combinations")) if x["id"] == cid]
    if len(hits) != 1:
        raise BriefError(f"combined bills: {len(hits)} entries with id {cid}")
    return ptr("combinations", hits[0], "typical")


def combo_guard(c: Ctx) -> str:
    """D-369: the comparison's HB 2186 and SB 1346 wording holds only while validation/combos/checks.json shows the pair
    on no shared lots, SB 1346's run differing from HB 2186's only by reach and clock with its reach inside HB 2186's,
    the combined figures equal to HB 2186's own run, above SB 1346 alone, and SB 1346's central at least 90% of
    HB 2186's (so passing both adds little beyond either). Returns the pair's typical-economy pointer."""
    pair = combo_ptr(c, "hb2186+sb1346")
    v = lambda q: c.s["combos"].v(q)
    ok = (v(pair.removesuffix("/typical") + "/shared_lots") is False
          and v("/adu_reach_nesting/reach_max_excess") == 0
          and v("/adu_reach_nesting/flags_differ_only_by_reach_and_clock") is True
          and all(v(f"{pair}/combined/{q}") == v(f"{pair}/alone/hb2186/{q}") for q in ("p10", "p50", "p90"))
          and v(f"{pair}/combined/p50") > v(f"{pair}/alone/sb1346/p50")
          and v(f"{pair}/alone/sb1346/p50") >= 0.9 * v(f"{pair}/alone/hb2186/p50"))
    if not ok:
        raise BriefError("combined bills: the HB 2186 and SB 1346 wording no longer matches validation/combos/checks.json")
    return pair


def mm_below_range(c: Ctx) -> list[Seg]:
    """D-4xx (docs lane, economist review finding 5): say so when both lower missing-middle estimates fall below the
    Pennsylvania benchmark's range; checked from the files, so the sentence cannot outlive a rerun."""
    p10 = c.s["run"].v(ptr("scenarios", scen_index(c, "run", "missing_middle_benchmark"), "increment_vs_baseline", "five_year_total", "p10"))
    lower = [c.s["rev1"].v("/near/pa_missing_middle"), c.s["e074pa"].v(E074_P50)]
    return [" Both lower estimates fall below the range."] if all(x < p10 for x in lower) else []


# Lane f6/headline (second judging round): the test record's verdict on reform effects, beside every ADU headline with the
# 0.69 (the same words as app/lib/resultLabels.ts REFORM_TEST_LINE; tests/app/headline-honesty.test.ts holds them in step).
REFORM_TEST_LINE = "No reform case forecast before its outcome was known has passed yet (test record)."


def adu_high(c: Ctx) -> list[Seg]:
    """D-4xx (docs lane, economist review finding 4): the ADU lean from the ADU permits held back from all tuning, scored
    once at model-freeze-3; lane f6/headline adds the test record's verdict on reform effects. The figure is not scaled."""
    # Paul's ruling of 2026-12-10: "likely high", about 0.69, inside the registered band, from the committed test record
    return ["Likely high: on ADU permits held back from all tuning and scored once, actual permits came in at about ",
            c.n("fa", "/adu_uptake/pooled/observed_over_estimated", "sig2"), " times the estimate, inside the band registered "
            "before scoring (", c.n("fa", "/adu_uptake/rule/band/0", "exact"), " to ", c.n("fa", "/adu_uptake/rule/band/1", "exact"),
            "). " + REFORM_TEST_LINE + " This check was scored once on an earlier model version; the current figures were not rescored."]


def is_adu_spec(spec: Spec) -> bool:
    """An ADU headline brief (the ADU benchmark, HB 2186, SB 1346): it carries the likely-high label beside its number."""
    return spec.kind in ("reform", "bill") and (spec.scenario == "adu_benchmark" or spec.bill in ("hb2186", "sb1346"))


def mm_upper_end(c: Ctx) -> list[Seg]:
    """Lane f6/headline: beside the one missing-middle figure, Paul's upper-end label, then the Portland retrocast (D-223)."""
    segs = list(mm_caution(c))
    first = "Likely high: missing-middle results likely run high. "
    assert isinstance(segs[0], str) and segs[0].startswith(first)
    segs[0] = MM_LABEL + " " + segs[0][len(first):]
    return segs


OTHER_TITLE = "Other ways to estimate this"
OTHER_INTRO = "Neither is adopted or this result's figure; each sets the missing-middle rate another way."


def other_estimates(c: Ctx, doc: Doc, alternative: list[Seg], intro: bool = True) -> None:
    """Lane f6/headline (second judging round): the missing-middle alternatives in one titled block, each saying what it
    is, instead of back-to-back paragraphs beside the headline."""
    doc.add("h2", [OTHER_TITLE])
    if intro:  # the one-page brief keeps the block and its named items; the full brief adds the intro
        doc.add("p", [OTHER_INTRO])
    doc.add("ul", [["Re-tuned to measured city outcomes. ", *mm_alternative_block(c, intro)],
                   ["Census-basis uptake rate. ", *mm_sensitivity_block(c)]])


# Paul's rulings of 2026-12-10 (judging panel): four results leave the headline and every ranking; each keeps its full
# scenario treatment with a plain label before its number (wording verbatim where Paul gave it)
PSC_LEAD = "adu_benchmark"
PSC_UNRANKED_NOTES = {"parking_benchmark": ["Disagrees with published evidence; net direction uncertain (note below)."],
                      "tod_benchmark": ["Disagrees with published evidence; net lean unknown."]}
PSC_UNRANKED = ("missing_middle_benchmark", "fee_benchmark", "parking_benchmark", "tod_benchmark")
MM_LABEL = ("Tests show the model runs high for this kind of reform. Treat the figure as an upper end; the real effect is "
            "likely lower.")
NO_TEST_LABEL = "No past reform to test against; the one direct US study found no effect."
PARKING_LABEL = "No past reform to test against."


def psc_label(c: Ctx, k: str) -> list[Seg]:
    if k == "missing_middle_benchmark":
        return [MM_LABEL]
    if k == "fee_benchmark":
        g = "/syntheses/0"
        return ["Fails its check against published studies: long-run studies put the response of construction to cost at a median of ",
                c.n("k1", g + "/result/median", "dp2"), " percent more homes per percent of cost removed, against ",
                *model_fee_response(c, rng=True), " (only ", c.n("k1", g + "/result/n", "int"),
                " studies; fees partly fall back on land)."]
    if k == "parking_benchmark":  # lead's decision (2026-12-10): the study clause is transit's; parking waits for Paul
        return [PARKING_LABEL]
    return [NO_TEST_LABEL]


def psc_parking_fee_note(c: Ctx) -> list[Seg]:
    """f6 polish lane (judging panel round 2): the comparison's note on the parking and fee results for readers who are not
    economists. Paul's statement (PARKING_FEE_LEAN) word for word, then both bias figures with their start years (Paul,
    2026-10-19) in plain words, the two missing feedbacks, and the lot-based sentence. The county-type figures, the log
    values and why the full-cycle figure is near zero are in the Overview (limit 23), named in the technical note."""
    return [PARKING_FEE_LEAN, " These two results are worked out from the current-law forecast, so they share its errors. "
            "Checked against past years, that forecast came in ", *lean(c, BIAS_EXP), " for the typical county when the economy was "
            "growing (start years ", *start_years(c, BIAS_EXP), "), and high in the ", *start_years(c, BIAS_BUST),
            " bust; over the whole cycle (start years ", *start_years(c, BIAS_FULL), ") it ran ", *lean(c, BIAS_FULL),
            ", because the two errors cancel out. So read the parking and fee results as low in a growing economy and high in a "
            "downturn. Two more things could make them run high: the model lets none of the savings go into land prices, and no "
            "cap on regional household growth limits them. ", LOT_BASED_NOTE]


def build_comparison(sources: dict[str, Src]) -> Doc:
    c = Ctx(sources)
    b = "/baseline/five_year_total"
    inc = {k: ptr("scenarios", scen_index(c, "run", k), "increment_vs_baseline", "five_year_total") for k in SCEN_ORDER}
    inc_nh = {k: ptr("scenarios", scen_index(c, "nh", k), "increment_vs_baseline", "five_year_total") for k in SCEN_ORDER}
    # Paul (2026-11-30): a benchmark a run publishes with no figure (rail stop data missing) is not ranked, summed or
    # shown as 0: its row gives the reason
    na = lambda src, k: c.s[src].has(ptr("scenarios", scen_index(c, src, k), "not_available"))  # noqa: E731
    na_text = lambda src, k: c.text(src, ptr("scenarios", scen_index(c, src, k), "not_available"))  # noqa: E731
    name = lambda k: SCEN[k]["name"]  # noqa: E731
    shown = [PSC_LEAD] + [k for k in PSC_UNRANKED if k in SCEN_ORDER]
    doc = Doc(["Policy Scenario Comparison: Pennsylvania and New Hampshire, ", *years(c)], dict(PSC_RELS), "full")
    mh = "/reproduce/model_code_sha256"
    older = [k for k in ("hb2186", "sb1346", "hb2185") if c.s[k].v(mh) != c.s["run"].v(mh)]
    hashes: list[Seg] = []
    for k in older:  # D-230: disclosed until the freeze remakes every run on one version
        if c.s[k].v(mh) not in [c.s[x].v(mh) for x in older[:older.index(k)]]:
            hashes += ([", " if hashes else ""] + [c.n(k, mh, "str", code=True)])
    # D-4xx (docs lane, judging panel): the comparison is for non-technical readers, so its opening carries no run or code
    # identifiers; they are in the Overview ("Run IDs") and the run files
    doc.add("p", ["Glassbox · homes authorized by building permits (the Census Bureau's permit survey), relative to current law · "
                  "figures from the frozen model, release ", c.n("regen", "/tag/tag", "str"), " (run identifiers are in the Overview)."], "meta")  # D-4xx (docs lane): the tag from the regeneration record, not typed
    # Paul's rulings of 2026-12-10: the ADU bills lead, with the "likely high" label; four results are scenarios, not ranked
    adu = "/adu_all_types_scenario/increment_vs_baseline/five_year_total"
    det = "/adu_all_types_scenario/parts_on_shared_lots/detached/five_year_total"
    hb, sb = c.text("bill_hb2186", "/bill"), c.text("bill_sb1346", "/bill")
    pair = combo_guard(c)
    doc.add("p", ["The ADU bills lead. ", hb, " would add ", *c.rng("hb2186", adu), " homes "
                  "(central ", c.n("hb2186", adu + "/p50", "homes"), ") and ", sb, " ", *c.rng("sb1346", adu), " (central ",
                  c.n("sb1346", adu + "/p50", "homes"), "); passing both adds little beyond either one, because in the model they reach mostly "
                  "the same lots. ", *adu_high(c), " Four other results, missing middle, the development fee, parking and "
                  "transit-oriented density, are shown as scenarios with a label before each number, and are not ranked."], "headline")

    doc.add("h2", ["Scenarios Addressed"])
    mh = "/value_gap/net_homes_five_year/manufactured_homes_placed_not_in_permit_counts/five_year"
    doc.add("p", ["The baseline and all five benchmarks, statewide, ", *years(c), ", in Pennsylvania (with its four bills) and New "
                  "Hampshire. Under current law, ",
                  *c.rng("run", b), " homes are likely to be permitted in Pennsylvania (central ", c.n("run", b + "/p50", "homes"), ") and ",
                  *c.rng("nh", b), " in New Hampshire (central ", c.n("nh", b + "/p50", "homes"), "), as ranges. "
                  "Manufactured homes placed are a separate line (Overview), never in permit counts or any figure here.",
                  *([" ", c.n("run", "/baseline/ranges/label", "str")] if "ranges" in c.s["run"].data.get("baseline", {}) else [])])  # D-336 label if a run carries one (none since D-345)
    defs: list[Seg] = ["The five benchmarks: "]
    for j, k in enumerate(SCEN_ORDER):  # D-426: one paragraph, not a list, at one-inch margins
        defs += (["; "] if j else []) + [SCEN[k]["title"].lower().replace("adu ", "ADU "), ": ", *PSC_DEFN[k](c, "run", scen_index(c, "run", k))]
    doc.add("p", defs + ["."])

    doc.add("h2", ["Ranking of Results"])
    # D-4xx (docs lane, economist review finding 5): the one-in-five reading holds for the baseline back-tests only
    # the labels lane's range wording (2026-12-10, pending Paul's OK): the same words as the app's range lines
    doc.add("p", [f"Range: the result falls between the two figures {range_chance()} "
                  "(central in brackets); in back-tests the baseline's ranges held about four outcomes in five; reform ranges are not checked "
                  "against outcomes and are likely too narrow. Each reform runs alone, so results do not add."])
    nh_cell = lambda k: [na_text("nh", k)] if na("nh", k) else [*c.rng("nh", inc_nh[k]), " (", c.n("nh", inc_nh[k] + "/p50", "homes"), ")"]  # noqa: E731
    pa_cell = lambda k: [na_text("run", k)] if na("run", k) else [  # noqa: E731
        *c.rng("run", inc[k]), " (", c.n("run", inc[k] + "/p50", "homes"), "; ", c.n("run", inc[k] + "/p50", "pct_of", path2=b + "/p50", dp=1), " of current law)"]
    doc.add("table", [["Headline result"], ["Pennsylvania"], ["New Hampshire"], ["Data and track record (Pennsylvania); note"]],
            [[[SCEN[PSC_LEAD]["title"]], pa_cell(PSC_LEAD), nh_cell(PSC_LEAD),
              [*psc_facts(PSC_LEAD), " Likely high (above)."]]])
    doc.add("h3", ["Other benchmark scenarios (not ranked; read the label first)"])
    rows = []
    for k in shown[1:]:
        note = (["In a back-test on Portland's past reform the central estimate (", *mm_caution(c)[1:], " Lower estimates below."] if k == "missing_middle_benchmark" else
                [] if k == "fee_benchmark" else PSC_UNRANKED_NOTES[k])
        # the label already says there is no past reform to test against, so those rows give the data only
        facts = ["Data: ", PSC_DATA[k], "."] if k in ("parking_benchmark", "tod_benchmark") else psc_facts(k)
        rows.append([[SCEN[k]["title"]], [*psc_label(c, k), " ", *facts, *([" "] if note else []), *note], pa_cell(k), nh_cell(k)])
    doc.add("table", [["Benchmark"], ["Read first: label, data and track record"], ["Pennsylvania"], ["New Hampshire"]], rows)
    # Paul (2026-12-10): beside the fee benchmark result, the documented-fee companion and Pennsylvania's documented fee range
    # (full width, so it wraps less than in the table's note column)
    doc.add("p", ["Development-fee benchmark: ", *fee_basis(c, "run", short=True)])
    # D-4xx (docs lane): the held alternative sits here, full width, beside the sensitivity, so the table row fits its page
    doc.add("p", [*mm_sensitivity_doc(c), " ", *mm_alternative_row(c), *mm_below_range(c)])  # D-287 note full width (R16)
    # D-4xx (docs lane, economist review blocker 2 and finding 6; Paul's ruling of 2026-12-10): Paul's statement first; the
    # over side names the parking and fee results; the bias by county type and the offsetting errors; the lot-based sentence
    # last; the long-run literature note in the same paragraph for the page limit
    # f6 polish lane (judging panel round 2: "on a log scale", "limit forty-four" in a non-technical document): the same
    # cautions and the two required bias figures in plain words; the county-type figures and log values stay in the
    # Overview (limit 23), and the limit pointers move to the technical note at the end
    doc.add("p", ["Note on the parking and fee results. ", *psc_parking_fee_note(c)])  # the long-run studies' check is the fee label (Paul, 2026-12-10)
    # D-271 (A5): the comparison's paragraphs are trimmed to meet its page limit at the earlier type size; D-369: each
    # reform's σ-shape change (E-166) is stated in its full brief, so the comparison points there
    # D-426: the σ-shape sensitivity (E-166, not adopted) is stated in each full brief and the Overview (limit 43)
    doc.add("h3", ["Pennsylvania bills (state-specific scenarios, each run from its printed text)"])
    # D-4xx (docs lane, judging panel; Paul's ruling of 2026-12-10): each bill's status from its definition (status.outcome)
    bills4 = ("bill_hb2186", "bill_sb1346", "bill_hb2185", "bill_hb2155")
    outs = {c.s[k].v("/status/outcome") if "outcome" in (c.s[k].v("/status") or {}) else None for k in bills4}
    if len(outs) == 1 and None not in outs:
        doc.add("p", ["Status: ", *[s for j, k in enumerate(bills4) for s in ([", " if j < 3 else " and "] if j else []) + [c.text(k, "/bill")]],
                      ": each ", c.text("bill_hb2186", "/status/outcome"), ". Figures show each bill as printed, for a reintroduced or similar bill."])
    else:
        doc.add("p", ["Status: ", *[s for j, k in enumerate(bills4) for s in (["; "] if j else []) + [c.text(k, "/bill"), ": ",
                      c.text(k, "/status/outcome") if "outcome" in (c.s[k].v("/status") or {}) else c.text(k, "/status/last_action")]], "."])
    # D-4xx (docs lane, economist review findings 4 and 9): the detached part, comparable with Census permit counts, and the ADU lean
    adu_cell = lambda k: [*c.rng(k, adu), " (", c.n(k, adu + "/p50", "homes"), "); detached only: ", *c.rng(k, det), " (", c.n(k, det + "/p50", "homes"),  # noqa: E731
                          "). Likely high (ADU row)."]
    mm = ptr("scenarios", scen_index(c, "hb2185", "missing_middle_benchmark"), "increment_vs_baseline", "five_year_total")
    bill_rows = [
        [[c.text("bill_hb2186", "/bill")], ["ADU by right where there is zoning; covers Philadelphia "
                                             "and Pittsburgh (the project's reading of the state code it amends, ", Lit("ref", "Title 53"), ", not a court decision; whether the cities' charters "
                                             "yield is a question for counsel)"],
         adu_cell("hb2186")],
        [[c.text("bill_sb1346", "/bill")], ["ADU by right; leaves out Philadelphia and Pittsburgh (",
                                             c.text("dur", sb1346_reading(c, "dur")), "); its deemed-approval clause is a separate line (below)"],
         adu_cell("sb1346")],
        [[c.text("bill_hb2185", "/bill")], ["Duplexes to quadplexes by right on single-family lots in towns above the bill's population or "
                                             "density tiers, no parking minimums for them; tiers read by whole town (low where a district is denser "
                                             "than its town); its parking disagrees with published evidence. ", *mm_sensitivity_cell(c, mm)],
         [*c.rng("hb2185", mm), " (", c.n("hb2185", mm + "/p50", "homes"), "). ", *reach_uncertain_share(c, short=True), " ", *mm_caution(c), " ", *mm_alternative_cell(c)]],
        [[c.text("bill_hb2155", "/bill")], ["No municipal parking minimums; run as the parking benchmark (two or more homes per building), "
                                             "so it leaves out houses and other uses; disagrees with published evidence"],
         [*c.rng("run", inc["parking_benchmark"]), " (", c.n("run", inc["parking_benchmark"] + "/p50", "homes"), ")"]],
    ]
    doc.add("table", [["Bill"], ["What the run is"], ["Added homes, range (central)"]], bill_rows)
    doc.add("p", ["ADU bills: all ADU types, then detached only, the part comparable with the other rows (garage and interior "
                  "conversions and junior ADUs are not in Census permit counts)."])
    # D-369 (Paul, 2026-11-09): the combined-bills finding (D-367), in plain words, with the disclosed leans beside it
    doc.add("h3", ["Passing bills together"])
    doc.add("p", ["Passed together, ", hb, " and ", sb, " add ", *c.rng("combos", pair + "/combined"), " homes (central ",
                  c.n("combos", pair + "/combined/p50", "homes"), "), the same as ", hb, " alone: in the model they reach mostly the same lots, "
                  "so their two results cannot be added. ", sb, "'s deemed-approval "
                  "clause adds a separate ", *c.rng("combos", pair + "/clock"), " (central ", c.n("combos", pair + "/clock/p50", "homes"),
                  "), not added in. Combined figures for bills generally likely run high, "
                  "because the model shares lots between bills but not buyers or builders; for this pair the combined figure is ", hb,
                  "'s own run, so that lean adds nothing here, and it likely runs low because ", sb, "'s reach into municipalities "
                  "without zoning and its option for more than one ADU per lot are not modelled (Model and Assumptions ",
                  Lit("ref", "limit 84"), ", ", Lit("ref", "D-367"), ")."])

    doc.add("h2", ["What Drives the Differences"])
    # D-4xx (docs lane): one paragraph, not a list, for the page limit
    doc.add("p", ["The ADU, missing-middle and transit-oriented benchmarks open new sites; the parking and fee benchmarks lower "
                  "costs for homes already allowed, so they scale with the baseline. "]
            + [s for j, k in enumerate(shown) for s in ([" "] if j else []) + [SCEN[k]["title"], ": ", PSC_WHY[k]]]
            + [" ", *conditions_line(c, short=True)])
    # D-271 (A5): the downturn economy is not shown here; its note is in the app and briefs (the economy line closes the paragraph above)

    doc.add("h2", ["Which Assumptions Matter Most"])
    trow = []
    for k in shown:
        t = ptr("sensitivity", "scenarios", SCEN[k]["sens"], "tornado", 0)
        trow.append([[SCEN[k]["title"]], [PSC_LABEL_PLAIN[lab]] if (lab := c.s["run"].v(t + "/label")) in PSC_LABEL_PLAIN else [c.text("run", t + "/label")], [c.n("run", t + "/result_at_low")], [c.n("run", t + "/result_at_high")]])
    doc.add("table", [["Benchmark"], ["Decisive input (moves the Pennsylvania central most; others varying)"], ["Central at its low setting"],
                      ["Central at its high setting"]], trow, {2, 3})
    doc.add("p", ["One input alone moves each central estimate by the amounts shown."])

    doc.add("h2", ["What the Tool Cannot Say"])
    doc.add("ul", [
        ["Supply alone is not an affordability policy: the tool counts homes likely to be permitted, not who can afford them; rent "
         "and price effects are only an indirect, borrowed range."],
        ["Whether these reforms work as estimated: no scored retrocast's effect yet separates from its placebos; the scored cases were tuning cases, run with override settings. No fresh reform case has passed: "
         "Raleigh, Grand Rapids and Spokane each failed (Spokane's actual, ", c.n("e196", "/readings/actual", "int"), ", fell inside its range, "
         "but the range scored worse than the no-reform range)."],
        # D-459: the parking cost mismatch is fixed at the source (Paul, 2026-12-10), so its sentence is gone
        ["Ranges are parametric only, so uncertainty outside the model's structure is not in them."],
        # D-270: the literature-benchmark caveat and the ADU county-detail limit are in the TOD and ADU full briefs; D-426
        # (11pt, one-inch margins): the pointer to them, and the per-area pointer below, are left to the full briefs and the app
        ["Displacement, who lives in the new homes and where building moves from are not estimated; Public budgets are untested "
         "against budgets (the state line counts revenue only)."],
        # D-271 (A5): the table's caution already states the Portland figures; D-369 (D-271 precedent): limits 33, 3, 4, 5
        # and 46 are a pointer here, stated in full in the missing-middle full brief and the Model and Assumptions Overview
        # freeze-5 (R16): limit 13 joins the same pointer; the ranking table's missing-middle row states the lean and Portland
        ["Missing middle's other limits (", Lit("ref", "limit 13"), ", ", Lit("ref", "limit 33"), ", ", Lit("ref", "limit 3"), ", ",
         Lit("ref", "limit 4"), ", ", Lit("ref", "limit 5"), ", ", Lit("ref", "limit 46"),
         ") are in its full brief and the Overview. Results describe places, never a member's position or record."],
    ])
    # D-271 (A5): the reproduce commands are in each full brief and the header names the runs, so no closing line here
    # f6 polish lane: the technical pointers, out of the body, in one small-print note (a footnote at the end)
    doc.add("p", ["Technical note. Each caution above is set out in full in the Model and Assumptions Overview's numbered list of "
                  "known limits: the current-law forecast's past errors, by county type and economy (", Lit("ref", "limit 23"),
                  "); cost savings and land prices (", Lit("ref", "limit 44"), "); regional household growth (", Lit("ref", "limit 8"),
                  "); the fee check against published studies (", Lit("ref", "limit 54"), "); the transit-oriented rate (",
                  Lit("ref", "limit 59"), "); missing middle (", Lit("ref", "limit 13"), "); past-reform tests (", Lit("ref", "limit 32"),
                  "); and what the ranges leave out (", Lit("ref", "limit 53"), ")."], "meta")
    return psc_plain(psc_strip_codes(doc))


# --------------------------------------------------------------------------- Five Lenses (D-237, V6)


def lens_check(c: Ctx, spec: Spec) -> None:
    """The lens document must review the same run as this brief."""
    ids = {x["key"]: x["run_id"] for x in c.s["lens"].v("/runs")}
    if ids.get(spec.run) != c.s["run"].v("/run_id"):
        raise BriefError(f"{LENS_DOCS[spec.state]} reviews another run than the {spec.id} brief: rerun make lenses-publish")


def lens_results(c: Ctx, spec: Spec) -> list[int]:
    """Indices of the lens results a brief shows: every benchmark scenario for a state brief, else its own result."""
    lens_check(c, spec)
    res = c.s["lens"].v("/results")
    if spec.kind == "state":
        return [i for i, x in enumerate(res) if x["kind"] == "scenario"]
    if spec.kind == "bill":
        want = [i for i, x in enumerate(res) if x["kind"] == "bill" and x["id"].endswith("." + spec.bill)]
    elif spec.kind == "lever":
        want = [i for i, x in enumerate(res) if x["kind"] == "lever" and x["block"] == spec.block]
    else:
        want = [i for i, x in enumerate(res) if x["kind"] == "scenario" and x["block"] == spec.scenario]
    if len(want) != 1:
        raise BriefError(f"{spec.id}: {len(want)} lens results")
    return want


def lens_strip(c: Ctx, i: int) -> list[Seg]:
    out: list[Seg] = []
    for k in range(len(c.s["lens"].v(f"/results/{i}/strip"))):
        b = f"/results/{i}/strip/{k}"
        out += ([" · "] if k else []) + [c.text("lens", b + "/label"), " ", c.text("lens", b + "/outcome")]
        basis = c.s["lens"].v(b + "/basis")
        if basis != "full" and not c.s["lens"].v(b + "/outcome").startswith("interim"):
            out += [" (limited)"] if basis == "interim basis" else [" (", c.text("lens", b + "/basis"), ")"]
        if c.s["lens"].data["results"][i]["strip"][k].get("fragile"):
            out += [" (fragile)"]
    return out


def lenses_interim(c: Ctx, i: int) -> bool:
    """D-271: true while any lens of the result is on interim basis or uncolored; then no red lens is not "no bottleneck"."""
    return any(x["basis"] != "full" or x["outcome"].startswith("interim") or x["outcome"] == "not assessed"
               for x in c.s["lens"].v(f"/results/{i}/strip"))


def no_bottleneck(c: Ctx, i: int) -> str:
    return "not named (no colored lens reads as a barrier; Money and Builder are limited)" if lenses_interim(c, i) else "none"


def lens_bottleneck(c: Ctx, i: int, band: bool = True) -> list[Seg]:
    b = f"/results/{i}/bottleneck"
    if c.s["lens"].v(b + "/lens") is None:
        if not lenses_interim(c, i):
            return ["Bottleneck: none (no lens is red)."]
        r = c.s["lens"].data["results"][i]
        pol = LENS_F5_POLICY.get(r.get("block")) if r.get("kind") == "scenario" else None
        if pol and "lf5" in c.s:  # the freeze-5 lens bundle's own sentence for this policy (D-411)
            return [c.text("lf5", f"/results/{pol}/settings/official/bottleneck/text")]
        return [NO_RED_LENS]
    out: list[Seg] = ["Bottleneck: ", c.text("lens", b + "/label")]
    if not band:
        return out + ["."]
    return out + [", ", c.text("lens", b + "/lens_band")] + ([] if c.s["lens"].v(b + "/lens_band").endswith(".") else ["."])


def lens_brief_line(c: Ctx, spec: Spec, short: bool = False) -> list[Seg]:
    """One line for the one-page brief: the strip and the bottleneck lens; the checks are in the full brief (R16).
    `short`: the bottleneck lens only, where the page has no room for the strip (HB 2185)."""
    if "lens" not in c.s:
        return []
    if spec.kind == "state":
        return ["Five lenses (is it allowed, can the site handle it, does the market want it, can it be funded, will anyone "
                "build it): each benchmark reform's checks and bottleneck are in the full brief."]
    i = lens_results(c, spec)[0]
    b = f"/results/{i}/bottleneck"
    tail: list[Seg] = [no_bottleneck(c, i)] if c.s["lens"].v(b + "/lens") is None else [c.text("lens", b + "/label")]
    if short:
        return ["Five lenses: bottleneck ", *tail, "; strip and checks in the full brief."]
    return ["Five lenses: ", *lens_strip(c, i), "; bottleneck ", *tail, " (full brief)."]


LENS_INTRO = ("Each result is reviewed through the five tests a housing project has to pass, in order: is it allowed (Rules), can "
              "the site handle it (Site), does the market want it (Market), can it be funded (Money), and will anyone choose to "
              "build it (Builder). Each check is calculated from published model and law outputs against a documented "
              "threshold; none is a forecast or a recommendation. Money and Builder are limited: they do not test whether the "
              "building pays until the developer-choice layer is adopted. The Site test reads lot size only: slope, wetlands and other terrain limits are not "
              "assessed. The bottleneck is the earliest red lens, or the most severe where several are red.")


def lens_blocks(c: Ctx, spec: Spec) -> list[tuple]:
    """Full-brief section: the strip, the bottleneck, every check with its threshold text and source, and the levers
    that address the bottleneck with their own paired-run effects (never ranked)."""
    if "lens" not in c.s:
        return [("p", ["No lens results are published for this state."])]
    idx = lens_results(c, spec)
    out: list[tuple] = [("p", [LENS_INTRO + " Thresholds, sources and formulas: ", Link("threshold register", "../../LENSES-THRESHOLDS.md"), "."])]
    if spec.kind == "state":
        rows = [[[c.text("lens", f"/results/{i}/label")], lens_strip(c, i), lens_bottleneck(c, i, band=False)] for i in idx]
        return out + [("table", [["Reform"], ["Five lenses"], ["Bottleneck"]], rows, set())]
    i = idx[0]
    out += [("p", lens_strip(c, i)), ("p", lens_bottleneck(c, i))]
    fragile = [k for k, x in enumerate(c.s["lens"].v(f"/results/{i}/strip")) if x.get("fragile")]
    if fragile:
        out.append(("p", ["Fragile (the color changes somewhere within the approved threshold ranges): ", *join_groups([
            [c.text("lens", f"/results/{i}/strip/{k}/label"), " (changes with ", *join([c.text("lens", f"/results/{i}/strip/{k}/fragile_on/{j}") for j in range(len(c.s["lens"].v(f"/results/{i}/strip/{k}/fragile_on")))], "; "), ")"]
            for k in fragile], "; "), "."]))
    rows, unread = [], []
    for j, x in enumerate(c.s["lens"].v(f"/results/{i}/checks")):
        b = f"/results/{i}/checks/{j}"
        if x["outcome"] in ("no input", "not assessed"):
            unread.append([c.text("lens", b + "/label"), " (", c.text("lens", b + "/outcome"), ")"])
            continue
        value: list[Seg] = [c.n("lens", b + "/value", "sig2")] if isinstance(x["value"], (int, float)) else ["none"]
        mean: list[Seg] = [c.text("lens", b + "/lens_band")] if x["lens_band"] else ["none"]
        if "homes_share" in x:
            mean += [" (homes: green ", c.n("lens", b + "/homes_share/green", "pct"), ", yellow ", c.n("lens", b + "/homes_share/yellow", "pct"),
                     ", red ", c.n("lens", b + "/homes_share/red", "pct"), "; mixed)" if x["mixed"] else ")"]
        rows.append([[c.text("lens", b + "/label")], [c.text("lens", b + "/outcome")], value, mean, [c.text("lens", b + "/source_kind")]])
    out.append(("table", [["Check"], ["Outcome"], ["Value"], ["What it means"], ["Source type"]], rows, {2}))
    md = f"/results/{i}/market_diagnostic"
    if c.s["lens"].data["results"][i].get("market_diagnostic"):
        # D-246: the market balance is not assessed (its registered sanity check failed); its range stays visible, uncolored.
        out.append(("p", [c.text("lens", md + "/note"), " Diagnostic only, uncolored: the flow balance (new homes, with this result's "
                          "added homes, against household growth) runs from ", c.n("lens", md + "/flow_p10"), " to ", c.n("lens", md + "/flow_p90"),
                          "; less the headship gap (", c.n("lens", md + "/d_low"), " households at current national rates, ",
                          c.n("lens", md + "/d_high"), " at Census rates from the earlier benchmark year), it runs from ",
                          c.n("lens", md + "/range_p10"), " to ", c.n("lens", md + "/range_p90"), "; homes short of a healthy vacancy (the "
                          "cross-check): ", c.n("lens", md + "/gap_a"), "."]))
    for j, x in enumerate(c.s["lens"].v(f"/results/{i}/checks")):
        if x.get("disclosure"):
            b = f"/results/{i}/checks/{j}"
            out.append(("p", [c.text("lens", b + "/label"), ": ", c.text("lens", b + "/disclosure")]))
    if unread:
        out.append(("p", ["Not assessed or no input yet: ", *join_groups(unread, "; "), ". Each check's source and formula are in the threshold register."]))
    b = f"/results/{i}/bottleneck"
    if c.s["lens"].v(b + "/lens") is not None:
        opts = c.s["lens"].v(f"/results/{i}/options")
        with_run = [k for k, o in enumerate(opts) if o["effect"]]
        out.append(("h3", ["What would change it: levers that address ", c.text("lens", b + "/label"), " (listed, never ranked)"]))
        out.append(("p", ["Levers are matched to the lens by their lever-library mechanisms, using the ", c.text("lens", f"/results/{i}/options_review"), "."]))
        if with_run:
            orows = []
            for k in with_run:
                o = f"/results/{i}/options/{k}"
                orows.append([[c.text("lens", o + "/label")], [c.text("lens", o + "/status")], [c.n("lens", o + "/effect/p50", "homes")],
                              [c.n("lens", o + "/effect/p10", "homes"), " to ", c.n("lens", o + "/effect/p90", "homes")]])
            out.append(("table", [["Lever"], ["Library status"], ["Homes added in its own run, central"], ["Range (", Lit("quantile", "P10"), " to ", Lit("quantile", "P90"), ")"]], orows, {2, 3}))
            out.append(("p", ["Each effect is the lever's own paired run against current law at this result's level, not added to this result."]))
        rest = [k for k in range(len(opts)) if k not in with_run]
        if rest:
            out.append(("p", ["Other levers in the library that address it, with no paired run: ",
                              *join([c.text("lens", f"/results/{i}/options/{k}/label") for k in rest], "; "), "."]))
    d = f"/results/{i}/district_bottlenecks"
    lens_names = (("rules", "Rules"), ("site", "Site"), ("market", "Market"), ("money", "Money"), ("builder", "Builder"),
                  ("none", "no red lens (Money and Builder are limited)" if lenses_interim(c, i) else "no bottleneck"))
    # D-270 (R16): both chambers in one paragraph (it was one per chamber), same figures
    segs: list[Seg] = []
    for ch, name in (("lower", "House"), ("upper", "Senate")):
        if sum(c.s["lens"].v(f"{d}/{ch}").values()):
            segs += (["; "] if segs else ["Districts by bottleneck: "]) + [f"{name}: "]
            for k, (key, label) in enumerate(lens_names):
                segs += ([", "] if k else []) + [f"{label} ", c.n("lens", f"{d}/{ch}/{key}", "int")]
    if segs:
        out.append(("p", segs + ["."]))
    return out


# --------------------------------------------------------------------------- driver


def source_rels(spec: Spec) -> dict[str, str]:
    rels = {"run": f"{RUNS}/{spec.run}.json", "ids": RUN_IDS}
    if spec.compare:
        rels["compare"] = f"{RUNS}/{spec.compare}.json"
    if spec.bill:
        rels["bill"] = f"bills/definitions/{spec.bill}.json"
    if spec.bill == "sb1346":
        rels["bill2"] = "bills/definitions/hb2186.json"
    if spec.bill == "hb2186":
        rels["bill2"] = "bills/definitions/sb1346.json"
    if spec.bill in ("hb2186", "sb1346"):
        rels["dur"] = DUR
    if spec.kind in ("reform", "bill") and (spec.scenario == "adu_benchmark" or spec.bill in ("hb2186", "sb1346")):
        rels["fa"] = "validation/final_accuracy.json"  # lane f6/headline: the ADU likely-high label beside the headline
    if spec.bill == "hb2185":
        rels["reach"] = REACH
    if spec.kind == "state" and spec.state in ("42", "33"):
        rels["rev1"] = REV1  # D-287: the missing-middle pointer line
    if spec.state in LENS_DOCS:
        rels["lens"] = LENS_DOCS[spec.state]
    if spec.state in LENS_F5:
        rels["lf5"] = LENS_F5[spec.state]
    if spec.kind == "lever":
        rels["pins"] = f"{RUNS}/{PINS}.json"
    if spec.kind != "state":
        rels["med"] = MED
    if spec.kind == "state" or spec.scenario == "fee_benchmark":
        rels["fl"] = FEE_LEVELS
    if spec.kind == "state" or spec.scenario in ("parking_benchmark", "fee_benchmark"):
        rels["cycle"] = CYCLE
        rels["k1"] = K1
    if spec.kind == "state":
        rels["hum"] = HUMMING
    if spec.id in SIGMA_SHAPE_ROWS:
        rels["e167"] = E167
        rels["med"] = MED
    if spec.scenario == "missing_middle_benchmark":
        rels["card"] = CARD
        rels["power"] = POWER
        rels["e074pa"] = E074["42"]
        rels["e074nh"] = E074["33"]
        rels["rev1"] = REV1
    return rels


def read_as_is(rel: str) -> bool:
    """--extract: a source read as committed (bill files, validation records, the durability and reach files, both lens
    files), not a full run in outputs/briefs/runs. D-424: the freeze-5 lens bundle file (LENS_F5, D-411) was missing here,
    so the freeze regeneration stopped with KeyError '42' (its stem) at the briefs step."""
    return rel.startswith(("bills/", "validation/")) or rel in (DUR, REACH, RUN_IDS, *LENS_DOCS.values(), *LENS_F5.values())


def load_json(path: Path) -> dict:
    return json.loads(path.read_text())


_CODE = re.compile(r"\b[DE]-\d{2,3}[a-z]?\b|\bwin plan\b|\b[NWK]\d{1,2}[a-z]?\b|\bPhase [A-Z]\b")  # D-432: planning references too (tools/brief_check.py PLANNING)
_REF = re.compile(r"\b[DE]-\d{2,3}[a-z]?\b")


def no_codes(s: str) -> str:
    """D-428: tools/brief_check.py no_codes (one rule, one place: the checker's), used for quoted strings in the briefs."""
    from tools.brief_check import no_codes as nc
    return nc(s)


def _tidy(t: str, first: bool, last: bool) -> str:
    """What removing a code leaves behind, inside one template string (never trimming the spaces next to a figure)."""
    for _ in range(3):
        t = re.sub(r"\(\s*(?:and)?\s*[,;:]*\s*\)", "", t)
        t = re.sub(r"\(\s*[,;:]\s*", "(", t)
        t = re.sub(r"\s*[,;]\s*\)", ")", t)
        t = re.sub(r"\(\s+(?=\S)", "(", t)
        t = re.sub(r"(?<=\S)\s+\)", ")", t)
        t = re.sub(r",\s*,", ",", t)
        t = re.sub(r";\s*;", ";", t)
        t = re.sub(r"(?<=\S)\s+([,;:.])", r"\1", t)
        if last:
            t = re.sub(r"[,;:]+(?=\.|\Z)", "", t)
        t = re.sub(r" {2,}", " ", t)
    return re.sub(r"^\s*[:,;]\s*", "", t) if first else t


def segs_without_codes(segs: list) -> list:
    """D-428: a segment list without decision and experiment codes: reference literals that are codes are dropped, quoted
    strings lose theirs (the checker accepts that form), and the template text around a removal is tidied."""
    if not any((isinstance(x, Lit) and x.kind == "ref" and _REF.fullmatch(x.text)) or (isinstance(x, Num) and x.rule in ("str", "str_plain") and _CODE.search(x.text)) for x in segs):
        return segs
    out: list = []
    touched: set[int] = set()
    for x in segs:
        if isinstance(x, Lit) and x.kind == "ref" and _REF.fullmatch(x.text):
            if out and isinstance(out[-1], str):
                out[-1] = re.sub(r"\b(?:see|of|in)\s+\Z", "", out[-1])  # "tested in <code> instead" reads "tested instead"
                touched.add(len(out) - 1)
            out.append("")  # a joint: the strings on both sides merge below
            touched.add(len(out) - 1)
            continue
        if isinstance(x, Num) and x.rule in ("str", "str_plain") and _CODE.search(x.text):
            x = Num(no_codes(x.text), x.src, x.path, x.rule, x.path2, x.dp, x.code)
        out.append(x)
    merged: list = []
    flags: list[bool] = []
    for i, x in enumerate(out):
        if isinstance(x, str) and merged and isinstance(merged[-1], str):
            merged[-1] += x
            flags[-1] = flags[-1] or i in touched
        else:
            merged.append(x)
            flags.append(i in touched)
    res = [(_tidy(x, i == 0, i == len(merged) - 1) if isinstance(x, str) and f else x) for i, (x, f) in enumerate(zip(merged, flags))]
    return [x for x in res if x != ""]


def doc_without_codes(doc: "Doc") -> "Doc":
    def blocks(bs):
        out = []
        for b in bs:
            k = b[0]
            if k in ("h2", "h3", "p"):
                out.append((k, segs_without_codes(b[1]), *b[2:]))
            elif k == "ul":
                out.append((k, [segs_without_codes(i) for i in b[1]], *b[2:]))
            elif k == "table":
                out.append((k, [segs_without_codes(h) for h in b[1]], [[segs_without_codes(cell) for cell in r] for r in b[2]], *b[3:]))
            elif k == "panel":
                out.append((k, segs_without_codes(b[1]), blocks(b[2]), *b[3:]))
            else:
                out.append(b)
        return out
    return Doc(segs_without_codes(doc.title), doc.sources, doc.kind, blocks(doc.blocks))


def render_all(load) -> tuple[dict[str, str], dict[str, Src]]:
    """Render every brief; `load(name, rel)` returns the data for a source. Returns {path: text} and the sources used."""
    out: dict[str, str] = {}
    all_src: dict[str, Src] = {}
    index_rows = []
    for spec in specs():
        refuse_masked(spec.state)  # before any run file for the state is opened
        rels = source_rels(spec)
        srcs = {}
        for name, rel in rels.items():
            if rel not in all_src:
                all_src[rel] = Src(name, rel, load(name, rel))
            srcs[name] = all_src[rel]
        if srcs["run"].data.get("state_fips") != spec.state:
            raise BriefError(f"{spec.id}: run file state does not match the brief spec")
        brief, full = build(spec, srcs, rels)
        for doc, stem in ((brief, "brief"), (full, "full")):
            doc = doc_without_codes(doc)  # D-428: no decision or experiment codes in a brief
            where = f"{spec.id}/{stem}"
            out[f"{GEN}/{spec.id}/{stem}.html"] = render_html(doc, where)
            out[f"{GEN}/{spec.id}/{stem}.md"] = render_md(doc, where)
        index_rows.append((spec, brief.title))
    out[f"{GEN}/README.md"] = render_index(index_rows)
    refuse_masked("42")
    refuse_masked("33")
    psc_src = {}
    for name, rel in PSC_RELS.items():
        if rel not in all_src:
            all_src[rel] = Src(name, rel, load(name, rel))
        psc_src[name] = all_src[rel]
    psc = build_comparison(psc_src)
    hc = Ctx(psc_src)
    for bill in HEARING_BILLS:  # lane f6/headline: one printable page per Pennsylvania bill
        card = doc_without_codes(hearing_card(hc, bill))
        where = f"hearing-cards/{bill}"
        out[f"{HEARING_DIR}/{bill}.md"] = render_md(card, where)
        out[f"{HEARING_DIR}/{bill}.html"] = render_html(card, where, "hearing", HEARING_CSS + "\n")
    lt = doc_without_codes(legislator_table(hc))  # lane f7/handon (D-531): the legislator's one-table comparison
    out[f"{LEGISLATOR_DIR}/{LEGISLATOR_STEM}.md"] = render_md(lt, "legislator-comparison")
    out[f"{LEGISLATOR_DIR}/{LEGISLATOR_STEM}.html"] = render_html(lt, "legislator-comparison", LEGISLATOR_CLASS, LEGISLATOR_CSS + "\n")
    out[PSC_MD] = render_md(psc, "policy-scenario-comparison")
    out[PSC_HTML] = render_html(psc, "policy-scenario-comparison", PSC_CLASS, PSC_PRINT_CSS + "\n")
    return out, all_src


# --------------------------------------------------------------------------- hearing cards (lane f6/headline)
# One printable page per Pennsylvania bill for a member at a hearing (second judging round, senator): one figure safe to
# repeat (the headline with its label), one sentence on what it means, one on what it leaves out. Every number is an
# anchor to the same files the Policy Scenario Comparison reads (PSC_RELS), checked by the Rules Gate (R14).
HEARING_DIR = f"{GEN}/hearing-cards"
HEARING_CSS = ("body.hearing { font-size: 13pt; line-height: 1.35; } body.hearing p.headline { font-size: 16pt; }\n"
               "@page { size: Letter; margin: 0.9in; }")
HEARING_BILLS = ("hb2186", "sb1346", "hb2185", "hb2155")


def hearing_card(c: Ctx, bill: str) -> Doc:
    k = f"bill_{bill}"
    adu = "/adu_all_types_scenario/increment_vs_baseline/five_year_total"
    if bill in ("hb2186", "sb1346"):
        src, base = bill, adu
        label = adu_high(c)
    elif bill == "hb2185":
        src, base = "hb2185", ptr("scenarios", scen_index(c, "hb2185", "missing_middle_benchmark"), "increment_vs_baseline", "five_year_total")
        label = [MM_LABEL]
    else:
        src, base = "run", ptr("scenarios", scen_index(c, "run", "parking_benchmark"), "increment_vs_baseline", "five_year_total")
        label = ["Shown as a scenario only: ", PARKING_LABEL[0].lower() + PARKING_LABEL[1:], " Its parking response disagrees with published evidence."]
    upper = bill == "hb2185"
    figure = ["About ", c.n(src, base + "/p50", "homes"), " more homes permitted in Pennsylvania over ",
              *years(c, src), " than under current law", (" (the model's figure, read as an upper end)" if upper else " (the model's central estimate)"),
              "; between ", c.n(src, base + "/p10", "homes"), " and ", c.n(src, base + "/p90", "homes"), " ", range_chance(), "."]
    means = {
        "hb2186": ["If enacted as printed, owners of single-family lots could add an accessory dwelling unit by right, including in "
                   "Philadelphia and Pittsburgh in the project's reading; the figure is the extra homes permitted beyond the ",
                   *c.rng("run", "/baseline/five_year_total"), " current law would bring over the same years."],
        "sb1346": ["If enacted as printed, owners of single-family lots could add an accessory dwelling unit by right outside "
                   "Philadelphia and Pittsburgh in the project's reading; the figure is the extra homes permitted beyond the ",
                   *c.rng("run", "/baseline/five_year_total"), " current law would bring over the same years."],
        "hb2185": ["If enacted as printed, towns above the bill's population or density tiers would allow duplexes to quadplexes by "
                   "right on single-family lots, with no parking minimums for them; past tests of this kind of reform ran high, "
                   "so the true effect is likely below the figure."],
        "hb2155": ["If enacted as printed, towns could no longer require parking spaces; the figure counts homes that pay off "
                   "once spaces builders would not choose are no longer required (run as the parking benchmark)."],
    }[bill]
    leaves = {
        "hb2186": ["It does not say who can afford these homes or what they rent for, it counts permits rather than finished "
                   "homes, and it cannot be added to the other ADU bill's figure: the two reach mostly the same lots."],
        "sb1346": ["It does not say who can afford these homes or what they rent for, it counts permits rather than finished "
                   "homes, and it cannot be added to the other ADU bill's figure: the two reach mostly the same lots."],
        "hb2185": ["It does not count the houses torn down to make room or who lives in them, and other ways of estimating it give "
                   "lower figures (bill brief, \"Other ways to estimate this\")."],
        "hb2155": ["It leaves out single houses and buildings other than homes (the run covers buildings of two or more homes), "
                   "and no past reform of this kind has been tested."],
    }[bill]
    doc = Doc(["Hearing card: ", c.text(k, "/bill")], dict(PSC_RELS), "brief")
    doc.add("p", ["Glassbox · Pennsylvania · bill status: ", c.text(k, "/status/outcome")], "meta")
    doc.add("h2", ["One figure safe to repeat"])
    doc.add("p", figure, "headline")
    doc.add("p", label, "caution")
    doc.add("h2", ["What it means"])
    doc.add("p", means)
    doc.add("h2", ["What it leaves out"])
    doc.add("p", leaves)
    brief = {"hb2186": "pa-hb2186", "sb1346": "pa-sb1346", "hb2185": "pa-hb2185", "hb2155": "pa-parking"}[bill]
    doc.add("p", ["Every figure traces to its run file. Fuller treatment: ", Link("bill brief", f"../{brief}/brief.html"),
                  "; the Policy Scenario Comparison compares all four bills."], "meta")
    # lane f7/handon (D-531): the run ID in the footer, and where the per-district hearing brief is made
    doc.add("p", ["For one district and its member, with three likely questions and their answers, use Hearing brief on the district "
                  "card in the app. Run ", c.rid(src), "."], "meta")
    return doc


# --------------------------------------------------------------------------- legislator table (lane f7/handon, D-531)
# One printable page for a member (second judging round, house member item 6): one row per reform, one sentence each, a
# label before every figure, and a line on which clauses add the most homes. Paul's rulings of 2026-12-10 hold: the ADU
# bills lead with the "likely high" label; missing middle, fees, parking and transit are scenarios in their own table,
# with their exact labels (app/display_rules.json result_labels, never typed here), never ranked against the bills or each
# other, so transit is never ranked largest. Every number is an anchor to the files the comparison reads (PSC_RELS).
LEGISLATOR_DIR = f"{GEN}/legislator-comparison"
LEGISLATOR_STEM = "legislator-table"
LEGISLATOR_CLASS = "legislator"
LEGISLATOR_CSS = (f"body.{LEGISLATOR_CLASS} {{ font-size: 10.5pt; line-height: 1.3; }} body.{LEGISLATOR_CLASS} table {{ font-size: 9.5pt; line-height: 1.25; width: 100%; }}\n"
                  f"body.{LEGISLATOR_CLASS} th:nth-child(1), body.{LEGISLATOR_CLASS} td:nth-child(1) {{ width: 22%; }}\n"
                  f"body.{LEGISLATOR_CLASS} th:nth-child(2), body.{LEGISLATOR_CLASS} td:nth-child(2) {{ width: 34%; }}\n"
                  f"body.{LEGISLATOR_CLASS} h2 {{ break-after: avoid; }}\n"
                  f"@media print {{ body.{LEGISLATOR_CLASS} main {{ max-width: none; padding: 0; }} }}\n@page {{ size: Letter; margin: 0.5in; }}")
ADU_PARTS = (("detached", "detached ADUs"), ("garage_conversion", "garage conversions"),
             ("interior_conversion_or_junior_adu", "interior conversions and junior ADUs"), ("attached_addition", "attached additions"))


def heavy_overlap(a: tuple[float, float, float], b: tuple[float, float, float]) -> bool:
    """Two (p10, p50, p90) ranges overlap heavily when each central figure lies inside the other's range."""
    return b[0] <= a[1] <= b[2] and a[0] <= b[1] <= a[2]


def result_labels() -> dict[str, str]:
    """Paul's scenario labels as the app publishes them (app/display_rules.json result_labels.labels)."""
    return load_json(ROOT / DISPLAY_RULES)["result_labels"]["labels"]


def legislator_table(c: Ctx) -> Doc:
    labels = result_labels()
    adu = "/adu_all_types_scenario/increment_vs_baseline/five_year_total"
    inc = lambda k: ptr("scenarios", scen_index(c, "run", k), "increment_vs_baseline", "five_year_total")  # noqa: E731
    na = lambda k: c.s["run"].has(ptr("scenarios", scen_index(c, "run", k), "not_available"))  # noqa: E731
    mm_bill = ptr("scenarios", scen_index(c, "hb2185", "missing_middle_benchmark"), "increment_vs_baseline", "five_year_total")

    def sentence(src: str, base: str, tail: str = "", upper: bool = False) -> list[Seg]:
        lead = "The model's figure, read as an upper end, is about " if upper else "About "
        return [lead, c.n(src, base + "/p50"), " more homes, between ", c.n(src, base + "/p10"), " and ", c.n(src, base + "/p90"),
                " ", range_chance(), tail, "."]

    doc = Doc(["Housing bills and reforms in one table: Pennsylvania, ", *years(c)], dict(PSC_RELS), "brief")
    doc.add("p", ["Glassbox · for members and staff · every figure is homes permitted in Pennsylvania (the Census Bureau's permit "
                  "survey) over ", *years(c), " beyond what current law would bring · release ", c.n("regen", "/tag/tag", "str"), " of the model."], "meta")
    bills4 = ("bill_hb2186", "bill_sb1346", "bill_hb2185", "bill_hb2155")
    doc.add("p", ["Status: ", *[s for j, k in enumerate(bills4) for s in ([", " if j < 3 else " and "] if j else []) + [c.text(k, "/bill")]],
                  ": each ", c.text("bill_hb2186", "/status/outcome"), ". Figures show each bill as printed."])
    doc.add("h2", ["The ADU bills lead"])
    doc.add("p", adu_high(c), "caution")
    hb, sb = c.text("bill_hb2186", "/bill"), c.text("bill_sb1346", "/bill")
    doc.add("table", [["Bill or reform"], ["Read first"], ["In one sentence (added homes)"]], [
        [[hb], ["Likely high"], sentence("hb2186", adu, "; it covers Philadelphia and Pittsburgh in the project's reading")],
        [[sb], ["Likely high"], sentence("sb1346", adu, "; it leaves out Philadelphia and Pittsburgh in the project's reading")],
        [["ADU benchmark (one detached ADU per single-family lot)"], ["Likely high"], sentence("run", inc("adu_benchmark"))],
    ])
    # which clauses add the most homes: the kinds of ADU the bills allow, ranked within HB 2186 by central figure
    parts = "/adu_all_types_scenario/parts_on_shared_lots"
    q = lambda key, k: c.s["hb2186"].v(f"{parts}/{key}/five_year_total/{k}")  # noqa: E731
    ranked = sorted(ADU_PARTS, key=lambda kv: -q(kv[0], "p50"))
    # coordinator ruling (D-531): each kind shows its range, and where two neighbours overlap heavily (each one's central
    # figure lies inside the other's range) the page says their order is not certain. No false precision.
    tiers: list[list[tuple[str, str]]] = []
    for kv in ranked:
        if tiers and heavy_overlap(*(tuple(q(x, k) for k in ("p10", "p50", "p90")) for x in (tiers[-1][-1][0], kv[0]))):
            tiers[-1].append(kv)
        else:
            tiers.append([kv])
    clause: list[Seg] = ["Which clauses add the most homes. Within the ADU bills, by the kind of ADU each clause allows (", hb,
                         "), largest first: "]
    for j, tier in enumerate(tiers):
        clause += ["; then " if j else ""]
        for i, (key, name) in enumerate(tier):
            clause += ([" and " if i == len(tier) - 1 else ", "] if i else []) + [name, " (about ", c.n("hb2186", f"{parts}/{key}/five_year_total/p50"), ", between ",
                       c.n("hb2186", f"{parts}/{key}/five_year_total/p10"), " and ", c.n("hb2186", f"{parts}/{key}/five_year_total/p90"), ")"]
        if len(tier) > 1:
            clause += [" (ranges overlap heavily; order not certain)"]
    pair = combo_guard(c)
    clause += [". ", sb, "'s deemed-approval clause adds a separate ", c.n("combos", pair + "/clock/p10"), " to ",
               c.n("combos", pair + "/clock/p90"), " (about ", c.n("combos", pair + "/clock/p50"), "). The kinds share one supply of lots, "
               "so their figures do not add up. Scenarios below are not ranked here. Passing both ADU bills adds little beyond either "
               "one: they reach mostly the same lots, so their figures cannot be added."]
    doc.add("p", clause)
    doc.add("h2", ["Scenarios (not ranked against the bills or each other; read the label first)"])
    rows: list[list[list[Seg]]] = []
    rows.append([[c.text("bill_hb2185", "/bill"), " (duplexes to quadplexes by right)"], [labels["missing_middle"]], sentence("hb2185", mm_bill, upper=True)])
    for k, name, lab, upper in (("missing_middle_benchmark", "Missing-middle benchmark", "missing_middle", True),
                                ("fee_benchmark", "Fee benchmark (fees cut by half)", "fees", False),
                                ("parking_benchmark", None, "parking", False),
                                ("tod_benchmark", "Transit-oriented benchmark", "tod", False)):
        title: list[Seg] = [name] if name else [c.text("bill_hb2155", "/bill"), " and the parking benchmark (the bill is run as the benchmark)"]
        body = [c.text("run", ptr("scenarios", scen_index(c, "run", k), "not_available")), "."] if na(k) else sentence("run", inc(k), upper=upper)
        rows.append([title, [labels[lab]], body])
    doc.add("table", [["Bill or reform"], ["Read first"], ["In one sentence (added homes)"]], rows)
    doc.add("p", ["Each result runs alone, so results do not add. The figures count homes likely to be permitted, not who can afford "
                  "them or what they rent for. This page describes likely effects; it does not recommend a vote."])
    doc.add("p", ["Runs: ", hb, " ", c.rid("hb2186"), "; ", sb, " ", c.rid("sb1346"),
                  "; ", c.text("bill_hb2185", "/bill"), " ", c.rid("hb2185"), "; current law and the benchmarks ",
                  c.rid("run"), ". Every figure traces to its run file."], "meta")
    return doc


def render_index(rows) -> str:
    """docs/generated/README.md: one row per brief; bill numbers are anchored to their bill files."""
    srcs = {spec.bill: Src(spec.bill, f"bills/definitions/{spec.bill}.json", load_json(ROOT / f"bills/definitions/{spec.bill}.json"))
            for spec, _ in rows if spec.bill}
    c = Ctx(srcs)
    kinds = {"state": "State, current law and five benchmarks", "reform": "Reform", "bill": "Bill", "lever": "Policy lever"}
    table_rows = []
    for spec, _ in rows:
        st = STATE_NAMES[spec.state]
        if spec.kind == "state":
            subj: list[Seg] = [st]
        elif spec.kind == "reform":
            subj = [st + ", " + SCEN[spec.scenario]["name"].removeprefix("the ")]
        elif spec.kind == "bill":
            subj = [st + ", ", c.text(spec.bill, "/bill")]
        else:
            subj = [st + ", " + LEVER[spec.block]["short"]]
        table_rows.append([[kinds[spec.kind]], subj, [Link("one page", f"{spec.id}/brief.md")], [Link("full", f"{spec.id}/full.md")]])
    doc = Doc(["Generated briefs"], {k: v.rel for k, v in srcs.items()}, "index")
    doc.add("p", ["Each brief has a one-page version and a full version, in Markdown and HTML (and PDF where printed). Every "
                  "number in them is an anchor to a field of the run file it cites, checked by the Rules Gate (tools/brief_check.py). "
                  "Remake them with make briefs; remake the runs behind them with make briefs-runs."])
    doc.add("table", [["Kind"], ["Subject"], ["Brief"], ["Full brief"]], table_rows)
    return render_md(doc, "index")


def chromium() -> str | None:
    """A permissive (BSD-3) Chromium build if one is installed; Google Chrome is closed-license and is not used."""
    env = os.environ.get("GLASSBOX_CHROMIUM")
    if env and Path(env).exists():
        return env
    for pat in (str(Path.home() / "Library/Caches/ms-playwright/chromium-*/chrome-mac/Chromium.app/Contents/MacOS/Chromium"),
                str(Path.home() / ".cache/ms-playwright/chromium-*/chrome-linux/chrome")):
        hits = sorted(glob.glob(pat))
        if hits:
            return hits[-1]
    for name in ("chromium", "chromium-browser"):
        p = shutil.which(name)
        if p:
            return p
    return None


def pages_to_print(out: dict[str, str]) -> list[str]:
    """Every HTML page the release build prints: the rendered briefs (out) and the committed output samples (D-371)."""
    samples = sorted(p.relative_to(ROOT).as_posix() for p in (ROOT / OUTPUT_SAMPLES).rglob("*.html"))
    return sorted(k for k in out if k.endswith(".html")) + samples


def print_pdf(exe: str, profile: str, page: Path, target: Path) -> None:
    """Print one HTML page to PDF with the local Chromium (the page's own @page rule; no header or footer)."""
    cmd = [exe, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
           "--disable-background-networking", "--disable-component-update", "--disable-sync",
           "--disable-extensions", f"--user-data-dir={profile}", "--no-pdf-header-footer",
           # no stored credentials are needed: keep macOS Chromium away from the login keychain (no password prompt)
           "--use-mock-keychain", "--password-store=basic",
           f"--print-to-pdf={target}", page.as_uri()]
    target.unlink(missing_ok=True)
    # Headless Chromium on macOS writes the PDF but may not exit: wait for a complete file, then stop it.
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        if target.exists() and target.read_bytes().rstrip().endswith(b"%%EOF"):
            break
        if proc.poll() is not None and not target.exists():
            break
        time.sleep(0.25)
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(10)
        except subprocess.TimeoutExpired:
            proc.kill()
    if not (target.exists() and target.read_bytes().rstrip().endswith(b"%%EOF")):
        raise BriefError(f"PDF print failed for {page}")


def print_pdfs(paths: list[str]) -> list[str]:
    exe = chromium()
    if exe is None:
        print("PDF: no permissive local Chromium found; Markdown and HTML only")
        return []
    rec_path = ROOT / PDF_SOURCES
    recorded = json.loads(rec_path.read_text()) if rec_path.exists() else {}
    printed = []
    with tempfile.TemporaryDirectory() as profile:
        for rel in paths:
            pdf_rel = rel[:-5] + ".pdf"
            digest = hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()
            if recorded.get(pdf_rel) == digest and (ROOT / pdf_rel).exists():
                continue
            print_pdf(exe, f"{profile}/{len(printed)}", ROOT / rel, ROOT / pdf_rel)
            recorded[pdf_rel] = digest
            printed.append(pdf_rel)
    recorded = {k: v for k, v in recorded.items() if (ROOT / k).exists()}
    rec_path.write_text(json.dumps(dict(sorted(recorded.items())), indent=1) + "\n")
    return printed


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--extract", action="store_true", help="refresh docs/generated/runs from outputs/briefs/runs first")
    ap.add_argument("--no-pdf", action="store_true")
    args = ap.parse_args()

    run_keys = run_specs()
    if args.extract:
        def load_full(name, rel):
            stem = Path(rel).stem
            if read_as_is(rel):
                return load_json(ROOT / rel)
            if stem == PINS:
                return load_json(ROOT / FULL_RUNS / f"{PINS}.json")
            return published_run(load_json(ROOT / FULL_RUNS / stem / f"run_{run_keys[stem]['state']}.json"), stem)
        first, used = render_all(load_full)
        (ROOT / RUNS).mkdir(parents=True, exist_ok=True)
        extracts: dict[str, str] = {}
        for rel, src in used.items():
            if read_as_is(rel):
                continue
            stem = Path(rel).stem
            if stem == PINS:
                data = src.data
                full_path = ROOT / FULL_RUNS / f"{PINS}.json"
            else:
                full_path = ROOT / FULL_RUNS / stem / f"run_{run_keys[stem]['state']}.json"
                keep = {"/run_id", "/state_fips", "/reproduce"}
                # D-254: where the sensitivity panel came from (cache path and the flags of the run that built it), for R14
                keep |= {f"/sensitivity/{k}" for k in ("cache", "computed_for") if k in (src.data.get("sensitivity") or {})}
                data = prune(src.data, src.used | keep)
                data["_extract"] = {
                    "what": "fields of the full run that the generated briefs read (pipeline/briefs.py --extract); same JSON Pointers as the full run",
                    "full_run_bytes": full_path.stat().st_size,
                    "full_run_sha256": hashlib.sha256(full_path.read_bytes()).hexdigest(),
                    "remake": "make briefs-runs",
                }
            extracts[rel] = json.dumps(data, indent=1, ensure_ascii=False) + "\n"
        # Verify before writing: render from the extracts (as they will be read back) and compare.
        second, _ = render_all(lambda name, rel: json.loads(extracts[rel]) if rel in extracts else load_json(ROOT / rel))
        if first != second:
            diff = [k for k in first if first[k] != second.get(k)]
            raise BriefError(f"render from the extracts differs from the render from the full runs: {diff[:5]}")
        for rel, text in extracts.items():
            (ROOT / rel).write_text(text)
        out = second
    else:
        out, _ = render_all(lambda name, rel: load_json(ROOT / rel))

    for rel, text in out.items():
        p = ROOT / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    print(f"briefs: {len(out)} files in {GEN}/")
    if not args.no_pdf:
        # D-371: the release build prints every HTML page under docs/generated (pages_to_print); R14 checks each PDF
        # against its page and R16 its page limit.
        printed = print_pdfs(pages_to_print(out))
        print(f"PDF: {len(printed)} printed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
