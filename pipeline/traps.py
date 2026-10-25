"""Trap catalog checks (GENERATORS-SPEC Parts 4 and 5; Agent C; D-291).

What:   Deterministic detection checks for the 21 traps in knowledge/traps/catalog.json, in two modes.
        Study mode: check_study(run, text, context) reads a production run file, the generated study's text and
        the generator's context record (the facts the generator already holds: figures and how they are shown,
        package totals, validation cases, borrowed rates, input vintages and so on; the keys are listed in the
        catalog's `study_context` block). Each trap gets "applies", "not_applicable" or "cannot_assess"; a missing
        input gives "cannot_assess", which counts as "applies" (fail closed). trap_check() passes only when every
        trap that applies, or cannot be assessed, has a paragraph in the study's threats-to-validity section.
        Claim mode: check_claim(text) reads a user's claim. Each trap's signals are the patterns in the catalog;
        two or more independent signals give "applies", one gives "may_apply", none gives "not_detected" (D-291).
        A clearing pattern (the claim already addresses the trap) gives "not_detected". Traps about validation
        practice that text alone cannot show also carry a fixed question for critique mode.
Why:    The economic study's threats section and critique mode must run with no AI service (GENERATORS-SPEC AI policy).
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parent.parent
CATALOG = ROOT / "knowledge" / "traps" / "catalog.json"

APPLIES, NOT_APPLICABLE, CANNOT = "applies", "not_applicable", "cannot_assess"
MAY, NOT_DETECTED = "may_apply", "not_detected"

BUILD_VERBS = re.compile(r"\b(build|builds|built|create|creates|created|creating|produce|produces|produced|add|adds|added|deliver|delivers|delivered|construct|constructed)\b", re.I)
PRICE_DIRECTION = re.compile(r"\b(rents?|prices?|afford\w*|housing costs?)\b.{0,80}\b(lower|lowers|lowered|reduce\w*|fall\w*|fell|drop\w*|cut|cuts|cheaper|ease\w*)\b"
                             r"|\b(lower|lowers|lowered|reduce\w*|cut|cuts|cheaper)\b.{0,40}\b(rents?|prices?|housing costs?)\b", re.I)
PRICE_HEDGE = re.compile(r"\b(elasticit\w*|not a measured effect|not measured|published estimates?|implied by)\b", re.I)


def load_catalog(path: Path = CATALOG) -> dict:
    return json.loads(Path(path).read_text())


class Missing(Exception):
    """A study input the check needs is absent: the outcome is cannot_assess."""


def _need(d: dict, key: str):
    """d[key], or Missing when it is absent, None, or an empty list or record (an empty input is not evidence)."""
    if not isinstance(d, dict) or key not in d or d[key] is None or d[key] in ([], {}, ""):
        raise Missing(key)
    return d[key]


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text or "") if s.strip()]


# ---------------------------------------------------------------- study checks (one function per check id)

def s_t01(run, text, ctx):
    figs = _need(ctx, "figures")
    unlocked = [f for f in figs if f.get("kind") == "unlocked"]
    if not unlocked:
        return NOT_APPLICABLE
    if any(BUILD_VERBS.search(f.get("sentence", "")) for f in unlocked):
        return APPLIES
    for sec in {f.get("section") for f in unlocked}:
        if not any(f.get("kind") == "likely_built" and f.get("section") == sec and {"p10", "p90"} <= set(f.get("shown", []))
                   for f in figs):
            return APPLIES
    return NOT_APPLICABLE


def s_t02(run, text, ctx):
    subs = _need(ctx, "substitution")
    return APPLIES if any(s.get("method") != "own_pre_reform" or s.get("subtracted_again") for s in subs) else NOT_APPLICABLE


def _attribution(ctx):
    return _need(_need(ctx, "effect_attribution"), "status")


def s_t03(run, text, ctx):
    return NOT_APPLICABLE if _attribution(ctx) == "attributed" else APPLIES


def s_t04(run, text, ctx):
    _need(run, "conditions")
    econ = _need(ctx, "economy")
    shown = _need(econ, "scenarios_shown")
    return NOT_APPLICABLE if shown and _attribution(ctx) == "attributed" else APPLIES


def s_t05(run, text, ctx):
    t = _need(ctx, "timing")
    ramp = t.get("ramp_years")
    eff = int(str(_need(t, "effective_date"))[:4])
    first = int(_need(run, "forecast_years")[0])
    if not ramp:
        return APPLIES
    if eff > first and not t.get("lag_applied"):
        return APPLIES
    if t.get("rate_stage") == "first_year":
        return APPLIES
    return NOT_APPLICABLE


def s_t06(run, text, ctx):
    ex = _need(ctx, "extrapolation")
    for e in ex:
        if e.get("product_newly_legal") and e.get("entry_evidence") != "local":
            return APPLIES
        if (e.get("scale_ratio_to_max_observed") or 0) > 1:
            return APPLIES
    return NOT_APPLICABLE


def s_t07(run, text, ctx):
    figs = _need(ctx, "figures")
    for f in figs:
        if f.get("kind") in ("likely_built", "increment", "baseline", "package") and not {"p10", "p90"} <= set(f.get("shown", [])):
            return APPLIES
    for v in ctx.get("validation_scores") or []:
        if max(v.get("over", 0), v.get("under", 0)) > v.get("width", 0):
            return APPLIES
    return NOT_APPLICABLE


def s_t08(run, text, ctx):
    pr = _need(ctx, "private_restrictions")
    if _need(pr, "step_applied") or pr.get("bill_overrides") is True:
        return NOT_APPLICABLE
    return APPLIES


def s_t09(run, text, ctx):
    prods = _need(ctx, "products")
    for p in prods:
        if p.get("units", 0) >= 3 and not (p.get("financing_path_modeled") and p.get("code_threshold_modeled")):
            return APPLIES
    return NOT_APPLICABLE


def s_t10(run, text, ctx):
    pol = _need(ctx, "policy")
    for k in ("enacted_not_in_force", "current_law_bridge", "local_adoption_required"):
        if k not in pol:
            raise Missing(f"policy.{k}")
    if pol.get("enacted_not_in_force") and not pol.get("current_law_bridge"):
        return APPLIES
    if pol.get("local_adoption_required") and pol.get("implementation_assumed_full", True):
        return APPLIES
    return NOT_APPLICABLE


def s_t11(run, text, ctx):
    pk = _need(ctx, "package_totals")
    return APPLIES if any(p.get("combined_run_id") in (None, "") for p in pk) else NOT_APPLICABLE


def s_t12(run, text, ctx):
    tg = _need(ctx, "targets")
    keys = ("unit_match", "stage_match", "period_match", "scope_match", "classification_match", "effect_match")
    return APPLIES if any(t.get(k) is not True for t in tg for k in keys) else NOT_APPLICABLE


def s_t13(run, text, ctx):
    br = _need(ctx, "borrowed_rates")
    keys = ("reference_absorption_divided", "project_size_matches", "base_matches")
    return APPLIES if any(b.get(k) is not True for b in br for k in keys) else NOT_APPLICABLE


def s_t14(run, text, ctx):
    iv = _need(ctx, "inputs_vintage")
    return APPLIES if any(v.get("all_inputs_published_before_origin") is not True for v in iv) else NOT_APPLICABLE


def s_t15(run, text, ctx):
    os_ = _need(ctx, "outcome_sources")
    return APPLIES if any(o.get("outcome_source") in (o.get("input_sources") or []) for o in os_) else NOT_APPLICABLE


def s_t16(run, text, ctx):
    vc = _need(ctx, "validation_cases")
    return APPLIES if any(c.get("role") == "tuning" and c.get("presented_as") == "test" for c in vc) else NOT_APPLICABLE


def s_t17(run, text, ctx):
    pf = _need(ctx, "pro_forma")
    if _need(pf, "return_basis") != _need(pf, "hurdle_basis") or _need(pf, "revenue_source") != "new_unit":
        return APPLIES
    return NOT_APPLICABLE


def s_t18(run, text, ctx):
    al = _need(ctx, "allocation")
    if _need(al, "level") in ("state", "county"):
        return NOT_APPLICABLE
    return NOT_APPLICABLE if _need(al, "method") == "construction_location" else APPLIES


def s_t19(run, text, ctx):
    lg = _need(ctx, "ledgers")
    return NOT_APPLICABLE if lg.get("conversions_separate") and lg.get("demolitions_separate") else APPLIES


def s_t20(run, text, ctx):
    if not text:
        raise Missing("text")
    hits = [s for s in _sentences(text) if PRICE_DIRECTION.search(s)]
    if not hits:
        return NOT_APPLICABLE
    if "rent_price_effects" not in (run or {}):
        return APPLIES
    return NOT_APPLICABLE if all(PRICE_HEDGE.search(s) for s in hits) else APPLIES


def s_t21(run, text, ctx):
    stack = _need(ctx, "eligible_lot_stack")
    if _need(stack, "eligibility_rule") == "all_detached":
        return APPLIES
    limits = set(stack.get("law_reach_limits") or [])
    return APPLIES if not limits <= set(stack.get("steps_applied") or []) else NOT_APPLICABLE


STUDY_CHECKS: dict[str, Callable] = {f"S-T{i:02d}": globals()[f"s_t{i:02d}"] for i in range(1, 22)}


def check_study(run: dict | None, text: str, context: dict | None, catalog: dict | None = None) -> dict[str, str]:
    """Outcome per trap id for a generated study."""
    catalog = catalog or load_catalog()
    out = {}
    for trap in catalog["traps"]:
        cid = trap["detection"]["study"]["check_id"]
        try:
            out[trap["id"]] = STUDY_CHECKS[cid](run or {}, text, context or {})
        except (Missing, ValueError, TypeError, IndexError, KeyError, AttributeError):  # malformed input fails closed
            out[trap["id"]] = CANNOT
    return out


def trap_check(outcomes: dict[str, str], addressed: set[str]) -> tuple[bool, list[str]]:
    """Part 5 trap check: every trap that applies or cannot be assessed needs its threats paragraph."""
    unaddressed = sorted(t for t, o in outcomes.items() if o in (APPLIES, CANNOT) and t not in addressed)
    return (not unaddressed, unaddressed)


# ---------------------------------------------------------------- claim checks (data-driven from the catalog)

def _expand(pattern: str, shared: dict[str, str]) -> str:
    return re.sub(r"@([a-z_]+)", lambda m: shared[m.group(1)], pattern)


def claim_outcome(spec: dict, text: str, shared: dict[str, str]) -> dict:
    """{'outcome', 'signals'} for one trap's claim check."""
    f = re.I | re.S
    if any(not re.search(_expand(p, shared), text, f) for p in spec.get("requires", [])):
        return {"outcome": NOT_DETECTED, "signals": []}
    for p, n in spec.get("requires_distinct", {}).items():  # at least n different matches (plural folded)
        found = {re.sub(r"s$", "", m.group(0).lower()) for m in re.finditer(_expand(p, shared), text, f)}
        if len(found) < n:
            return {"outcome": NOT_DETECTED, "signals": []}
    if any(re.search(_expand(p, shared), text, f) for p in spec.get("clearers", [])):
        return {"outcome": NOT_DETECTED, "signals": [], "cleared": True}
    hit = [name for name, p in spec.get("signals", {}).items() if re.search(_expand(p, shared), text, f)]
    n = len(hit)
    return {"outcome": APPLIES if n >= 2 else MAY if n == 1 else NOT_DETECTED, "signals": hit}


def check_claim(text: str, catalog: dict | None = None) -> dict[str, dict]:
    """Outcome, signals found and (where the trap has one) the critique question, per trap id."""
    catalog = catalog or load_catalog()
    shared = catalog["shared_patterns"]
    out = {}
    for trap in catalog["traps"]:
        spec = trap["detection"]["claim"]
        r = claim_outcome(spec, text or "", shared)
        if spec.get("question"):
            r["question"] = spec["question"]
        out[trap["id"]] = r
    return out
