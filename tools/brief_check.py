"""Brief number validator — Rules Gate R14 (D-170; CLAUDE.md §15 "number validator", Phase 7).

What:   Checks every number in the generated briefs (docs/generated/**/*.md, *.html, *.pdf) against the committed
        run JSON each brief cites. A number passes only if it sits in an anchor that names its source and JSON
        Pointer (RFC 6901) and a rounding rule, and the shown text matches the value under that rule. A digit
        anywhere else in the visible text fails ("number without an anchor"), except in a labelled literal of a
        narrow, listed kind (the 80% interval, quantile names, the challenge's benchmark definitions, decision and
        section references). PDFs must be prints of the current HTML (hash recorded at print time) and every number in
        a PDF's text must appear in that HTML.
Why:    Text, tables and model output drift apart unless a machine checks them (BRIEF standard; CLAUDE.md §14c).
        Written independently of the generator (pipeline/briefs.py): it re-reads the JSON and re-applies each rule
        from the shown text, so a formatting bug in the generator fails here.
Inputs: docs/generated/** and the sources each file names (docs/generated/runs/*.json, bills/definitions/*.json).
Output: a list of problems (empty = pass) and counts; exit 1 on any problem.

Anchor markup (the same inline HTML in Markdown and HTML files):
  <span class="n" data-src="run" data-path="/scenarios/0/increment_vs_baseline/five_year_total/p10" data-rule="sig2">2,100</span>
  rules: exact | int | homes (D-537: a home count rounded for people; see round_homes) | sig2 | sig3 | dp1 | dp2 | pct (value is a share; shown ×100, data-dp decimals) |
         pct_of (100 × path ÷ path2, data-dp decimals) | str (text = string value) | prefix (text starts the string,
         at least 8 characters) | keynum (number = the last number in the pointer's final token) |
         odds_q (shown "a in b" = 1 − NN/100 for a pointer ending in pNN) | odds_qle (shown "a in b" = NN/100) |
         pct_under_log (a median signed log error v, actual over estimate, shown as the share the estimate runs under:
         100 × (1 − e^−v), whole percent) | pct_over_log (the same v shown as the share the estimate runs over:
         100 × (e^−v − 1), whole percent) | ratio_exp_neg (D-223: a log error v shown as a whole-number ratio,
         e^−v to the nearest whole number)
  <span class="k" data-lit="interval">80%</span>   literal kinds: see LITERALS below
Sources: HTML <meta name="glassbox-sources" content='{"run": "docs/generated/runs/pa.json", ...}'>;
         Markdown first line <!-- glassbox-sources: {...} -->.
Usage:  uv run python tools/brief_check.py [--root .]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

try:
    from tools.published_names import held_back
except ImportError:  # run as a script (python tools/<name>.py)
    from published_names import held_back

GENERATED = "docs/generated"
SOURCE_PREFIXES = ("docs/generated/runs/", "validation/effects/",  # D-532: the evidence tables (Overview 7.8)
                   "bills/definitions/", "validation/experiments/", "validation/baseline_cycle_bias.json",
                   "validation/calibration_card.json",  # D-222: the Portland retrocast in the missing-middle limits
                   "validation/evidence/k01_output_response.json",  # D-224: the long-run literature note beside fee and parking results
                   "validation/humming.json", "validation/sensitivity_sobol.json",  # D-228: generated document blocks
                   "validation/experiments/e166/headlines.json",  # D-226: the σ-shape sensitivity (also under validation/experiments/; kept explicit)
                   "validation/input_medians.json",  # D-230: stated central values beside their draw medians
                   "validation/sweep/judge_sweep.json",  # D-236: the judge sweep report
                   "validation/revision1/sensitivity.json",  # D-287: the Census-basis sensitivity beside missing-middle results
                   "validation/accuracy/truth_terms_review.json",  # D-302: the known terms limitation (limit 67, Part A registration)
                   "validation/builder_econ/",  # D-312: the builder-economics reality check (limit 69)
                   "validation/accuracy/e185_split_check.json",  # D-319: the Part A county pool (limit 70)
                   "validation/accuracy/e188_result.json",  # D-332: the E-188 confirmation result (limit 71, freeze-4 records, disclosures)
                   "validation/d336/diagnostic.json",  # D-336: the ranges-only arm on the spent E-188 rows (no longer cited since D-345)
                   "validation/accuracy/e189_result.json",  # D-345: the E-189 result behind the freeze-3 fallback (limit 72, W11, disclosures)
                   "validation/accuracy/e191/dev_readings.json",  # D-347: the E-191 refit, stopped at its development gate (beside D-287)
                   "validation/accuracy/e196/result.json", "validation/accuracy/e196/forecast.json",  # D-428: the Spokane tuning case scored once (E-196)
                   "validation/e200/",  # D-441: E-200 range scales, in-sample calibration and the Census-imputed permit flag (limits 100 to 102)
                   "validation/protocol_v2.json",  # D-303: the held-out episode count and minimum in limit 51
                   # D-352: the dashboard's generated outputs (docs/generated/outputs/) cite the committed app bundles,
                   # each checked here against its runs (workspace, history, places, levers, accuracy) or by its own
                   # tests (answers.json caveats, bills.json from the law package), and the two reference files
                   "app/public/bundles/", "knowledge/econ-style/sources.json", "knowledge/traps/catalog.json",
                   "validation/baseline_benchmarks.json", "validation/baseline_benchmarks_rolling.json",  # D-362: small-county range reliability
                   "validation/fiscal/",  # D-354: fiscal amounts by level of government (pipeline/fiscal.py), for W9 and the Policy Scenario Comparison
                   "validation/combos/checks.json",  # D-367 combined bills, featured in the Policy Scenario Comparison (D-369)
                   "validation/combos/results.json",  # D-432: the committed combined-bills results the app bundle cites
                   "validation/accuracy/e196/",  # D-426: the Spokane result (E-196, scored once) in the Overview's validation record
                   "validation/fee_levels.json",  # D-4xx (docs lane): Pennsylvania documented fee range beside fee results (Paul, 2026-12-10)
                   "validation/final_accuracy.json",  # D-4xx (docs lane): the locked ADU set's pooled result beside ADU figures
                   "validation/regeneration_record.json")  # D-4xx (docs lane): the freeze tag the published runs are tied to
# Deliverables outside docs/generated/ (Paul, 2026-10-19: remaining documents; numbers anchored for R14). CHECKED_DOCS are checked like a brief (every
# digit anchored). ANCHORED_DOCS carry many cited records, dates and section numbers, so only their anchors are checked:
# each anchor must match its source, and digits outside anchors are not read.
CHECKED_DOCS = ("docs/POLICY_SCENARIO_COMPARISON.md",)
RECORD_DOCS = ("docs/DECISIONS.md", "docs/JUDGE-SWEEP.md",  # D-226: the decision record anchors its σ-shape figures; D-236: the judge sweep (diagnosis); neither is a bias-disclosure document
               "docs/ACCURACY-PARTA-REGISTRATION.md",  # D-302: the registration anchors its known terms limitation figures; not a bias-disclosure document
               "docs/COST-GAP-2-4.md",  # D-314: the cost-gap analysis anchors its figures; not a bias-disclosure document
               # D-332: the E-188 result is anchored where it is reported (generated blocks, pipeline/doc_blocks.py); not bias-disclosure documents
               "docs/FREEZE-4-REGISTRATION.md", "docs/FREEZE-4-IMPLEMENTATION.md", "docs/DISCLOSURES.md", "docs/WEAKNESSES.md")
ANCHORED_DOCS = ("docs/MODEL_ASSUMPTIONS_OVERVIEW.md", "docs/MODEL_AND_ASSUMPTIONS.md", "docs/EXTERNAL-BENCHMARKS.md", "docs/TUNING-PROGRAM.md", "docs/G3-DESIGN.md")  # TUNING-PROGRAM: D-207; G3-DESIGN: D-212
# Bias disclosure (Paul, 2026-10-19): wherever the baseline bias is disclosed, both the expansion-period figure and the
# full-cycle figure, anchored to the cycle file so they follow it when it is regenerated. BIAS_DOCS must cite both;
# any other checked file that cites one must cite the other.
CYCLE = "validation/baseline_cycle_bias.json"
BIAS_POINTERS = ("/windows/e058_existing/overall/median_signed_log_error", "/windows/full_cycle/overall/median_signed_log_error")
BIAS_DOCS = CHECKED_DOCS + ANCHORED_DOCS
PDF_SOURCES = "docs/generated/pdf_sources.json"

# Literal kinds: text that contains digits but is not a model number. Each kind is a closed list or a narrow pattern.
LITERALS: dict[str, object] = {
    "interval": {"80%", "50%"},  # D-362: the 50% range level beside the 80% one in the range-reliability disclosure
    "quantile": {"P05", "P10", "P50", "P90", "P95"},
    # Paul's ruling of 2026-12-10: a Pennsylvania bill that died is said so in exactly these words
    "status": {"died at the end of the 2025 to 2026 session; analyzed as a proposal"},
    # Benchmark definitions fixed by the challenge (docs/CHALLENGE_SPEC.md), and the Treasury maturity.
    "def": {"600 sq ft", "2 to 6", "3 stories", "$50,000", "50%", "10-year",
            "15 minutes"},  # D-239/D-279: the frequent-bus standard (PRC 21155(b) service interval)
    # Decision, experiment, weakness and limit references; statute sections.
    "ref": {"K7", "E-166", "limit 43", "input medians", "E-065", "E-117", "limit 23", "Title 53", "E-043", "E-058", "E-108b", "T2", "T9", "limit 32", "D-093", "D-175", "53 Pa.C.S. § 2962", "§ 18", "§ 107",
            # D-222: the missing-middle limits (Model and Assumptions limits 3, 4, 5, 13, 33; D-099; E-107, E-108c)
            "limit 3", "limit 4", "limit 5", "limit 13", "limit 33", "D-099", "E-107", "E-108c", "E-074", "D-113",
            # D-228: references in the generated document blocks
            "D-207", "D-078", "E-061", "D-086", "D-220", "D-228", "make humming",
            # D-245: the vintage audit (back-tested on revised historical data)
            "D-245",
            # D-251: missing-middle cost scaling disclosed as a known limit
            "limit 46",
            # D-252: ADU rate base disclosed as a known limit
            "limit 47", "limit 51",
            # D-271: the district shortage balance shown as not assessed (D-246)
            "D-246",
            # D-273: retrocast override settings, deferred checks and the pre-freeze disclosures (limits 52-59)
            "D-252", "D-273", "D-083", "D-084", "limit 52", "limit 53", "limit 54", "limit 55", "limit 56", "limit 57", "limit 58", "limit 59",
            # D-279: SEPTA's frequent-bus stops not included for Pennsylvania
            "D-279",
            # D-359: the "same as typical" note beside expansion figures of ADU, missing-middle and transit-area policies
            "D-173",
            # D-287: the Census-basis sensitivity note beside missing-middle and HB 2185 results
            "D-287", "HB 2185", "D-281",
            # D-302: the known terms limitation (limit 67) in Model and Assumptions and the Part A registration
            "model-freeze-3", "D-042", "D-299", "D-302", "limit 67", "limit 68", "docs/MODEL-V2-SPEC.md",
            # D-304: Franklin's Part C ruling in limit 67
            "D-304",
            # D-334: the uncleared truth rows removed (limit 67, the Part A registration, the next-version spec)
            "D-334",
            # D-312: the builder-economics reality check (limit 69)
            "G0", "E-184", "E-186", "D-295", "D-311", "D-312", "limit 69",
            # D-314: future-work corrections, finding (c) and the cost-gap analysis
            "D-314", "D-057", "E-101", "B25111", "B25107", "docs/TURBO-T1-RANGES.md", "validation/evidence/k02_parking_cost.json",
            # D-332: the E-188 confirmation result (limit 71 and the freeze-4 records)
            "E-188", "D-332", "D-333", "D-335", "limit 71", "docs/FREEZE-4-REGISTRATION.md", "validation/accuracy/e188_result.json",
            # D-336: the ranges-only adoption and its diagnostic
            "D-336", "E-189", "validation/d336/diagnostic.json", "limit 72", "pipeline/d336_ranges.py", "D-341",
            # D-345: the E-189 fallback (freeze-3 ranges restored)
            "D-345",
            # D-446: a plain record name with digits in the Disclosures copy of the D-345 sentence
            'test record "2026 county permits check, scored once"',
            # D-347: E-191 closed at its development gate (the note beside D-287)
            "E-191", "D-347",
            # D-362: range reliability, placebo power, the parking restatement, the Skill margin and the Overview's fiscal note
            "D-339", "limit 58", "limit 10", "limit 11", "D-146", "D-354", "D-358", "W12",
            # D-369: the combined-bills subsection of the Policy Scenario Comparison (D-367, limit 84)
            "D-367", "limit 84",
            # f6 polish lane: the comparison's technical note names these limits as pointers (they were spelled out in its body)
            "limit 44", "limit 8",
            # D-426: the freeze tag the comparison's figures come from
            "freeze-5.1",
            # D-428: the Spokane tuning case scored once (E-196) and the no-pass weakness: their source files
            "validation/accuracy/e196/result.json", "validation/accuracy/e196/forecast.json", "validation/calibration_card.json"},
    # D-222: digit runs inside Model and Assumptions limit titles quoted in briefs (limit 3: "No cost step for 3–6 home buildings")
    # and the scored measure's building size ("2–4 unit buildings").
    "lim": {"3 to 6", "2 to 4", "2-4"},  # D-312: limit 69 uses a hyphen (no dashes in new text)
    # D-332: the E-188 result's window and version labels, and the D-211 80% coverage band it is read against
    "e188": {"years 1 to 5", "years 2 to 6", "freeze-3", "freeze-4", "70 to 90%", "1995 to 2004"},
    # D-336: the diagnostic's label and the scale of C1 (the D-336 ranges label left with D-345)
    "d336": {"chosen after the confirmation result; diagnostic, not a test", "log(x + 1)"},
    # D-345: the E-189 disclosure's outcome set and the sentence-initial version label
    "e189": {"2026 county permits", "Freeze-3", "2026"},  # D-362: the year of the E-189 outcomes, in the range-reliability disclosure
    # D-347: the E-191 note's version label and the rate's unit
    "e191": {"freeze-3", "1,000 eligible lots"},
    # D-398: the room step's fresh-evidence check, word for word (E-192's scored county count)
    "e192": {"10 rural and suburban counties"},
    # D-428: the Spokane tuning case scored once (E-196): its version label, scored years and as-of year
    "e196": {"freeze-5", "2023 to 2025", "2022"},
    # D-332: E-188's registered gate and check ids and candidate components (docs/FREEZE-4-REGISTRATION.md sections 2 and 5)
    "check": re.compile(r"G1|C[1-5]|N(?:[1-9]|1[01])"),
    # D-352: bill numbers in the generated outputs' template text
    "bill": {"HB 2186", "SB 1346", "HB 2185", "HB 2155"},
}

# Text fields whose quoted strings may contain digits (identifiers, vintages, and the run's own labels, notes and
# method text, quoted verbatim). Any other field anchored with rule str must be digit-free, so a number cannot ride
# into a brief inside an unchecked string. `prefix` is limited to checksums and timestamps.
QUOTE_FIELDS = {
    "run_id", "model_code_sha256", "command", "source", "version", "assumptions_versions", "note",
    "bill", "title", "prime_sponsor", "session", "as_of", "last_action", "section", "reading",
    "label", "variant", "what_if", "limits", "method", "measure", "not_additive", "why_decisive", "assumption",
    "origins",  # D-228: the origin-safe start years, quoted as identifiers
    "tag",  # D-4xx (docs lane): the freeze tag of validation/regeneration_record.json, quoted as an identifier
    "district",  # D-205: legislative district identifiers ("001"), quoted as identifiers, not numbers
    "lens_band",  # D-237 (V6): the Five Lenses threshold register's band text (docs/LENSES-THRESHOLDS.md), quoted verbatim
    "fragile_on",  # D-244: the register line (check label) and the value it moves to, quoted
    "sum_note",  # D-341: a labelled range layer's note that county ranges do not add up to the state range (none since D-345)
    # D-352: text the generated outputs quote verbatim from the app bundles: answer-bundle caveats, descriptions,
    # method steps, lens lines and limits (their figures checked by tests/python/test_mm_caution.py and the bundle
    # tests); place-data reasons; the law package's starter-bill text and checks (bills.json); reference entries
    "headline_caution", "sensitivity_note", "alternative_estimate", "reach_note", "stand_in", "stress_label", "description",
    "value", "equation", "strip", "bottleneck", "reason", "legal_text", "model_command", "check", "study", "authors", "venue",
    # D-357: text the public-budgets sections quote verbatim from the fiscal bundle (app/public/bundles/pa/fiscal.json,
    # a pruned copy of validation/fiscal/fiscal_42.json checked by fiscal_bundle_problems): stored cautions, the list of
    # what is not available, each parameter's reason, citation and range text, and the rebuild command
    "cautions", "not_available", "why", "citation", "range", "built_by",
    # D-392: the freeze-5 Pencils index's registered experiment id ("E-193"), quoted as an identifier
    "registration",
    # Paul's ruling of 2026-12-10: a bill's outcome ("died at the end of the 2025 to 2026 session; analyzed as a proposal"), quoted
    "outcome",
}
# D-357: the fiscal bundle's formulas (/formulas/<name>, plain-words method text) and parameter ids (/parameters/<i>/id,
# some carry a county code) are quoted verbatim; the field is the formula's name, so these are matched by pointer.
FISCAL_QUOTE_POINTERS = re.compile(r"/formulas/[a-z_]+|/parameters/\d+/id")
# D-392: a per-area lens result's bottleneck sentence (app/public/bundles/pa/lenses/<kind>/<id>.json), quoted verbatim;
# its field is the generic "text", so it is matched by pointer.
LENS_QUOTE_POINTERS = re.compile(r"/results/[a-z0-9_]+/settings/[a-z0-9_]+/bottleneck/text")
PREFIX_FIELDS = {"model_code_sha256", "table_sha256", "fetched_at", "sha256", "run_json_sha256"}  # D-352: run-file records in the app bundles

NUMBER_TEXT = re.compile(r"^[−+-]?\$?\d[\d,]*(?:\.\d+)?(?:%|×)?$")
ODDS_TEXT = re.compile(r"^(\d+) in (\d+)$")


def pointer_get(doc, pointer: str):
    """RFC 6901 JSON Pointer lookup; raises KeyError/IndexError when the path does not exist."""
    if pointer == "":
        return doc
    if not pointer.startswith("/"):
        raise KeyError(f"pointer must start with '/': {pointer}")
    for raw in pointer[1:].split("/"):
        tok = raw.replace("~1", "/").replace("~0", "~")
        if isinstance(doc, list):
            if not tok.isdigit() or (len(tok) > 1 and tok.startswith("0")):
                raise KeyError(f"list index expected, got {tok!r}")
            doc = doc[int(tok)]
        elif isinstance(doc, dict):
            doc = doc[tok]
        else:
            raise KeyError(f"cannot descend into {type(doc).__name__} at {tok!r}")
    return doc


def quote_field(pointer: str) -> str:
    """The field a string anchor quotes: the last non-index token of its pointer."""
    toks = [t for t in pointer.split("/")[1:] if not t.isdigit()]
    return toks[-1].replace("~1", "/").replace("~0", "~") if toks else ""


def last_token(pointer: str) -> str:
    return pointer.rsplit("/", 1)[-1].replace("~1", "/").replace("~0", "~")


def shown_number(text: str) -> float:
    t = text.strip().replace(" ", "").replace(" ", "")
    if not NUMBER_TEXT.match(t):
        raise ValueError(f"not a number: {text!r}")
    t = t.replace(",", "").replace("−", "-").replace("$", "").rstrip("%×")
    return float(t)


_CODE = re.compile(r"\b[DE]-\d{2,3}[a-z]?\b")
# D-432: internal planning references (win plan items such as N4 or W8a, work phases, lane names); app/lib/plain.ts PLANNING
PLANNING = re.compile(r"\bwin plan\b|\b[NWK]\d{1,2}[a-z]?\b|\bPhase [A-Z]\b|\bf\d/[a-z][\w-]*|\bpermit-f\d\w*")


def strip_planning(s: str) -> str:
    """D-432: a stored string without internal planning references (app/lib/plain.ts stripPlanning, mirrored step for step)."""
    if not PLANNING.search(s):
        return s
    t = s.replace("no study in K12, or found in the W1 search, estimates", "no study we reviewed estimates")
    t = re.sub(r"\bno study in K12 estimates\b", "no study we reviewed estimates", t)
    t = re.sub(r"\blocally in K12\b", "locally in the studies reviewed", t)
    t = re.sub(r"\bwin plan\s+[NWK]\d{1,2}[a-z]?(?:\s+shown)?(?:\s*[,;]\s*[NWK]\d{1,2}[a-z]?(?:\s+shown)?)*", "", t)
    t = re.sub(r"\bon the Phase [A-Z] live path\b", "on the live path", t)
    t = re.sub(r"\s*\(Phase [A-Z]\)", "", t)
    t = re.sub(r"[,;]?\s*\bPhase [A-Z]\b", "", t)
    t = re.sub(r"\s*\(\s*[NWK]\d{1,2}[a-z]?(?:\s*[,;]\s*[NWK]\d{1,2}[a-z]?)*\s*\)", "", t)
    t = PLANNING.sub("", t)
    for _ in range(2):
        t = re.sub(r"\(\s*[,;:]*\s*\)", "", t)
        t = re.sub(r"\(\s*[,;]\s*", "(", t)
        t = re.sub(r"\s*[,;]\s*\)", ")", t)
        t = re.sub(r"\s+([,;:.])", r"\1", t)
        t = re.sub(r" {2,}", " ", t)
    return t.strip()


def no_codes(s: str) -> str:
    """D-428: a stored string as the generated outputs quote it, without decision and experiment codes (D-287, E-074),
    tidied the same way (app/lib/outputs/generate.ts noCodes, which this mirrors step for step); D-432: and without
    internal planning references."""
    s = strip_planning(s)
    if not _CODE.search(s):
        return s
    t = _CODE.sub("", re.sub(r"\b(?:see|of|in)\s+(?=[DE]-\d{2,3}[a-z]?\b)", "", s))
    for _ in range(3):
        t = re.sub(r"\(\s*(?:and)?\s*[,;:]*\s*\)", "", t)
        t = re.sub(r"\(\s*[,;:]\s*", "(", t)
        t = re.sub(r"\s*[,;]\s*\)", ")", t)
        t = re.sub(r"\(\s+", "(", t)
        t = re.sub(r"\s+\)", ")", t)
        t = re.sub(r",\s*,", ",", t)
        t = re.sub(r";\s*;", ";", t)
        t = re.sub(r"\s+([,;:.])", r"\1", t)
        t = re.sub(r"[,;:]+(?=\.|\Z)", "", t)
        t = re.sub(r" {2,}", " ", t).strip()
    return re.sub(r"^\s*[:,;]\s*", "", t).strip()


def plain_dashes(s: str) -> str:
    """En and em dashes in words, as the app writes them (app/lib/workspace.ts plainText, app/lib/outputs/doc.ts plain)."""
    s = re.sub(r"(\d)\s*[\u2013\u2014]\s*(\d)", r"\1 to \2", s)
    return re.sub(r"\s*[\u2013\u2014]\s*", ", ", s)


def sig_digits(text: str) -> int:
    t = re.sub(r"[^\d.]", "", text)
    if "." in t:
        t = t.replace(".", "").lstrip("0")
    else:
        t = t.lstrip("0").rstrip("0")
    return max(len(t), 1)


def decimals(text: str) -> int:
    t = text.rstrip("%×")
    return len(t.split(".", 1)[1]) if "." in t else 0


def homes_step(v: float) -> int:
    """D-537: the rounding step for a home count shown to people (the same rule as app/lib/stats.ts homesStep)."""
    a = math.floor(abs(v) + 0.5)
    if a < 100:
        return 1
    if a < 1000:
        return 10
    if a < 100000:
        return 100
    return 10 ** (math.floor(math.log10(a)) - 2)


def round_homes(v: float) -> int:
    """D-537: a home count as shown to people (app/lib/stats.ts roundHomes): half away from zero at the step."""
    step = homes_step(v)
    r = int(math.copysign(math.floor(abs(v) / step + 0.5) * step, v))
    return 0 if r == 0 else r


def check_rule(rule: str, text: str, value, value2=None, pointer: str = "", dp: int = 0) -> str | None:
    """None if `text` shows `value` under `rule`, else the reason it does not."""
    def need_number(v):
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise ValueError(f"value is {type(v).__name__}, not a number")
        return float(v)

    try:
        field = quote_field(pointer)
        if rule == "str_plain":
            # D-352: a stored string quoted with its dashes in words (the generated outputs carry no en or em dash)
            # D-428: or as the generated outputs quote it, without decision and experiment codes
            if not (isinstance(value, str) and text in (plain_dashes(value), plain_dashes(no_codes(value)))):
                return f"text {text!r} != value {value!r} (dashes in words)"
            # D-352: a starter bill's provision ids (bills.json lever_settings), quoted as identifiers
            provision_id = field == "id" and re.fullmatch(r"/variants/[a-z0-9_]+/lever_settings/\d+/id", pointer) is not None
            fiscal_quote = FISCAL_QUOTE_POINTERS.fullmatch(pointer) is not None or LENS_QUOTE_POINTERS.fullmatch(pointer) is not None
            if re.search(r"\d", text) and field not in QUOTE_FIELDS and not provision_id and not fiscal_quote:
                return f"string field {field!r} carries digits but is not a listed quote field"
            return None
        if rule == "str":
            # D-428: or without decision and experiment codes, as the briefs quote it
            if not (isinstance(value, str) and text in (value, no_codes(value))):
                return f"text {text!r} != value {value!r}"
            if field == "district" and not (re.fullmatch(r"/district_increments/(lower|upper)/\d+/district|/districts/(lower|upper)/[0-9]{1,3}[A-Z]?/district", pointer) and re.fullmatch(r"[0-9]{1,3}[A-Z]?", text)):
                return f"district identifier {text!r} at {pointer!r}: only /district_increments/<chamber>/<i>/district ids are quoted"
            if re.search(r"\d", text) and field not in QUOTE_FIELDS:
                return f"string field {field!r} carries digits but is not a listed quote field"
            return None
        if rule == "prefix":
            if field not in PREFIX_FIELDS:
                return f"prefix rule on field {field!r} (checksums and timestamps only)"
            ok = isinstance(value, str) and len(text) >= 8 and value.startswith(text)
            return None if ok else f"text {text!r} is not an 8+ character prefix of {value!r}"
        if rule in ("odds_q", "odds_qle"):
            need_number(value)
            m = ODDS_TEXT.match(text.strip())
            q = re.fullmatch(r"p(\d\d)", last_token(pointer))
            if not m or not q:
                return f"odds need 'a in b' text and a pointer ending in pNN ({text!r}, {pointer})"
            shown = int(m.group(1)) / int(m.group(2))
            want = 1 - int(q.group(1)) / 100 if rule == "odds_q" else int(q.group(1)) / 100
            return None if abs(shown - want) < 1e-9 else f"odds {text!r} != {want:g}"
        if rule == "keynum":
            nums = re.findall(r"-?\d+(?:\.\d+)?", last_token(pointer))
            pointer_value_ok = value is not None
            if not nums or not pointer_value_ok:
                return f"no number in the pointer's last token ({pointer})"
            return None if shown_number(text) == float(nums[-1]) else f"text {text!r} != key number {nums[-1]}"
        d = shown_number(text)
        t = text.strip()
        if rule.startswith("pct"):
            pass
        elif t.endswith(("%", "×")) or "$" in t:
            return f"text {text!r}: unit signs belong outside a {rule} anchor"
        if rule == "ratio_exp_neg":
            # D-223: a log error shown as a whole-number ratio, exp(-value) to the nearest whole number.
            v = need_number(value)
            want = math.exp(-v)
            return None if "." not in t and abs(d - want) <= 0.5 + 1e-9 else f"text {text!r} is not exp(-{v!r}) = {want:.3g} to the nearest whole number"
        if rule == "exact":
            v = need_number(value)
            return None if d == v else f"text {text!r} != value {v!r}"
        if rule == "int":
            v = need_number(value)
            return None if abs(d - v) <= 0.5 and "." not in t else f"text {text!r} is not {v!r} to the nearest whole number"
        if rule == "homes":
            # D-537: a modelled home count rounded for people (app/lib/stats.ts roundHomes): under 100 the whole number,
            # under 1,000 the nearest 10, under 100,000 the nearest 100, from 100,000 three significant figures. The shown
            # text must be exactly the source value under that rule: no finer, no coarser.
            v = need_number(value)
            want = round_homes(v)
            return None if "." not in t and d == want else f"text {text!r} is not {v!r} rounded for display (want {want:,.0f})"
        if rule in ("sig2", "sig3"):
            n = int(rule[-1])
            v = need_number(value)
            if v == 0:
                return None if d == 0 else f"text {text!r} != 0"
            tol = 0.5 * 10 ** (math.floor(math.log10(abs(v))) - n + 1)
            if sig_digits(text) > n:
                return f"text {text!r} shows more than {n} significant figures"
            return None if abs(d - v) <= tol * (1 + 1e-9) else f"text {text!r} is not {v!r} to {n} significant figures"
        if rule in ("dp1", "dp2"):
            n = int(rule[-1])
            v = need_number(value)
            if decimals(text) != n:
                return f"text {text!r} does not show {n} decimals"
            return None if abs(d - v) <= 0.5 * 10 ** -n * (1 + 1e-9) else f"text {text!r} is not {v!r} to {n} decimals"
        if rule in ("pct_under_log", "pct_over_log"):
            v = need_number(value)
            want = 100 * (1 - math.exp(-v)) if rule == "pct_under_log" else 100 * (math.exp(-v) - 1)
            if decimals(text) != 0 or not text.strip().endswith("%"):
                return f"text {text!r} should be a whole percent"
            return None if abs(d - want) <= 0.5 + 1e-9 else f"text {text!r} != {want:.3g}%"
        if rule in ("pct", "pct_of"):
            v = need_number(value)
            if rule == "pct_of":
                b = need_number(value2)
                if b == 0:
                    return "pct_of with a zero denominator"
                v = v / b
            want = 100 * v
            if decimals(text) != dp or not text.strip().endswith("%"):
                return f"text {text!r} should show {dp} decimals and a % sign"
            return None if abs(d - want) <= 0.5 * 10 ** -dp * (1 + 1e-9) else f"text {text!r} != {want:.4g}%"
        return f"unknown rule {rule!r}"
    except ValueError as e:
        return str(e)


def literal_ok(kind: str, text: str) -> bool:
    allowed = LITERALS.get(kind)
    if allowed is None:
        return False
    if isinstance(allowed, set):
        return text in allowed
    return bool(allowed.fullmatch(text))


class _Scan(HTMLParser):
    """Walks visible text; collects anchors, literals and unanchored digits."""

    SKIP = {"style", "script", "head"}

    def __init__(self, allowed_tags: set[str] | None = None):
        super().__init__(convert_charrefs=True)
        self.allowed_tags = allowed_tags
        self.skip_depth = 0
        self.span: dict | None = None
        self.items: list[dict] = []  # anchors and literals, in order
        self.bare: list[str] = []    # unanchored text runs that contain a digit
        self.visible: list[str] = []
        self.title = ""
        self.h1 = ""
        self._in_title = self._in_h1 = False
        self.meta_sources: str | None = None
        self.errors: list[str] = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if self.allowed_tags is not None and tag not in self.allowed_tags:
            self.errors.append(f"tag <{tag}> in Markdown (escape '<' in text; only span and code are used)")
        if tag == "meta" and a.get("name") == "glassbox-sources":
            self.meta_sources = a.get("content")
        if tag == "title":
            self._in_title = True
        if tag in self.SKIP:
            self.skip_depth += 1
            return
        if tag == "h1":
            self._in_h1 = True
        if tag == "span" and ("data-path" in a or "data-lit" in a):
            if self.span is not None:
                self.errors.append("nested anchor spans")
            self.span = {**a, "text": ""}
        elif tag == "span" and self.span is not None:
            self.errors.append("a span inside an anchor")

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        if tag in self.SKIP:
            self.skip_depth -= 1
            return
        if tag == "h1":
            self._in_h1 = False
        if tag == "span" and self.span is not None:
            self.items.append(self.span)
            self.span = None

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        if self.skip_depth:
            return
        self.visible.append(data)
        if self._in_h1:
            self.h1 += data
        if self.span is not None:
            self.span["text"] += data
        elif re.search(r"\d", data):
            self.bare.append(data.strip())


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def load_sources(root: Path, rel: str, spec: str | None, cache: dict) -> tuple[dict, list[str]]:
    if not spec:
        return {}, [f"{rel}: no glassbox-sources declaration"]
    try:
        names = json.loads(spec)
    except json.JSONDecodeError as e:
        return {}, [f"{rel}: glassbox-sources is not JSON ({e})"]
    out, errs = {}, []
    for name, path in names.items():
        if not isinstance(path, str) or not path.startswith(SOURCE_PREFIXES) or ".." in path:
            errs.append(f"{rel}: source {name} -> {path!r} is not a committed run extract or bill definition")
            continue
        p = root / path
        if not p.is_file():
            errs.append(f"{rel}: source {name} -> {path} does not exist")
            continue
        if path not in cache:
            # freeze-5: the lever file's blocks sit in shards (R4); a cite into it reads the joined document
            cache[path] = load_levers(root) if path == LEVERS else json.loads(p.read_text())
        out[name] = cache[path]
    return out, errs


def check_text_file(root: Path, path: Path, cache: dict, anchors_only: bool = False,
                    cited: set | None = None) -> tuple[list[str], int, str]:
    """anchors_only: check every anchor against its source but not digits outside anchors (ANCHORED_DOCS).
    cited: if given, collects (source file, pointer) for every number anchor."""
    rel = path.relative_to(root).as_posix()
    raw = path.read_text()
    scan = _Scan({"span", "code"} if path.suffix == ".md" and not anchors_only else None)
    if path.suffix == ".md":
        m = re.match(r"<!-- glassbox-sources: (.*?) -->\n", raw)
        spec = m.group(1) if m else None
        body = re.sub(r"<!--.*?-->", "", raw, flags=re.S)
        body = re.sub(r"\]\([^)\s]*\)", "]", body)  # link targets are addresses, not shown text
        scan.feed(body)
        heading = re.search(r"^# (.+)$", body, flags=re.M)
        h1 = re.sub(r"<[^>]+>", "", heading.group(1)) if heading else ""
        title = None
    else:
        scan.feed(raw)
        spec, h1, title = scan.meta_sources, scan.h1, scan.title
    scan.close()
    problems = [f"{rel}: {e}" for e in scan.errors]
    if title is not None and norm(title) != norm(h1):
        problems.append(f"{rel}: <title> {norm(title)!r} differs from the h1 {norm(h1)!r}")
    sources, errs = load_sources(root, rel, spec, cache)
    problems += errs
    try:
        src_paths = json.loads(spec) if spec else {}
    except json.JSONDecodeError:
        src_paths = {}
    for run in [] if anchors_only else scan.bare:
        problems.append(f"{rel}: number without an anchor in {run[:80]!r}")
    checked = 0
    for it in scan.items:
        text = it["text"]
        if "data-lit" in it:
            if not literal_ok(it["data-lit"], text):
                problems.append(f"{rel}: literal {text!r} is not an allowed {it['data-lit']!r} literal")
            continue
        src_name = it.get("data-src", "run")
        src = sources.get(src_name)
        if src is None:
            problems.append(f"{rel}: anchor {text!r} cites unknown source {src_name!r}")
            continue
        ptr, ptr2 = it.get("data-path", ""), it.get("data-path2")
        try:
            value = pointer_get(src, ptr)
            value2 = pointer_get(src, ptr2) if ptr2 else None
        except (KeyError, IndexError, ValueError) as e:
            problems.append(f"{rel}: {src_name}{ptr}: path not in the source ({e})")
            continue
        if it.get("data-rule") == "pct_of" and ptr2 is None:
            problems.append(f"{rel}: pct_of anchor {text!r} has no data-path2")
            continue
        why = check_rule(it.get("data-rule", ""), text, value, value2, ptr, int(it.get("data-dp", "0")))
        if why:
            problems.append(f"{rel}: {src_name}{ptr}: {why}")
        if cited is not None:
            cited.add((src_paths.get(src_name), ptr))
        checked += 1
    return problems, checked, norm(" ".join(scan.visible))


class _ListMarkers(HTMLParser):
    """The numbers a browser draws for ordered-list items (1., 2., ...): printed in the PDF, absent from the HTML text."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack: list[int | None] = []
        self.markers: list[str] = []
        self.unsupported: list[str] = []  # numbering this count does not model (letters, roman, reversed, set values)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "ol":
            if "type" in a or "reversed" in a:
                self.unsupported.append("<ol> with " + " and ".join(k for k in ("type", "reversed") if k in a))
            self.stack.append(int(a.get("start") or 1) - 1)
        elif tag == "ul":
            self.stack.append(None)
        elif tag == "li" and self.stack and self.stack[-1] is not None:
            if "value" in a:
                self.unsupported.append("<li value> in an ordered list")
            self.stack[-1] += 1
            self.markers.append(str(self.stack[-1]))

    def handle_endtag(self, tag):
        if tag in ("ol", "ul") and self.stack:
            self.stack.pop()


def list_marker_digits(html_text: str) -> tuple[list[str], list[str]]:
    """The digits of the ordered-list numbers a browser prints, and any list numbering this count does not model."""
    scan = _ListMarkers()
    scan.feed(html_text)
    scan.close()
    return re.findall(r"\d", "".join(scan.markers)), scan.unsupported


def check_pdf(root: Path, pdf: Path, html_visible: dict[str, str], recorded: dict) -> list[str]:
    rel = pdf.relative_to(root).as_posix()
    html_rel = rel[:-4] + ".html"
    html_path = root / html_rel
    if not html_path.is_file():
        return [f"{rel}: no HTML source {html_rel}"]
    problems = []
    want = hashlib.sha256(html_path.read_bytes()).hexdigest()
    if recorded.get(rel) != want:
        problems.append(f"{rel}: not printed from the current {html_rel} (re-run make briefs)")
    from pypdf import PdfReader
    text = " ".join(page.extract_text() or "" for page in PdfReader(str(pdf)).pages)
    # The same digits, counted (text extraction may read table cells out of order, and wrapping can split a token;
    # neither changes the count of each digit). The recorded hash above ties the PDF to the exact HTML.
    # Ordered-list item numbers are drawn by the browser, so they appear in the PDF but not in the HTML text (D-371).
    markers, unsupported = list_marker_digits(html_path.read_text())
    for what in sorted(set(unsupported)):
        problems.append(f"{rel}: {html_rel} has {what}; the PDF digit check counts only plain 1, 2, 3 numbering")
    shown = re.findall(r"\d", html_visible.get(html_rel, "")) + markers
    if sorted(re.findall(r"\d", text)) != sorted(shown):
        problems.append(f"{rel}: the digits in the PDF differ from those in {html_rel}")
    return problems


def pdf_pages(path: Path) -> int:
    from pypdf import PdfReader
    return len(PdfReader(str(path)).pages)


def bias_problems(rel: str, cited: set, required: bool) -> list[str]:
    """Both bias figures, or neither (required: both)."""
    have = [p for p in BIAS_POINTERS if (CYCLE, p) in cited]
    # Any anchored bias figure (any cycle window or county type, or an experiment record's bias field) is a disclosure.
    discloses = any((src == CYCLE and ptr.endswith("median_signed_log_error")) or
                    (src or "").startswith("validation/experiments/") and "bias" in ptr for src, ptr in cited)
    if (required or discloses) and len(have) < len(BIAS_POINTERS):
        missing = [p for p in BIAS_POINTERS if p not in have]
        return [f"{rel}: baseline bias disclosure needs both the expansion-period and the full-cycle figure anchored to {CYCLE} (missing {missing})"]
    return []


def panel_problems(root: Path) -> list[str]:
    """D-254: a published run's sensitivity panel must have been built for that run's own flags. A panel read from the
    build-time cache carries the flags of the run that built it (sensitivity.computed_for); they must equal the run's own
    (reproduce.panel_flags). A panel computed in the run itself has no cache path and needs no check."""
    out = []
    for path in sorted((root / GENERATED / "runs").glob("*.json")):
        if held_back(path.name):  # D-536 follow-up: a held-back state's run file is sealed; skipped by name, never opened
            continue
        try:
            d = json.loads(path.read_text())
        except (json.JSONDecodeError, UnicodeDecodeError):
            continue
        sens = d.get("sensitivity") if isinstance(d, dict) else None
        if not isinstance(sens, dict) or not ({"cache", "scenarios", "baseline"} & sens.keys()):
            continue
        rel = path.relative_to(root).as_posix()
        own = (d.get("reproduce") or {}).get("panel_flags")
        if own is None:
            out.append(f"{rel}: reproduce.panel_flags missing: cannot show which run built the sensitivity panel (remake the run)")
        elif "cache" in sens and sens.get("computed_for") != own:
            out.append(f"{rel}: sensitivity panel was built by another run ({sens.get('computed_for')!r}, not this run's {own!r}): "
                       "delete outputs/cache and remake the run")
    return out


# --------------------------------------------------------------------------- place data knowledge base (D-291)

PLACES = "app/public/bundles/pa/places"
PLACE_STATUSES = {"ok", "controlled", "open_interval", "no_margin", "not_available"}
PLACE_VS = {"higher", "lower", "not_different", "not_available", "not_compared", "is_state"}
_ACS_ROWS: dict = {}


def _sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _acs_rows(path: Path, state: str = "42") -> dict:
    """GEO_ID -> {column: text} for one state's rows of a Summary File table (read once per run). Written apart from
    the generator (pipeline/kb_place_data.py), as the rest of this check is."""
    key = str(path)
    if key not in _ACS_ROWS:
        rows = {}
        with path.open(encoding="utf-8") as f:
            cols = f.readline().rstrip("\r\n").split("|")
            for line in f:
                gid = line[: line.find("|")]
                if gid[9:11] == state and gid[:9] in ("0400000US", "0500000US", "0600000US", "610U900US", "620L900US"):
                    rows[gid] = dict(zip(cols, line.rstrip("\r\n").split("|")))
        _ACS_ROWS[key] = rows
    return _ACS_ROWS[key]


def _acs_value(text: str):
    t = text.strip()
    try:
        x = float(t)
    except ValueError:
        return None
    return None if x <= -100000000 else x


def acs_cell(root: Path, rel: str, geo_id: str, table: str, line: int):
    """[estimate, margin] as Census's file gives them: an annotated estimate is None; a controlled margin
    (-555555555) is 0; any other annotated margin is None."""
    row = _acs_rows(root / rel).get(geo_id)
    if row is None:
        return [None, None]
    e = _acs_value(row.get(f"{table.upper()}_E{line:03d}", ""))
    mt = row.get(f"{table.upper()}_M{line:03d}", "").strip()
    m = 0.0 if mt == "-555555555" else _acs_value(mt)
    return [e, None if e is None else m]


def bps_county_cell(root: Path, s: dict):
    """Single-family units for a county and year from Census's county file (spot checks)."""
    y, county = s["line"], s["geo_id"][-5:]
    d = root / ("data/raw/census_bps_county_1990s" if y < 2000 else "data/raw/census_bps_county")
    for line in (d / f"co{y}a.txt").read_text(encoding="latin-1").splitlines():
        f = [x.strip() for x in line.split(",")]
        if len(f) >= 17 and f[0].isdigit() and f[1].zfill(2) + f[2].zfill(3) == county:
            return [int(f[7]), None]
    return [None, None]


def _round_like(kind: str, x: float):
    return round(x, 4) if kind == "share" else int(round(x)) if kind in ("count", "dollars") else round(x, 2)


def _derived(root: Path, src: dict, sources: dict, geo: str, f: dict):
    """Recompute a share or ratio from its published cells (ACS Handbook formulas)."""
    t = f["src"].split(":")[1]
    def c(table, ln):
        return acs_cell(root, sources[f"acs:{table}"]["file"], geo, table, ln)
    nums = [c(t, ln) for ln in f["num"]]
    dens = []
    for d in f["den"]:
        if isinstance(d, str):
            tt, ln = d.split(":")
            dens.append((1, c(tt, int(ln))))
        else:
            dens.append((1 if d > 0 else -1, c(t, abs(d))))
    if any(x[0] is None or x[1] is None for x in nums + [y for _, y in dens]):
        return None
    def rss(parts):
        nz = [m for e, m in parts if e != 0]
        z = [m for e, m in parts if e == 0]
        return math.sqrt(sum(m * m for m in nz) + (max(z) ** 2 if z else 0.0))
    x, mx = sum(n[0] for n in nums), rss(nums)
    y, my = sum(s_ * d[0] for s_, d in dens), rss([d for _, d in dens])
    if y <= 0:
        return None
    r = x / y
    rad = mx * mx - r * r * my * my
    m = math.sqrt(rad if (rad >= 0 and f["f"] == "share") else mx * mx + r * r * my * my) / y
    return [_round_like(f["kind"], r), round(m, 4 if f["kind"] == "share" else 2)]


def place_problems(root: Path) -> tuple[list[str], int]:
    """The place data knowledge base (pipeline/kb_place_data.py, D-291): every value is checked against Census's own
    files wherever they are present with the recorded SHA-256 (ACS cells and the shares and means derived from them;
    BPS county and state history against the county files); everywhere, every value has a known source and status,
    "not available" carries a reason and no number, and each comparison with the state follows from the values and
    margins shown. Returns (problems, numbers checked)."""
    idx_path = root / PLACES / "index.json"
    if not idx_path.is_file():
        return [], 0
    idx = json.loads(idx_path.read_text())
    sources = idx["sources"]
    present = {}
    for k, s in sources.items():
        if "file" in s:
            p = root / s["file"]
            present[k] = p.is_file() and _sha256_file(p) == s["sha256"]
    probs: list[str] = []
    n = 0
    county_files = {}
    specs = idx["facts"]
    state_path = root / PLACES / f"state/{idx['state']}.json"
    state_vals = ({f["fact"]: f for sec in json.loads(state_path.read_text())["sections"].values() for f in sec}
                  if state_path.is_file() else {})
    for k in idx["files"]:
        path = root / PLACES / f"{k}.json"
        if not path.is_file():
            probs.append(f"{PLACES}/{k}.json listed in the index but missing")
            continue
        doc = json.loads(path.read_text())
        geo = doc["geo"]["id"]
        for sec in doc["sections"].values():
            for raw in sec:
                if raw.get("fact") not in specs:
                    probs.append(f"{PLACES}/{k}.json: fact {raw.get('fact')!r} not described in the index")
                    continue
                st = state_vals.get(raw["fact"], {})
                f = {**specs[raw["fact"]], "status": "ok", "vs": "not_compared", **raw, "key": raw["fact"],
                     "st": st.get("v"), "st_moe": st.get("moe")}
                where = f"{PLACES}/{k}.json {f['key']}"
                if f["status"] not in PLACE_STATUSES:
                    probs.append(f"{where}: unknown status {f['status']!r}")
                if f["status"] == "not_available":
                    if f.get("v") is not None or not f.get("reason"):
                        probs.append(f"{where}: not available needs a reason and no value")
                    continue
                if f.get("v") is None:
                    probs.append(f"{where}: status {f['status']} without a value")
                    continue
                srcs = f["src"].split(",")
                if any(s_ not in sources for s_ in srcs):
                    probs.append(f"{where}: unknown source {f['src']!r}")
                if "vs" in f and f["vs"] not in PLACE_VS:
                    probs.append(f"{where}: unknown comparison {f['vs']!r}")
                if f.get("vs") in ("higher", "lower", "not_different") and f.get("moe") is not None and f.get("st_moe") is not None:
                    se = math.hypot(f["moe"], f["st_moe"]) / 1.645
                    d = f["v"] - f["st"]
                    want = ("higher" if d > 1.645 * se else "lower" if d < -1.645 * se else "not_different") if se else (
                        "higher" if d > 0 else "lower" if d < 0 else "not_different")
                    if want != f["vs"]:
                        probs.append(f"{where}: comparison {f['vs']} does not follow from the values ({want})")
                if f["src"].startswith("acs:") and present.get(f["src"]):
                    t = f["src"].split(":")[1]
                    got = (acs_cell(root, sources[f["src"]]["file"], geo, t, f["num"][0]) if f["f"] == "cell"
                           else _derived(root, sources[f["src"]], sources, geo, f))
                    if got is not None and f["f"] == "cell":
                        got = [_round_like(f["kind"], got[0]) if f["kind"] in ("count", "dollars") else got[0],
                               None if got[1] is None else round(got[1], 2)]
                    if got is None or got[0] != f["v"] or (got[1] is not None and got[1] != f.get("moe")):
                        probs.append(f"{where}: {f['v']} (margin {f.get('moe')}) differs from Census's file ({got})")
                    n += 1
        h = doc.get("history", {})
        if doc["geo"]["kind"] in ("county", "state") and h.get("status") == "ok":
            county_files[doc["geo"]["code"]] = h
    if all(present.get(k) is not False for k in ("bps",)) and county_files:
        bps = sources.get("bps", {}).get("files", {})
        ok_files = all((root / v["county"]).is_file() and _sha256_file(root / v["county"]) == v["county_sha256"] for v in bps.values())
        if ok_files:
            tot = {}
            for y, v in bps.items():
                for line in (root / v["county"]).read_text(encoding="latin-1").splitlines():
                    f = [x.strip() for x in line.split(",")]
                    if len(f) >= 17 and f[0].isdigit() and f[1].zfill(2) == "42":
                        u = [int(f[i]) for i in (7, 10, 13, 16)]
                        tot[("42" + f[2].zfill(3), y)] = [u[0], u[1] + u[2], u[3]]
            years = [str(y) for y in idx["years"]]
            for code, h in county_files.items():
                for i, y in enumerate(years):
                    want = (tot.get((code, y)) if len(code) == 5 else
                            [sum(v[j] for (c, yy), v in tot.items() if yy == y) for j in range(3)])
                    have = [h[t][i] for t in ("1", "2-4", "5+")]
                    if want != have:
                        probs.append(f"{PLACES} {code} history {y}: {have} differs from the BPS county files ({want})")
                    n += 3
    return probs, n


def check_tree(root: Path) -> tuple[list[str], dict]:
    gen = root / GENERATED
    problems: list[str] = []
    stats = {"files": 0, "numbers": 0, "pdfs": 0, "by_check": {}}  # by_check: anchored numbers per check (D-432 record)
    cache: dict = {}
    pp, pn = place_problems(root)
    problems += pp
    stats["numbers"] += pn
    stats["by_check"]["place_problems"] = pn
    for rel in CHECKED_DOCS + ANCHORED_DOCS + RECORD_DOCS:
        path = root / rel
        if not path.is_file():  # a test tree without the deliverables; the repository's own are checked by tests
            continue
        cited: set = set()
        p, n, _vis = check_text_file(root, path, cache, anchors_only=rel in ANCHORED_DOCS + RECORD_DOCS, cited=cited)
        problems += p + bias_problems(rel, cited, rel in BIAS_DOCS)
        stats["files"] += 1
        stats["numbers"] += n
        stats["by_check"]["documents"] = stats["by_check"].get("documents", 0) + n
    hp, hn = hero_problems(root)
    problems += hp
    stats["numbers"] += hn
    stats["by_check"]["hero_problems"] = hn
    stats["files"] += 1 if hn else 0
    wp, wn = workspace_problems(root)
    problems += wp
    stats["numbers"] += wn
    stats["by_check"]["workspace_problems"] = wn
    stats["files"] += 2 if wn else 0
    fp, fnum = next_funnel_problems(root)
    problems += fp
    stats["numbers"] += fnum
    stats["by_check"]["next_funnel_problems"] = fnum
    stats["files"] += 1 if fnum else 0
    lp, lnum = levers_problems(root)
    problems += lp
    stats["numbers"] += lnum
    stats["by_check"]["levers_problems"] = lnum
    stats["files"] += 1 if lnum else 0
    cbp, cbn = combos_problems(root)
    problems += cbp
    stats["numbers"] += cbn
    stats["by_check"]["combos_problems"] = cbn
    stats["files"] += 1 if cbn else 0
    ap, anum = accuracy_problems(root)
    problems += ap
    stats["numbers"] += anum
    stats["by_check"]["accuracy_problems"] = anum
    stats["files"] += 1 if anum else 0
    dfp, dfn = display_figures_problems(root)
    problems += dfp
    stats["numbers"] += dfn
    stats["by_check"]["display_figures_problems"] = dfn
    stats["files"] += 1 if dfn else 0
    scp, scn = scorecard_problems(root)
    problems += scp
    stats["numbers"] += scn
    stats["by_check"]["scorecard_problems"] = scn
    stats["files"] += 1 if scn else 0
    abp, abn, abf = answer_bundle_problems(root)  # D-460 (states lane)
    problems += abp
    stats["numbers"] += abn
    stats["by_check"]["answer_bundle_problems"] = abn
    stats["files"] += abf
    sp, snum, sfiles = state_panel_problems(root)
    problems += sp
    stats["numbers"] += snum
    stats["by_check"]["state_panel_problems"] = snum
    stats["files"] += sfiles
    fbp, fbn, fbf = fiscal_bundle_problems(root)
    problems += fbp
    stats["numbers"] += fbn
    stats["by_check"]["fiscal_bundle_problems"] = fbn
    stats["files"] += fbf
    mbp, mbn = market_bundle_problems(root)
    problems += mbp
    stats["numbers"] += mbn
    stats["by_check"]["market_bundle_problems"] = mbn
    stats["files"] += 1 if mbn else 0
    if not gen.exists():
        return problems, stats
    problems += panel_problems(root)
    visible: dict[str, str] = {}
    for path in sorted(gen.rglob("*")):
        if not path.is_file() or path.suffix not in (".md", ".html"):
            continue
        if path.parent == gen / "runs" and held_back(path.name):  # D-536 follow-up: sealed; skipped by name, never opened
            continue
        cited = set()
        p, n, vis = check_text_file(root, path, cache, cited=cited)
        problems += p + bias_problems(path.relative_to(root).as_posix(), cited, False)
        problems += no_all_levels_net(path.relative_to(root).as_posix(), cited)
        stats["files"] += 1
        stats["numbers"] += n
        stats["by_check"]["generated"] = stats["by_check"].get("generated", 0) + n
        visible[path.relative_to(root).as_posix()] = vis
    pdfs = sorted(p for p in gen.rglob("*.pdf") if not (p.parent == gen / "runs" and held_back(p.name)))
    if pdfs:
        rec_path = root / PDF_SOURCES
        recorded = json.loads(rec_path.read_text()) if rec_path.is_file() else {}
        for pdf in pdfs:
            problems += check_pdf(root, pdf, visible, recorded)
            stats["pdfs"] += 1
        printed = {p.relative_to(root).as_posix()[:-4] for p in pdfs}
        for rel in visible:
            if rel.endswith(".html") and rel[:-5] not in printed:
                problems.append(f"{rel}: PDFs are present but this page has none (re-run make briefs-pdf)")
    return problems, stats



# --------------------------------------------------------------------------- public budgets (R14 extension, D-357)
FISCAL_DROPPED = (re.compile(r"/crosscheck_school_millage(/.*)?"), re.compile(r"/closure/levels/[a-z_]+/by_county(/.*)?"))
ALL_LEVELS = "sum_across_levels_not_a_budget_result"


def no_all_levels_net(rel: str, cited: set) -> list[str]:
    """D-357: a generated document never shows a sum across levels of government (each level has its own budget)."""
    return [f"{rel}: shows a sum across levels of government ({ptr}); each level has its own budget"
            for src, ptr in sorted(cited, key=str) if src and "fiscal" in src and ALL_LEVELS in (ptr or "")]


def fiscal_bundle_problems(root: Path) -> tuple[list[str], int, int]:
    """The public-budgets bundles (app/scripts/build-fiscal.ts, D-357): app/public/bundles/<abbr>/fiscal.json is a pruned
    copy of validation/fiscal/fiscal_<fips>.json at the same JSON Pointers. The source must have the recorded SHA-256;
    every value kept in the bundle must equal the source at its pointer; and only the listed parts may be left out (the
    school-millage cross-check and each closure level's per-county rows), so no caution, line or reading can be
    dropped. Returns (problems, numbers checked, files checked)."""
    import hashlib
    probs: list[str] = []
    n = files = 0
    # D-402: the district files (fiscal_districts/<scenario>.json) are whole copies of validation/fiscal/districts_<fips>/
    for path in sorted([*(root / "app/public/bundles").glob("*/fiscal.json"), *(root / "app/public/bundles").glob("*/fiscal_districts/*.json")]):
        rel = path.relative_to(root).as_posix()
        files += 1
        doc = json.loads(path.read_text())
        meta = doc.pop("_bundle", None) or {}
        src_rel = (meta.get("source") or {}).get("path", "")
        if not src_rel.startswith("validation/fiscal/") or ".." in src_rel:
            probs.append(f"{rel}: source {src_rel!r} is not a validation/fiscal output")
            continue
        sp = root / src_rel
        if not sp.is_file():
            probs.append(f"{rel}: source {src_rel} does not exist")
            continue
        raw = sp.read_bytes()
        if hashlib.sha256(raw).hexdigest() != meta["source"].get("sha256"):
            probs.append(f"{rel}: source {src_rel} SHA-256 differs (rebuild with node app/scripts/build-fiscal.ts)")
            continue
        src = json.loads(raw)

        def walk(b, s, ptr: str) -> None:
            nonlocal n
            if isinstance(b, dict):
                if not isinstance(s, dict):
                    probs.append(f"{rel}: {ptr or '/'} is an object, the source is not")
                    return
                for k in s:
                    if k not in b and not any(r.fullmatch(f"{ptr}/{k}") for r in FISCAL_DROPPED):
                        probs.append(f"{rel}: {ptr}/{k} is in the source but left out of the bundle")
                for k, v in b.items():
                    if k not in s:
                        probs.append(f"{rel}: {ptr}/{k} is not in the source")
                        continue
                    walk(v, s[k], f"{ptr}/{k.replace('~', '~0').replace('/', '~1')}")
            elif isinstance(b, list):
                if not isinstance(s, list) or len(s) != len(b):
                    probs.append(f"{rel}: {ptr} differs in length from the source")
                    return
                for i, (x, y) in enumerate(zip(b, s)):
                    walk(x, y, f"{ptr}/{i}")
            else:
                if isinstance(b, (int, float)) and not isinstance(b, bool):
                    n += 1
                # numbers compare by value (JSON writes 1.0 as 1); a bool never equals a number here
                if b != s or isinstance(b, bool) != isinstance(s, bool):
                    probs.append(f"{rel}: {ptr} differs from {src_rel}")

        walk(doc, src, "")
        # D-358: the every-occupant-counted reading stores its yearly net for the local levels (statewide and for each
        # county), with ordered P10 <= P50 <= P90, and no state net
        for sk, sc in (src.get("scenarios") or {}).items():
            blocks = [(f"/scenarios/{sk}/state/by_attribution/gross", ((sc.get("state") or {}).get("by_attribution") or {}).get("gross"))]
            blocks += [(f"/scenarios/{sk}/counties/{g}/gross_reading", c.get("gross_reading")) for g, c in (sc.get("counties") or {}).items()]
            for ptr, blk in blocks:
                if not isinstance(blk, dict):
                    continue
                net = blk.get("annual_net_at_build_out")
                if not isinstance(net, dict) or set(net) != {"county", "municipality", "school_district"}:
                    probs.append(f"{src_rel}: {ptr}/annual_net_at_build_out is missing or is not the three local levels")
                    continue
                for lv, q in net.items():
                    n += 3
                    if not (q["p10"] <= q["p50"] <= q["p90"]):
                        probs.append(f"{src_rel}: {ptr}/annual_net_at_build_out/{lv} is not ordered P10 <= P50 <= P90")
    return probs, n, files


# --------------------------------------------------------------------------- market conditions now (R14 extension, D-359)
MARKET_BUNDLE = "app/public/bundles/market.json"
MARKET_EXTRACTS = "data/sample/market_signals/"
MARKET_SIGNAL_ROWS = {"sloos_mortgage": ("sloos", "mortgage"), "sloos_construction": ("sloos", "construction"), "nrs_months_supply": ("nrs", None)}
MARKET_PROSE = ("label", "about", "caution", "not_shown_rule")
MARKET_SIGNAL_PROSE = ("title", "unit", "unit_long", "meaning", "series_note")
# D-359, D-169: the signals are context; no text or field may tie them to an economy or read them as a forecast.
MARKET_NO_ECONOMY = re.compile(r"\b(typical|expansion|downturn|recession|boom|bust|expects?|expected|predict\w*|will (?:fall|rise|turn|drop))\b", re.I)
MARKET_KEYS_BANNED = re.compile(r"economy|typical|expansion|downturn|scenario|condition", re.I)


def market_bundle_problems(root: Path) -> tuple[list[str], int]:
    """The market-conditions bundle (pipeline/market_signals.py build, D-359): every number in it is re-read here from
    the committed extracts it names (data/sample/market_signals/, SHA-256 recorded): each signal's whole history in
    order, its latest value and period (the last history point), each value with exactly one decimal as the extract
    writes it. Plain-words fields carry no figure other than a year; no field name or text ties a signal to an economy
    or reads it as a forecast; the bundle is marked as not used in any estimate; each source records its licence,
    terms page and raw file checksum. Returns (problems, numbers checked)."""
    import csv
    import hashlib
    path = root / MARKET_BUNDLE
    if not path.is_file():
        return [], 0
    probs: list[str] = []
    n = 0
    doc = json.loads(path.read_text())
    meta = doc.get("_bundle") or {}
    if meta.get("used_in_estimates") is not False:
        probs.append(f"{MARKET_BUNDLE}: must be marked used_in_estimates false")
    rows: dict[str, list[dict]] = {}
    for key, ex in (meta.get("extracts") or {}).items():
        rel = ex.get("path", "")
        if not rel.startswith(MARKET_EXTRACTS) or ".." in rel or not (root / rel).is_file():
            probs.append(f"{MARKET_BUNDLE}: extract {rel!r} is not a committed file under {MARKET_EXTRACTS}")
            continue
        raw = (root / rel).read_bytes()
        if hashlib.sha256(raw).hexdigest() != ex.get("sha256"):
            probs.append(f"{MARKET_BUNDLE}: extract {rel} SHA-256 differs (rebuild: uv run python -m pipeline.market_signals build)")
            continue
        rows[key] = list(csv.DictReader(raw.decode("utf-8").splitlines()))

    def walk_keys(x, where: str) -> None:
        if isinstance(x, dict):
            for k, v in x.items():
                if MARKET_KEYS_BANNED.search(k):
                    probs.append(f"{MARKET_BUNDLE}: field {where}/{k} names an economy or scenario")
                walk_keys(v, f"{where}/{k}")
        elif isinstance(x, list):
            for i, v in enumerate(x):
                walk_keys(v, f"{where}/{i}")
    walk_keys(doc, "")

    def prose(text, where: str) -> None:
        if not isinstance(text, str) or not text:
            probs.append(f"{MARKET_BUNDLE}: {where} is missing")
            return
        if re.search(r"\d", re.sub(r"\b(?:19|20)\d{2}\b", "", text)):
            probs.append(f"{MARKET_BUNDLE}: {where} carries a figure other than a year")
        if MARKET_NO_ECONOMY.search(text):
            probs.append(f"{MARKET_BUNDLE}: {where} ties the signals to an economy or a forecast ({MARKET_NO_ECONOMY.search(text).group(0)!r})")
        if re.search(r"[\u2013\u2014]", text):
            probs.append(f"{MARKET_BUNDLE}: {where} has an en or em dash")
    for k in MARKET_PROSE:
        prose(doc.get(k), k)
    if "not a forecast" not in (doc.get("caution") or ""):
        probs.append(f"{MARKET_BUNDLE}: the caution must say the signals are not a forecast")
    for sid, src in (doc.get("sources") or {}).items():
        for k in ("licence", "terms_url", "url", "attribution"):
            if not src.get(k):
                probs.append(f"{MARKET_BUNDLE}: source {sid} lacks {k}")
        if not re.fullmatch(r"[0-9a-f]{64}", (src.get("raw_file") or {}).get("sha256", "")):
            probs.append(f"{MARKET_BUNDLE}: source {sid} lacks its raw file SHA-256")
    seen = set()
    for i, s in enumerate(doc.get("signals") or []):
        where = f"/signals/{i}"
        seen.add(s.get("id"))
        for k in MARKET_SIGNAL_PROSE:
            prose(s.get(k), f"{where}/{k}")
        if s.get("source") not in (doc.get("sources") or {}):
            probs.append(f"{MARKET_BUNDLE}: {where} cites an unrecorded source")
        spec = MARKET_SIGNAL_ROWS.get(s.get("id"))
        if not spec:
            probs.append(f"{MARKET_BUNDLE}: {where} is not a known signal ({s.get('id')})")
            continue
        key, sig = spec
        ex = rows.get(key)
        if ex is None:
            continue
        want = [(r["quarter"], r["value"]) for r in ex if r["signal"] == sig] if key == "sloos" else [(r["month"], r["value"]) for r in ex]
        for p_, v in want:
            if not re.fullmatch(r"-?\d+\.\d", v):
                probs.append(f"{MARKET_BUNDLE}: extract value {v!r} ({key} {p_}) is not written with one decimal")
                break
        got = s.get("history") or []
        if [(h[0], float(h[1])) for h in got] != [(p_, float(v)) for p_, v in want]:
            probs.append(f"{MARKET_BUNDLE}: {where}/history differs from {key} extract")
        n += len(got)
        last = want[-1] if want else None
        lat = s.get("latest") or {}
        if not last or lat.get("period") != last[0] or float(lat.get("value", "nan")) != float(last[1]):
            probs.append(f"{MARKET_BUNDLE}: {where}/latest is not the extract's last row")
        n += 1
        if s.get("first") != (want[0][0] if want else None):
            probs.append(f"{MARKET_BUNDLE}: {where}/first is not the extract's first row")
    for sid in MARKET_SIGNAL_ROWS:
        if sid not in seen:
            probs.append(f"{MARKET_BUNDLE}: signal {sid} is missing")
    return probs, n


# --------------------------------------------------------------------------- state panels (R14 extension, D-353)
def answer_bundle_problems(root: Path) -> tuple[list[str], int, int]:
    """D-460 (states lane): every state answer bundle outside Pennsylvania (app/public/bundles/<abbr>/answers.json) and its
    district bundle. Each figure shown (the current-law path and every choice's P10/P50/P90 under each economy) must be an
    ordered integer triple; the current-law path must equal the state's published run (docs/generated/runs/<abbr>.json)
    where there is one; each district bundle's state totals must equal the answer's figures and its run's per-draw check
    must have passed. Where the run file is present (outputs/app-runs/<abbr>-<run>/run_<fips>.json), its SHA-256 must
    equal the bundle's record and every typical figure must equal the run's. Pennsylvania's bundle has its own checks.
    Returns (problems, numbers checked, files checked)."""
    import hashlib
    probs: list[str] = []
    n = files = 0

    def triple(where: str, q) -> list | None:
        nonlocal n
        v = [q.get("p10"), q.get("p50"), q.get("p90")] if isinstance(q, dict) else None
        if not (v and all(isinstance(x, (int, float)) and float(x).is_integer() for x in v) and v[0] <= v[1] <= v[2]):
            probs.append(f"{where}: not an ordered whole-number P10/P50/P90 triple")
            return None
        n += 3
        return v

    for path in sorted((root / "app/public/bundles").glob("*/answers.json")):
        abbr = path.parent.name
        if abbr == "pa":
            continue
        rel = path.relative_to(root).as_posix()
        files += 1
        a = json.loads(path.read_text())
        base = triple(f"{rel}: current-law path", a["context"]["baseline_five_year"])
        pub = root / "docs/generated/runs" / f"{abbr}.json"
        if base and pub.is_file():
            b = json.loads(pub.read_text())["baseline"]["five_year_total"]
            if base != [b["p10"], b["p50"], b["p90"]]:
                probs.append(f"{rel}: current-law path differs from {pub.relative_to(root).as_posix()}")
        runs = {}
        for key, ref in a.get("runs", {}).items():
            f = root / "outputs/app-runs" / f"{abbr}-{key}" / f"run_{a['state_fips']}.json"
            if f.is_file():
                raw = f.read_bytes()
                if hashlib.sha256(raw).hexdigest() != ref.get("run_json_sha256"):
                    probs.append(f"{rel}: run {key} file SHA-256 differs from the bundle's record")
                else:
                    runs[key] = json.loads(raw)
        for c in a["choices"]:
            if c.get("not_available"):
                continue
            for econ, r in c.get("conditions", {}).items():
                triple(f"{rel}: {c['id']} {econ}", r.get("five_year"))
            run = runs.get(c["run"])
            t = c.get("conditions", {}).get("typical", {}).get("five_year")
            if run is not None and t:
                block = next((x for x in run.get("scenarios", []) if x.get("scenario") == c["scenario"]), None)
                src = (block or {}).get("increment_vs_baseline", {}).get("five_year_total")
                if not src or [src["p10"], src["p50"], src["p90"]] != [t["p10"], t["p50"], t["p90"]]:
                    probs.append(f"{rel}: {c['id']} differs from run {c['run']} scenarios[{c['scenario']}]")
        dd = path.parent / "districts"
        if (dd / "draws.json").is_file():
            files += 1
            d = json.loads((dd / "draws.json").read_text())
            if d.get("per_draw_check", {}).get("passed") is not True:
                probs.append(f"{rel}: districts do not add to the state in every draw")
            for sid, tot in d.get("state_total", {}).items():
                c = next((x for x in a["choices"] if x["id"] == sid), None)
                t = (c or {}).get("conditions", {}).get("typical", {}).get("five_year")
                if not t or [tot["p10"], tot["p50"], tot["p90"]] != [t["p10"], t["p50"], t["p90"]]:
                    probs.append(f"{dd.relative_to(root).as_posix()}/draws.json: state total for {sid} differs from the answer")
            for ch, by in d.get("districts", {}).items():
                for did, per in by.items():
                    for sid, q in per.items():
                        triple(f"{dd.relative_to(root).as_posix()}/draws.json: {ch} {did} {sid}", q)
    return probs, n, files


def state_panel_problems(root: Path) -> tuple[list[str], int, int]:
    """The per-state baseline and data panels (app/scripts/build-state-panels.ts, D-353): every figure is an ordered
    integer P10/P50/P90 triple citing a recorded run (or a committed bundle file) and a JSON Pointer; each run record
    with a run ID equal to the state's answer bundle must carry its SHA-256; the statewide five-year baseline must equal
    the answer bundle's. Where the run files are present (<root>/<path>), each run file's SHA-256 is checked, every
    figure is compared with the value at its pointer and every county count is recounted.
    Returns (problems, numbers checked, files checked)."""
    import hashlib
    probs: list[str] = []
    n = files = 0
    for path in sorted((root / "app/public/bundles").glob("*/state_panel.json")):
        rel = path.relative_to(root).as_posix()
        files += 1
        doc = json.loads(path.read_text())
        answers = json.loads((path.parent / "answers.json").read_text())
        runs = doc.get("runs", {})
        loaded: dict = {}
        for key, rec in runs.items():
            if not all(rec.get(k) for k in ("path", "run_id", "sha256")):
                probs.append(f"{rel}: run {key} lacks path, run_id or sha256")
                continue
            ref = answers.get("runs", {}).get(key)
            if ref and (ref["run_id"] != rec["run_id"] or ref["run_json_sha256"] != rec["sha256"]):
                probs.append(f"{rel}: run {key} differs from the answer bundle's record")
            f = root / rec["path"]
            if f.is_file():
                raw = f.read_bytes()
                if hashlib.sha256(raw).hexdigest() != rec["sha256"]:
                    probs.append(f"{rel}: run {key} file {rec['path']} SHA-256 differs")
                else:
                    loaded[key] = json.loads(raw)

        def check(where: str, c) -> None:
            nonlocal n
            if c is None:
                return
            q = c.get("q")
            if not (isinstance(q, list) and len(q) == 3 and all(isinstance(v, int) for v in q) and q[0] <= q[1] <= q[2]):
                probs.append(f"{rel}: {where} is not an ordered P10/P50/P90 triple")
                return
            n += 3
            if c.get("file"):
                src = json.loads((root / "app/public" / c["file"]).read_text())
            elif c.get("run") in runs:
                src = loaded.get(c["run"])
            else:
                probs.append(f"{rel}: {where} cites unrecorded run {c.get('run')}")
                return
            if src is None:
                return
            try:
                v = pointer_get(src, c["ptr"])
            except (KeyError, IndexError):
                probs.append(f"{rel}: {where}: pointer {c['ptr']} not found")
                return
            if [v.get("p10"), v.get("p50"), v.get("p90")] != q:
                probs.append(f"{rel}: {where} differs from its source at {c['ptr']}")

        b = doc["baseline"]
        check("state five-year", b["state"]["five_year"])
        ctx = answers["context"]["baseline_five_year"]
        if b["state"]["five_year"]["q"] != [ctx["p10"], ctx["p50"], ctx["p90"]]:
            probs.append(f"{rel}: state five-year baseline differs from the answer bundle")
        for i, c in enumerate(b["state"]["by_year"]):
            check(f"state year {i}", c)
        for area in b["counties"] + b["districts"]["house"] + b["districts"]["senate"]:
            check(f"area {area.get('geoid') or area.get('district')}", area["five_year"])
            for i, c in enumerate(area["by_year"]):
                check(f"area {area.get('geoid') or area.get('district')} year {i}", c)
        for law in doc.get("laws", []):
            check(f"law {law['law']}", law.get("effect"))
        cur = loaded.get("current")
        counts = [doc["data_mode"]["measured_lots"]] + [c for r in doc["data_panel"] for c in (r.get("counts") or {}).values()]
        for c in counts:
            n += 1
            if cur is None or not c.get("field"):
                continue
            rows = pointer_get(cur, c["ptr"])
            got = sum(1 for r in rows if str(r.get(c["field"])) in c["values"])
            if got != c["n"] or len(rows) != c["of"]:
                probs.append(f"{rel}: count at {c['ptr']} ({c['field']}) is {c['n']} of {c['of']}, run has {got} of {len(rows)}")
    return probs, n, files

# --------------------------------------------------------------------------- hero prototype extract (R14 extension)
HERO_EXTRACT = "app/public/bundles/hero.json"


def hero_problems(root: Path) -> tuple[list[str], int]:
    """The hero prototype's compact extract (app/scripts/build-hero-bundles.ts; Paul, 2026-10-25): every figure is a
    P10 <= P50 <= P90 integer triple citing a recorded run (run ID, SHA-256) and a JSON Pointer. Checked against the
    committed outputs it overlaps (each bill run's ID and SHA-256 against the PA answer bundle's record; the bundle's top
    counties; HB 2185's committed run extract) and, where the run files are present (GLASSBOX_FREEZE3_OUTPUTS, else
    <root>/outputs), each run file's SHA-256 against its record and every figure against the value at its pointer.
    Returns (problems, numbers checked)."""
    import hashlib
    import os
    path = root / HERO_EXTRACT
    if not path.is_file():
        return [], 0
    rel = HERO_EXTRACT
    doc = json.loads(path.read_text())
    probs: list[str] = []
    n = 0
    runs = doc.get("runs", {})
    pinned = os.environ.get("GLASSBOX_FREEZE3_OUTPUTS")  # set: every recorded run file must be there and match
    outputs = Path(pinned or (root / "outputs"))
    loaded: dict[str, object] = {}

    def run_doc(key: str):
        if key not in loaded:
            rec = runs[key]
            f = (root if rec.get("committed") else outputs) / rec["path"]
            raw = f.read_bytes() if f.is_file() else None
            if raw is not None and hashlib.sha256(raw).hexdigest() == rec["sha256"]:
                loaded[key] = json.loads(raw)
            else:  # without the pinned folder, a missing or different file is another run: not compared
                if pinned or rec.get("committed"):
                    probs.append(f"{rel}: run {key} ({rec['path']}) {'missing from' if raw is None else 'SHA-256 differs in'} {pinned}")
                loaded[key] = None
        return loaded[key]

    def check(where: str, key: str, ptr: str, fig: dict) -> None:
        nonlocal n
        vals = [fig.get(k) for k in ("p10", "p50", "p90")]
        if key not in runs:
            probs.append(f"{rel}: {where} cites unrecorded run {key}")
            return
        if not all(isinstance(v, int) for v in vals) or not vals[0] <= vals[1] <= vals[2]:
            probs.append(f"{rel}: {where} is not an ordered P10/P50/P90 triple")
            return
        n += 3
        d = run_doc(key)
        if d is not None:
            try:
                q = pointer_get(d, ptr)
            except (KeyError, IndexError):
                probs.append(f"{rel}: {where}: pointer {ptr} not in run {key}")
                return
            if [q.get("p10"), q.get("p50"), q.get("p90")] != vals:
                probs.append(f"{rel}: {where} differs from run {key} at {ptr}")

    for key, rec in runs.items():
        if not all(rec.get(k) for k in ("path", "run_id", "sha256")):
            probs.append(f"{rel}: run {key} lacks path, run_id or sha256")
    for b in doc.get("baselines", []):
        check(f"baseline {b['abbr']}", b["run"], b["pointer"], b)
        pub = f"docs/generated/runs/{b['abbr'].lower()}.json"
        if (root / pub).is_file():  # a state with a published run shows that run's baseline (Paul, 2026-10-25)
            rec = runs.get(b["run"], {})
            if not rec.get("committed") or rec.get("path") != pub:
                probs.append(f"{rel}: baseline {b['abbr']} does not cite its published run {pub}")
            bundle = root / f"app/public/bundles/{b['abbr'].lower()}/answers.json"
            if bundle.is_file():
                q = json.loads(bundle.read_text())["context"]["baseline_five_year"]
                if [b["p10"], b["p50"], b["p90"]] != [q["p10"], q["p50"], q["p90"]]:
                    probs.append(f"{rel}: baseline {b['abbr']} differs from {bundle.relative_to(root)}")
    pa = json.loads((root / "app/public/bundles/pa/answers.json").read_text())
    for bill, entry in doc.get("counties", {}).get("PA", {}).items():
        choice = next((c for c in pa["choices"] if c["id"] == bill), None)
        k = entry.get("typical")
        if not choice or not k:
            continue
        ref = pa["runs"][choice["run"]]
        rec = runs.get(k["run"], {})
        if rec.get("run_id") != ref["run_id"] or rec.get("sha256") != ref["run_json_sha256"]:
            probs.append(f"{rel}: {bill} run record differs from the PA answer bundle's (run ID or SHA-256)")
        for i, r in enumerate(k["rows"]):
            check(f"{bill} county {r['geoid']}", k["run"], f"{k['pointer']}/{i}/five_year_total", r)
        for t in choice["top_counties"]:
            r = next((x for x in k["rows"] if x["name"] == t["name"]), None)
            if not r or [r["p10"], r["p50"], r["p90"]] != [t["five_year"]["p10"], t["five_year"]["p50"], t["five_year"]["p90"]]:
                probs.append(f"{rel}: {bill} {t['name']} differs from the PA answer bundle's top counties")
        if bill == "hb2185":
            ext = json.loads((root / "docs/generated/runs/pa_hb2185.json").read_text())
            ec = next((s.get("counties") for s in ext["scenarios"] if s.get("scenario") == choice["scenario"]), None) or []
            if [(c["geoid"], c["five_year_total"]["p10"], c["five_year_total"]["p50"], c["five_year_total"]["p90"]) for c in ec] != \
                    [(r["geoid"], r["p10"], r["p50"], r["p90"]) for r in k["rows"]]:
                probs.append(f"{rel}: hb2185 counties differ from docs/generated/runs/pa_hb2185.json")
    return probs, n


# --------------------------------------------------------------------------- next-version funnel extract (R14, D-320)
NEXT_FUNNEL = "app/public/bundles/pa/next_funnel.json"
NEXT_FUNNEL_STEP_FIELDS = ("name", "label", "source", "status", "note", "removed", "standalone", "counted",
                           "standalone_counted", "wording", "passed_through")


def next_funnel_problems(root: Path) -> tuple[list[str], int]:
    """The workspace's next-version funnel (app/scripts/build-next-funnel.ts): the Part A stack copied from its
    committed output (validation/parta/next_version/funnel_pa.json, D-319). The source must have the recorded SHA-256;
    every block's levels and step fields, and every judgment value with its sensitivity results, must equal the source
    at the pointer the block names; a step the source leaves null stays null. Returns (problems, numbers checked)."""
    import hashlib
    path = root / NEXT_FUNNEL
    if not path.is_file():
        return [], 0
    doc = json.loads(path.read_text())
    probs: list[str] = []
    n = 0
    sp = root / doc["source"]["path"]
    if not sp.is_file() or hashlib.sha256(sp.read_bytes()).hexdigest() != doc["source"]["sha256"]:
        return [f"{NEXT_FUNNEL}: source {doc['source']['path']} missing or changed"], 0
    src = json.loads(sp.read_text())

    def count(x) -> int:
        if isinstance(x, bool) or x is None:
            return 0
        if isinstance(x, (int, float)):
            return 1
        if isinstance(x, dict):
            return sum(count(v) for v in x.values())
        if isinstance(x, list):
            return sum(count(v) for v in x)
        return 0

    for k in ("what", "status", "counting_rule", "draws", "seed", "l0_seed"):
        if doc.get(k) != src.get(k):
            probs.append(f"{NEXT_FUNNEL}: {k} differs from the source")
    for bill, r in doc["results"].items():
        name = doc["bills"][bill]["name"]
        for where, b in [("state", r["state"]), *((f"county {g}", c) for g, c in r["counties"].items())]:
            try:
                s = pointer_get(src, b["ptr"])
            except (KeyError, IndexError):
                probs.append(f"{NEXT_FUNNEL}: {bill} {where}: pointer {b['ptr']} not in the source")
                continue
            if not b["ptr"].startswith(f"/results/{name}/"):
                probs.append(f"{NEXT_FUNNEL}: {bill} {where}: pointer {b['ptr']} is not this bill's")
            if b["levels"] != s["levels"]:
                probs.append(f"{NEXT_FUNNEL}: {bill} {where}: levels differ from the source")
            n += count(b["levels"])
            if set(b["steps"]) != set(s["steps"]):
                probs.append(f"{NEXT_FUNNEL}: {bill} {where}: steps differ from the source")
                continue
            for k, st in b["steps"].items():
                want = {f: s["steps"][k][f] for f in NEXT_FUNNEL_STEP_FIELDS if f in s["steps"][k]}
                if st != want:
                    probs.append(f"{NEXT_FUNNEL}: {bill} {where} step {k} differs from the source")
                n += count(st)
    for j in doc["judgment"]:
        v = src["s1"].get(j["key"])
        if v is None or j["ptr"] != "/s1/" + j["key"].replace("~", "~0").replace("/", "~1"):
            probs.append(f"{NEXT_FUNNEL}: judgment {j['key']} not in the source")
            continue
        for f in ("step", "low", "central", "high", "effect", "why"):
            if j.get(f) != v.get(f):
                probs.append(f"{NEXT_FUNNEL}: judgment {j['key']} {f} differs from the source")
        for setting, by_bill in j.get("settings", {}).items():
            for bill, got in by_bill.items():
                if got != v["settings"][setting].get(doc["bills"][bill]["name"]):
                    probs.append(f"{NEXT_FUNNEL}: judgment {j['key']} {setting} {bill} differs from the source")
                n += count(got)
        n += count([j.get(f) for f in ("low", "central", "high")])
    return probs, n


# --------------------------------------------------------------------------- workspace extracts (R14 extension, Phase C)
WORKSPACE = "app/public/bundles/pa/workspace.json"
HISTORY = "app/public/bundles/pa/history.json"


def workspace_problems(root: Path) -> tuple[list[str], int]:
    """The workspace's forecast extract (app/scripts/build-workspace.ts): every cite { run, ptr, q } holds ordered
    P10 <= P50 <= P90 integer triples of a recorded run; each run record (run ID, SHA-256) equals the committed PA answer
    bundle's; every by-year cite into yearly_outputs equals the committed yearly block of its run
    (validation/yearly/pa_<run>_yearly_outputs.json, recorded SHA-256, D-320), always; with GLASSBOX_FREEZE3_OUTPUTS
    set, each run file must be there with that SHA-256 and every other cite must equal the value at its pointer. The permit history (pipeline/workspace_history.py): county and state figures equal the
    Census BPS county files wherever those files are present with the recorded SHA-256 (the district allocation is
    rebuilt and compared by tests/python/test_workspace_history.py). Returns (problems, numbers checked)."""
    import hashlib
    import os
    probs: list[str] = []
    n = 0
    path = root / WORKSPACE
    if path.is_file():
        doc = json.loads(path.read_text())
        pa = json.loads((root / "app/public/bundles/pa/answers.json").read_text())
        runs = doc.get("runs", {})
        for key, rec in runs.items():
            ref = pa["runs"].get(key)
            if not ref or rec.get("run_id") != ref["run_id"] or rec.get("sha256") != ref["run_json_sha256"]:
                probs.append(f"{WORKSPACE}: run {key} record differs from the PA answer bundle's")
        pinned = os.environ.get("GLASSBOX_FREEZE3_OUTPUTS")
        loaded: dict[str, object] = {}

        yearly: dict[str, object] = {}
        for key, rec in runs.items():  # committed yearly blocks (D-318, D-320): always checked
            y = rec.get("yearly")
            if not y:
                continue
            f = root / y["path"]
            raw = f.read_bytes() if f.is_file() else None
            if raw is None or hashlib.sha256(raw).hexdigest() != y["sha256"]:
                probs.append(f"{WORKSPACE}: run {key} yearly block {y['path']} missing or changed")
                continue
            yd = json.loads(raw)
            if yd.get("run_id") != rec.get("run_id") or yd.get("published_run_sha256") != rec.get("sha256"):
                probs.append(f"{WORKSPACE}: run {key} yearly block {y['path']} names another run")
                continue
            yearly[key] = {"yearly_outputs": yd["yearly_outputs"]}

        def run_doc(key: str, ptr: str = ""):
            if ptr.startswith("/yearly_outputs/") and runs[key].get("yearly"):
                return yearly.get(key)
            if pinned and key not in loaded:
                f = Path(pinned) / runs[key]["path"]
                raw = f.read_bytes() if f.is_file() else None
                if raw is None or hashlib.sha256(raw).hexdigest() != runs[key]["sha256"]:
                    probs.append(f"{WORKSPACE}: run {key} ({runs[key]['path']}) missing or changed in {pinned}")
                    loaded[key] = None
                else:
                    loaded[key] = json.loads(raw)
            return loaded.get(key)

        def ok(t) -> bool:
            return isinstance(t, list) and len(t) == 3 and all(isinstance(v, int) for v in t) and t[0] <= t[1] <= t[2]

        def walk(x, where: str) -> None:
            nonlocal n
            if isinstance(x, dict) and {"run", "ptr", "q"} <= x.keys():
                q = x["q"]
                series = q if q and isinstance(q[0], list) else [q]
                if x["run"] not in runs or not all(ok(t) for t in series):
                    probs.append(f"{WORKSPACE}: {where}: not ordered P10/P50/P90 triples of a recorded run")
                    return
                n += 3 * len(series)
                d = run_doc(x["run"], x["ptr"])
                if d is not None:
                    try:
                        v = pointer_get(d, x["ptr"])
                    except (KeyError, IndexError):
                        probs.append(f"{WORKSPACE}: {where}: pointer {x['ptr']} not in run {x['run']}")
                        return
                    vv = v if isinstance(v, list) else [v]
                    if [[e["p10"], e["p50"], e["p90"]] for e in vv] != series:
                        probs.append(f"{WORKSPACE}: {where} differs from run {x['run']} at {x['ptr']}")
                return
            if isinstance(x, dict):
                for k, v in x.items():
                    if k != "runs":
                        walk(v, f"{where}/{k}")
            elif isinstance(x, list):
                for i, v in enumerate(x):
                    walk(v, f"{where}/{i}")
        walk(doc, "")
    hpath = root / HISTORY
    if hpath.is_file():
        h = json.loads(hpath.read_text())
        years, types = h["years"], list(h["types"])
        for i, y in enumerate(years):
            rec = h["files"][str(y)]
            f = root / rec["county"]
            if not f.is_file() or hashlib.sha256(f.read_bytes()).hexdigest() != rec["county_sha256"]:
                continue  # inputs not present here (a clean checkout): the committed SHA-256 stands
            rows = {}
            for line in f.read_text(encoding="latin-1").splitlines():
                c = [x.strip() for x in line.split(",")]
                if len(c) >= 17 and c[0].isdigit() and c[1].zfill(2) == "42":
                    u = [int(c[k]) for k in (7, 10, 13, 16)]
                    rows["42" + c[2].zfill(3)] = [u[0], u[1] + u[2], u[3]]
            for g, v in rows.items():
                got = [h["counties"].get(g, {}).get(t, [None] * len(years))[i] for t in types]
                if got != v:
                    probs.append(f"{HISTORY}: county {g} {y} differs from {rec['county']}")
                n += 3
            if [h["state"][t][i] for t in types] != [sum(v[k] for v in rows.values()) for k in range(3)]:
                probs.append(f"{HISTORY}: state {y} is not the sum of the county file")
    return probs, n


# --------------------------------------------------------------------------- live levers and accuracy (R14, Phase F, D-350)
LEVERS = "app/public/bundles/pa/levers.json"


def load_levers(root: Path) -> dict:
    """The lever file with its block shards joined (freeze-5, R4: levers_blocks/<n>.json named by block_files)."""
    path = root / LEVERS
    doc = json.loads(path.read_text())
    for f in doc.get("block_files", []):
        doc.setdefault("blocks", {}).update(json.loads((path.parent / f).read_text())["blocks"])
    return doc
COMBOS = "app/public/bundles/pa/combos.json"
COMBOS_CHECKS = "validation/combos/checks.json"
COMBOS_RESULTS = "validation/combos/results.json"  # D-432: the committed results file the bundle cites
ACCURACY = "app/public/bundles/accuracy.json"


def _walk_cites(x, where: str, out: list) -> None:
    if isinstance(x, dict) and {"run", "ptr", "q"} <= x.keys():
        out.append((where, x))
        return
    if isinstance(x, dict):
        for k, v in x.items():
            _walk_cites(v, f"{where}/{k}", out)
    elif isinstance(x, list):
        for i, v in enumerate(x):
            _walk_cites(v, f"{where}/{i}", out)


def combos_problems(root: Path) -> tuple[list[str], int]:
    """D-367 combined bills (app/scripts/build-combos.ts): every cite { run, ptr, q } of the bundle is an ordered P10/P50/P90
    integer triple; each bill alone equals the PA answer bundle under each economy and SB 1346's clock line equals its
    separate line; the four runs carry the lever grid's official run IDs and the published model hash; the committed
    check record (validation/combos/checks.json) shows the dump left every run byte-identical, paired draws, null
    recovery, combined <= sum and the interaction identity, and holds the same figures as the bundle. Every cite of the
    combinations is checked against the committed results file (validation/combos/results.json, its SHA-256, size and
    model code as the bundle records them; D-432), and each bill's against its run file where present
    (GLASSBOX_COMBO_OUTPUTS, else <root>/outputs).
    Returns (problems, numbers checked)."""
    import hashlib
    import itertools
    import os
    path = root / COMBOS
    if not path.is_file():
        return [], 0
    doc = json.loads(path.read_text())
    rec = json.loads((root / COMBOS_CHECKS).read_text())
    pa = json.loads((root / "app/public/bundles/pa/answers.json").read_text())
    lev = load_levers(root)
    probs: list[str] = []
    n = 0
    if doc.get("model_code_sha256") != pa["runs"]["current"]["model_code_sha256"]:
        probs.append(f"{COMBOS}: model code hash differs from the published runs'")
    for k, r in doc["runs"].items():
        if lev["runs"].get(r["lever_official_run"], {}).get("run_id") != r["run_id"]:
            probs.append(f"{COMBOS}: run {k} is not the lever grid's {r['lever_official_run']}")
    bills = ["hb2186", "sb1346", "hb2185", "hb2155"]
    want_ids = {"+".join(c) for m in range(2, 5) for c in itertools.combinations(bills, m)}
    if {c["id"] for c in doc["combos"]} != want_ids or len(doc["combos"]) != 11:
        probs.append(f"{COMBOS}: not the eleven combinations of two or more bills")
    ch = {c["id"]: c for c in pa["choices"]}
    clock = next(line for line in ch["sb1346"]["separate_lines"] if line["id"] == "approval_clock")["five_year"]
    tri = lambda o: [o["p10"], o["p50"], o["p90"]]  # noqa: E731
    cites: list = []
    _walk_cites(doc["combos"], "/combos", cites)
    for where, c in cites:
        t = c["q"]
        if not (isinstance(t, list) and len(t) == 3 and all(isinstance(v, int) for v in t) and t[0] <= t[1] <= t[2]) or (c["run"] != "combos" and c["run"] not in doc["runs"]):
            probs.append(f"{COMBOS}: {where}: not an ordered P10/P50/P90 triple of a recorded run")
            continue
        n += 3
    recs = {r["id"]: r for r in rec["combinations"]}
    for cb in doc["combos"]:
        for e, ec in cb["economies"].items():
            for b, c in ec["alone"].items():
                if c["q"] != tri(ch[b]["conditions"][e]["five_year"]):
                    probs.append(f"{COMBOS}: {cb['id']} {e}: {b} alone differs from the answer bundle")
            if "clock" in ec and ec["clock"]["q"] != tri(clock):
                probs.append(f"{COMBOS}: {cb['id']} {e}: clock line differs from SB 1346's separate line")
            r = recs.get(cb["id"], {}).get(e, {})
            if [ec["combined"]["q"], ec["interaction"]["q"]] != [tri(r.get("combined", {"p10": None, "p50": None, "p90": None})), tri(r.get("interaction", {"p10": None, "p50": None, "p90": None}))]:
                probs.append(f"{COMBOS}: {cb['id']} {e}: figures differ from {COMBOS_CHECKS}")
        for e in ("typical", "expansion", "downturn"):
            k = recs.get(cb["id"], {}).get(f"checks_{e}") or {}
            if not (k.get("combined_not_above_sum_max", 1) <= 1e-9 and k.get("interaction_identity_max_abs", 1) <= 1e-6):
                probs.append(f"{COMBOS}: {cb['id']} {e}: combined above the sum or interaction identity off")
        if cb["shared_lots"] and not (recs[cb["id"]]["checks_typical"].get("overlap_lots_state_median", 0) > 0):
            probs.append(f"{COMBOS}: {cb['id']}: shared lots without named overlapping lots")
    if not all(v["identical"] and v["run_id"] == v["official_run_id"] and v.get("equals_lever_grid_file") and v.get("sha256") == lev["runs"][doc["runs"][k]["lever_official_run"]]["sha256"]
               for k, v in rec["flag_off_identical"].items()):
        probs.append(f"{COMBOS_CHECKS}: a run with the ledger dump differs from the run without it, or from the lever grid's stored run file")
    nest = rec.get("adu_reach_nesting") or {}
    if not (nest.get("flags_differ_only_by_reach_and_clock") and nest.get("reach_max_excess", 1) <= 0 and nest.get("adu_max_excess", 1) <= 1e-9):
        probs.append(f"{COMBOS_CHECKS}: HB 2186's modelled reach is not shown to hold SB 1346's")
    if any(v != 0 for v in rec["paired_draws_max_abs_difference"].values()):
        probs.append(f"{COMBOS_CHECKS}: runs not paired")
    if any(v > 1e-9 for r in rec["null_recovery_max_relative_difference"].values() for v in r.values()):
        probs.append(f"{COMBOS_CHECKS}: null recovery fails")
    if any(v["combined"] != v["published"] or v["interaction_max_abs"] != 0 for v in rec["single_bill_combinations"].values()):
        probs.append(f"{COMBOS_CHECKS}: a combination of one bill differs from its published run")
    if rec.get("results_sha256") != doc["results"]["sha256"]:
        probs.append(f"{COMBOS}: results SHA-256 differs from {COMBOS_CHECKS}")
    # D-432: against the committed results file (always present), then the run files, where present
    loaded: dict = {}
    res = doc.get("results") or {}
    res_f = root / str(res.get("path", ""))
    if res.get("path") != COMBOS_RESULTS or not res_f.is_file():
        probs.append(f"{COMBOS}: results must cite the committed {COMBOS_RESULTS} (found {res.get('path')!r})")
    else:
        raw = res_f.read_bytes()
        rdoc = json.loads(raw)
        if hashlib.sha256(raw).hexdigest() != res.get("sha256") or len(raw) != res.get("bytes"):
            probs.append(f"{COMBOS}: {COMBOS_RESULTS} SHA-256 or size differs from the bundle's record")
        elif not (rdoc.get("model_code_sha256") == res.get("model_code_sha256") == doc.get("model_code_sha256")):
            probs.append(f"{COMBOS_RESULTS}: model code differs from the bundle's")
        else:
            loaded["combos"] = rdoc
    if "combos" in loaded and not any(c["run"] == "combos" for _w, c in cites):
        probs.append(f"{COMBOS}: no figure cites {COMBOS_RESULTS}")
    outputs = Path(os.environ.get("GLASSBOX_COMBO_OUTPUTS") or (root / "outputs"))
    for k, r in doc["runs"].items():
        f = outputs / "combos" / "runs" / k / "run_42.json"
        if f.is_file():
            raw = f.read_bytes()
            if hashlib.sha256(raw).hexdigest() != r["sha256"]:
                probs.append(f"{COMBOS}: run {k} SHA-256 differs in {outputs}")
            else:
                loaded[k] = json.loads(raw)
    for where, c in cites:
        d = loaded.get(c["run"])
        if d is None:
            continue
        try:
            v = pointer_get(d, c["ptr"])
        except (KeyError, IndexError):
            v = None
        if not isinstance(v, dict) or tri(v) != c["q"]:
            probs.append(f"{COMBOS}: {where}: differs from {c['run']} at {c['ptr']}")
    return probs, n


def levers_problems(root: Path) -> tuple[list[str], int]:
    """The live-lever extract (app/scripts/build-levers.ts): every cite { run, ptr, q } holds ordered P10 <= P50 <= P90
    integer triples of a recorded lever run with the published runs' model hash; each official run reproduces the
    published figures (every cite at a pointer workspace.json also cites for that published run is equal, and its state
    five-year figures equal the PA answer bundle's); the held-out error of the straight-line estimate is recomputed from
    the cites. Where the run files are present (GLASSBOX_LEVER_OUTPUTS, else <root>/outputs), each file's SHA-256 and
    every cite are checked against them. Returns (problems, numbers checked)."""
    import hashlib
    import os
    path = root / LEVERS
    if not path.is_file():
        return [], 0
    doc = load_levers(root)
    probs: list[str] = []
    n = 0
    pa = json.loads((root / "app/public/bundles/pa/answers.json").read_text())
    if doc.get("model_code_sha256") != pa["runs"]["current"]["model_code_sha256"]:
        probs.append(f"{LEVERS}: model code hash differs from the published runs'")
    runs = doc["runs"]
    cites: list = []
    _walk_cites(doc["blocks"], "/blocks", cites)

    def ok(t) -> bool:
        return isinstance(t, list) and len(t) == 3 and all(isinstance(v, int) for v in t) and t[0] <= t[1] <= t[2]

    for where, c in cites:
        series = c["q"] if c["q"] and isinstance(c["q"][0], list) else [c["q"]]
        if c["run"] not in runs or not all(ok(t) for t in series) or not where.startswith(f"/blocks/{c['run']}/"):
            probs.append(f"{LEVERS}: {where}: not ordered P10/P50/P90 triples of its own recorded run")
            continue
        n += 3 * len(series)
    # official runs reproduce the published runs
    ws = json.loads((root / "app/public/bundles/pa/workspace.json").read_text())
    wcites: list = []
    _walk_cites({k: v for k, v in ws.items() if k != "runs"}, "", wcites)
    published = {"official_current": "current", "official_hb2186": "hb2186", "official_sb1346": "sb1346", "official_hb2185": "hb2185"}
    for oid, key in published.items():
        mine = {c["ptr"]: c["q"] for w, c in cites if c["run"] == oid}
        compared = 0
        for _, c in wcites:
            if c["run"] == key and c["ptr"] in mine:
                compared += 1
                if mine[c["ptr"]] != c["q"]:
                    probs.append(f"{LEVERS}: {oid} {c['ptr']} differs from the published run {key}")
        if not compared:
            probs.append(f"{LEVERS}: {oid}: nothing compared with the published run {key}")
    for ch in pa["choices"]:
        oid = "official_current" if ch["run"] == "current" else f"official_{ch['run']}"
        b = doc["blocks"].get(oid, {}).get(ch["scenario"])
        if not b:
            continue
        for e, cond in ch["conditions"].items():
            got = (b["state"]["added_five_year"].get(e) or {}).get("q")
            want = [cond["five_year"]["p10"], cond["five_year"]["p50"], cond["five_year"]["p90"]]
            if got != want:
                probs.append(f"{LEVERS}: {oid} {ch['scenario']} {e} differs from the answer bundle's {ch['id']}")
    # the straight-line estimate's held-out error, recomputed
    for lever, e in doc.get("emulator", {}).items():
        mx = [0.0, 0.0, 0.0]
        for c in e["checks"]:
            a, b = c["between"]
            va, vb = runs[a]["settings"][lever], runs[b]["settings"][lever]
            t = 0 if vb == va else (c["value"] - va) / (vb - va)
            A, B, H = (doc["blocks"][r][c["scenario"]] for r in (a, b, c["run"]))
            qa, qb, qh = (x["state"]["added_five_year"]["typical"]["q"] for x in (A, B, H))
            est = [qa[i] + (qb[i] - qa[i]) * t for i in range(3)]
            if qh != c["full_state"] or any(abs(est[i] - c["estimate_state"][i]) > 0.051 for i in range(3)):
                probs.append(f"{LEVERS}: emulator {lever} {c['run']} {c['scenario']}: estimate or full run differs from the cites")
            rel = [0 if qh[i] == 0 else (est[i] - qh[i]) / qh[i] for i in range(3)]
            if any(abs(rel[i] - c["rel_error_state"][i]) > 1e-4 for i in range(3)):
                probs.append(f"{LEVERS}: emulator {lever} {c['run']}: relative error differs")
            ab = sorted(abs((A["counties"][g]["q"][1] + (B["counties"][g]["q"][1] - A["counties"][g]["q"][1]) * t) - H["counties"][g]["q"][1]) for g in H["counties"])
            if abs(ab[(len(ab) - 1) // 2] - c["county_p50_median_abs_error"]) > 0.051 or abs(ab[-1] - c["county_p50_max_abs_error"]) > 0.051:
                probs.append(f"{LEVERS}: emulator {lever} {c['run']}: county error differs")
            mx = [max(mx[i], abs(c["rel_error_state"][i])) for i in range(3)]
            n += 3
        if any(abs(mx[i] - e["max_abs_rel_error_state"][i]) > 1e-9 for i in range(3)):
            probs.append(f"{LEVERS}: emulator {lever}: largest error differs from its checks")
    # against the run files, where present
    outputs = Path(os.environ.get("GLASSBOX_LEVER_OUTPUTS") or (root / "outputs"))
    loaded: dict = {}
    for rid, rec in runs.items():
        f = outputs / rec["path"]
        if not f.is_file():
            if os.environ.get("GLASSBOX_LEVER_OUTPUTS"):
                probs.append(f"{LEVERS}: run {rid} missing from {outputs}")
            continue
        raw = f.read_bytes()
        if hashlib.sha256(raw).hexdigest() != rec["sha256"]:
            probs.append(f"{LEVERS}: run {rid} SHA-256 differs in {outputs}")
            continue
        loaded[rid] = json.loads(raw)
    for where, c in cites:
        d = loaded.get(c["run"])
        if d is None:
            continue
        try:
            v = pointer_get(d, c["ptr"])
        except (KeyError, IndexError):
            probs.append(f"{LEVERS}: {where}: pointer {c['ptr']} not in run {c['run']}")
            continue
        vv = v if isinstance(v, list) else [v]
        series = c["q"] if c["q"] and isinstance(c["q"][0], list) else [c["q"]]
        if [[x["p10"], x["p50"], x["p90"]] for x in vv] != series:
            probs.append(f"{LEVERS}: {where} differs from run {c['run']} at {c['ptr']}")
    return probs, n


def plain_range(x):
    """Range words (Paul's ruling, 2026-12-11; app/lib/knownFacts.ts plainRange): stored text copied from a record says
    "range" where the record says "80% range". Applied to every string, recursively; numbers and flags are untouched."""
    if isinstance(x, str):
        x = re.sub(r"\b([Aa])n 80 ?(?:%|percent) (ranges?)\b", r"\1 \2", x)
        return re.sub(r"\b80 ?(?:%|percent) (ranges?)\b", r"\1", x)
    if isinstance(x, list):
        return [plain_range(v) for v in x]
    if isinstance(x, dict):
        return {k: plain_range(v) for k, v in x.items()}
    return x


def accuracy_problems(root: Path) -> tuple[list[str], int]:
    """The accuracy extract (app/scripts/build-accuracy.ts): the calibration card must have the recorded SHA-256 and
    every copied field must equal the card at the item's pointer (text in the range words, plain_range). Returns (problems, numbers checked)."""
    import hashlib
    path = root / ACCURACY
    if not path.is_file():
        return [], 0
    doc = json.loads(path.read_text())
    sp = root / doc["source"]["path"]
    if not sp.is_file() or hashlib.sha256(sp.read_bytes()).hexdigest() != doc["source"]["sha256"]:
        return [f"{ACCURACY}: source {doc['source']['path']} missing or changed"], 0
    card = json.loads(sp.read_text())
    probs: list[str] = []
    n = 0

    def count(x) -> int:
        if isinstance(x, bool) or x is None:
            return 0
        if isinstance(x, (int, float)):
            return 1
        if isinstance(x, dict):
            return sum(count(v) for v in x.values())
        if isinstance(x, list):
            return sum(count(v) for v in x)
        return 0

    for it in doc["items"]:
        try:
            s = pointer_get(card, it["ptr"])
        except (KeyError, IndexError):
            probs.append(f"{ACCURACY}: {it['id']}: pointer {it['ptr']} not in the card")
            continue
        for k, v in it["value"].items():
            if plain_range(s.get(k)) != v:
                probs.append(f"{ACCURACY}: {it['id']} {k} differs from the card")
        n += count(it["value"])
    return probs, n


# --------------------------------------------------------------------------- display figures (R14 extension, D-360)
DISPLAY_FIGURES = "app/public/bundles/display_figures.json"
DISPLAY_FIGURE_SOURCES = ("validation/revision1/sensitivity.json", "validation/experiments/e074/rerun/run_42.json",  # D-431: E-074 rerun
                          "validation/experiments/e074/rerun/run_33.json", "validation/accuracy/e188_result.json",
                          # D-480: the measured hit rate of the ranges by level (humming criterion 1; E-189 this year)
                          "validation/humming.json", "validation/accuracy/e189_result.json",
                          "docs/generated/runs/pa.json")  # D-480: the fee benchmark's implied response, as published


def display_figures_problems(root: Path) -> tuple[list[str], int]:
    """The figures shown beside ranges that no other bundle carries (app/scripts/build-display-figures.ts, D-360): each
    source must be a listed committed record with the recorded SHA-256, and each figure's text must show the value at its
    pointer under its rule. Returns (problems, numbers checked)."""
    import hashlib
    path = root / DISPLAY_FIGURES
    if not path.is_file():
        return [], 0
    doc = json.loads(path.read_text())
    probs: list[str] = []
    docs: dict = {}
    for key, src in (doc.get("sources") or {}).items():
        rel = src.get("path", "")
        f = root / rel
        if rel not in DISPLAY_FIGURE_SOURCES or not f.is_file():
            probs.append(f"{DISPLAY_FIGURES}: source {key} ({rel!r}) is not a listed committed record")
            continue
        raw = f.read_bytes()
        if hashlib.sha256(raw).hexdigest() != src.get("sha256"):
            probs.append(f"{DISPLAY_FIGURES}: source {rel} SHA-256 differs (rebuild with node app/scripts/build-display-figures.ts)")
            continue
        docs[key] = json.loads(raw)
    n = 0
    for fid, fig in (doc.get("figures") or {}).items():
        src = docs.get(fig.get("src"))
        if src is None:
            probs.append(f"{DISPLAY_FIGURES}: {fid} cites an unchecked source {fig.get('src')!r}")
            continue
        try:
            v = pointer_get(src, fig["ptr"])
        except (KeyError, IndexError):
            probs.append(f"{DISPLAY_FIGURES}: {fid}: pointer {fig['ptr']} not found")
            continue
        err = check_rule(fig.get("rule", ""), fig.get("text", ""), v, pointer=fig["ptr"], dp=int(fig.get("dp", 0)))
        if not err and "value" in fig and fig["value"] != v:
            err = f"value {fig['value']!r} is not the source's {v!r}"
        if err:
            probs.append(f"{DISPLAY_FIGURES}: {fid}: {err}")
        n += 1
    return probs, n


# --------------------------------------------------------------------------- test record (R14 extension, D-427)
SCORECARD = "app/public/bundles/scorecard.json"
ROOT_DIR = Path(__file__).resolve().parent.parent  # the repository, for the Rules Gate config when a test tree has none
# never a source or a listed file of the test record (sealed or locked; see the lane rules and the sealed guards)
SCORECARD_SEALED = ("validation/retrocasts", "validation/locked_test_set.json", "validation/sealed_county_years.json",
                    "validation/fresh_adu", "validation/final_accuracy.json", "data/")
_SC_MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
              "November", "December")


def _copy_patterns(root: Path) -> list:
    """The Rules Gate's R19 banned-copy patterns, read from tools/rules/config.yaml as tools/rules_check.py reads them
    (banned_copy_patterns case-insensitive, banned_copy_case_sensitive as written): one list for both checks."""
    import yaml
    cfg = yaml.safe_load((root / "tools/rules/config.yaml").read_text())
    return ([re.compile(x, re.IGNORECASE) for x in cfg["banned_copy_patterns"]]
            + [re.compile(x) for x in cfg.get("banned_copy_case_sensitive", [])])


def scorecard_result(raw) -> str:
    """The result word shown for a stored verdict (app/lib/scorecard.ts resultOf)."""
    if raw is True:
        return "Pass"
    if raw is False:
        return "Fail"
    s = str(raw if raw is not None else "").strip().lower()
    if s.startswith("pass"):
        return "Pass"
    if s.startswith("fail"):
        return "Fail"
    if s.startswith("insufficient evidence") or s.startswith("too few"):
        return "Not enough evidence"
    raise ValueError(f"no result word for {raw!r}")


def scorecard_date(raw) -> str:
    """The first calendar date in a stored string, in words (app/lib/scorecard.ts dateText)."""
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", str(raw))
    if not m:
        raise ValueError(f"no date in {raw!r}")
    return f"{_SC_MONTHS[int(m.group(2)) - 1]} {int(m.group(3))}, {m.group(1)}"


def scorecard_problems(root: Path) -> tuple[list[str], int]:
    """The test record page (app/scripts/build-scorecard.ts, D-427): every source a committed validation record with the
    recorded SHA-256 and never a sealed path; every result word, figure, date and fingerprint equal to the value at its
    pointer under its rule; the copy (names, questions, takeaways, labels) free of digits, dashes, internal codes and
    banned words, so every number on the page is an anchor; every listed file present. Returns (problems, numbers)."""
    path = root / SCORECARD
    if not path.is_file():
        return [], 0
    doc = json.loads(path.read_text())
    probs: list[str] = []
    docs: dict = {}
    banned = _copy_patterns(ROOT_DIR if not (root / "tools/rules/config.yaml").is_file() else root)
    sealed = lambda rel: any(rel == s or rel.startswith(s.rstrip("/") + "/") for s in SCORECARD_SEALED)  # noqa: E731
    for key, src in (doc.get("sources") or {}).items():
        rel = src.get("path", "")
        f = root / rel
        if not rel.startswith("validation/") or sealed(rel) or not f.is_file():
            probs.append(f"{SCORECARD}: source {key} ({rel!r}) is not a committed, unsealed validation record")
            continue
        raw = f.read_bytes()
        if hashlib.sha256(raw).hexdigest() != src.get("sha256"):
            probs.append(f"{SCORECARD}: source {rel} SHA-256 differs (rebuild with node app/scripts/build-scorecard.ts)")
            continue
        docs[key] = json.loads(raw)

    def get(where: str, a: dict):
        if a.get("src") not in docs:
            probs.append(f"{SCORECARD}: {where} cites an unchecked source {a.get('src')!r}")
            return None, False
        try:
            return pointer_get(docs[a["src"]], a["ptr"]), True
        except (KeyError, IndexError):
            probs.append(f"{SCORECARD}: {where}: pointer {a['ptr']} not found")
            return None, False

    def copy_ok(where: str, text: str) -> None:
        body = re.sub(r"\{\d+\}", "", text or "")
        # the names of the range kinds ("80% range", "50% range") are labels, as everywhere in the app, not figures
        if re.search(r"\d", re.sub(r"\b(80|50)% ranges?\b", "", body)):
            probs.append(f"{SCORECARD}: {where}: copy carries a figure that is not an anchor: {text!r}")
        if re.search(r"[\u2013\u2014]", body) or re.search(r"\b[DE]-\d", body) or PLANNING.search(body) or any(rx.search(body) for rx in banned):
            probs.append(f"{SCORECARD}: {where}: dash, internal code or banned word in {text!r}")

    n = 0
    for t in doc.get("tests") or []:
        k = t.get("key", "?")
        for fld in ("name", "asked", "takeaway", "caveat", "fixed_note", "read_note"):
            if t.get(fld) is not None:
                copy_ok(f"{k} {fld}", t[fld])
        res = t.get("result")
        if t.get("status") == "scored" and not res:
            probs.append(f"{SCORECARD}: {k}: a scored test without a result")
        if t.get("status") == "waiting" and res:
            probs.append(f"{SCORECARD}: {k}: a waiting test carries a result")
        if res:
            v, ok = get(f"{k} result", res)
            if ok:
                try:
                    want = scorecard_result(v)
                except ValueError as e:
                    want = str(e)
                if v != res.get("raw") or res.get("text") != want:
                    probs.append(f"{SCORECARD}: {k}: result {res.get('text')!r} is not the record's ({v!r})")
        for fld in ("fixed", "read"):
            a = t.get(fld)
            if not a:
                if t.get("status") == "scored" and not t.get(f"{fld}_note"):
                    probs.append(f"{SCORECARD}: {k}: no {fld} date and no note")
                continue
            v, ok = get(f"{k} {fld}", a)
            if ok:
                try:
                    good = v == a.get("raw") and a.get("text") == scorecard_date(v)
                except ValueError:
                    good = False
                if not good:
                    probs.append(f"{SCORECARD}: {k}: {fld} date {a.get('text')!r} is not the record's ({v!r})")
        fp = t.get("fingerprint")
        if fp:
            v, ok = get(f"{k} fingerprint", fp)
            if ok and not (isinstance(v, str) and v == fp.get("raw") and len(fp.get("text", "")) >= 8 and v.startswith(fp["text"])):
                probs.append(f"{SCORECARD}: {k}: fingerprint {fp.get('text')!r} is not a prefix of the record's")
        for g in (t.get("figures") or []) + ([t["explain"]] if t.get("explain") else []):
            copy_ok(f"{k} figure label", g.get("label", ""))
            copy_ok(f"{k} figure template", g.get("template", ""))
            for i, part in enumerate(g.get("parts") or []):
                where = f"{k} {g.get('label')!r} part {i}"
                v, ok = get(where, part)
                if not ok:
                    continue
                rule, text = part.get("rule"), part.get("text", "")
                if rule == "year":
                    err = None if isinstance(v, int) and not isinstance(v, bool) and text == str(v) else f"text {text!r} != year {v!r}"
                elif rule == "bool":
                    err = None if isinstance(v, bool) and text == ("Yes" if v else "No") else f"text {text!r} != {v!r}"
                elif rule == "quote":
                    err = None if isinstance(v, str) and re.search(r"\d", text) and text in v else f"{text!r} is not quoted from {v!r}"
                elif rule in ("int", "pct", "dp2"):
                    err = check_rule(rule, text, v, pointer=part["ptr"], dp=int(part.get("dp", 0)))
                else:
                    err = f"unknown rule {rule!r}"
                if err:
                    probs.append(f"{SCORECARD}: {where}: {err}")
                n += 1
        for fl in t.get("files") or []:
            rel = fl.get("path", "")
            if sealed(rel) or not (root / rel).is_file():
                probs.append(f"{SCORECARD}: {k}: listed file {rel!r} is missing or sealed")
    fc = doc.get("fresh_cases")
    if fc:
        copy_ok("fresh_cases", fc.get("text", ""))
        for key in fc.get("keys") or []:
            t = next((x for x in doc.get("tests") or [] if x.get("key") == key), None)
            if not t or not t.get("result") or t["result"].get("text") != fc.get("result"):
                probs.append(f"{SCORECARD}: fresh_cases: {key} does not carry the stated result {fc.get('result')!r}")
    return probs, n


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=str(Path(__file__).resolve().parent.parent))
    args = ap.parse_args()
    problems, stats = check_tree(Path(args.root))
    for p in problems:
        print(p)
    print(f"brief_check: {stats['numbers']} anchored numbers in {stats['files']} files, {stats['pdfs']} PDFs; "
          f"{len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
