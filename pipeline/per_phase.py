"""Per-phase readings of a gating metric, and the G-A flag (D-338; docs/TEST-GUARDS.md, guard G-A).

What:   per_phase_report() takes one gating metric's per-row differences (candidate minus benchmark, in the direction
        the gate reads: "higher is worse" by default) with each row's origin or period and its cycle phase, and returns
        the metric pooled, by origin or period, and by phase, each against its margin. A pooled pass in which any single
        origin or phase fails beyond its margin raises the G-A flag. unaddressed_flags() lists the raised flags a result
        has not answered: every raised flag must be addressed in the result (a short written response per metric under
        result["guards"]["G-A"][<metric>]["response"]).
        phase_of() turns a registration's guards.G-A.per_phase.phases ({phase: [units]}) into {unit: phase}.
Why:    An internal review (2026-11-07): at E-188 the warning sat at one development origin (2005, a boom running into
        the bust), but only pooled readings were gated, so three in-bust origins that went the other way hid it.
Usage:  rep = per_phase_report(rows, metric="N2", margin=0.048)   rows: [{"unit": 2005, "phase": "onset", "d": 0.04}, ...]
        rep["flag"]["raised"], rep["by_unit"], rep["by_phase"], rep["pooled"]
"""

from __future__ import annotations

import statistics
from collections import OrderedDict
from typing import Iterable, Mapping

AGGREGATES = {"mean": statistics.fmean, "median": statistics.median}


def phase_of(phases: Mapping[str, Iterable]) -> dict:
    """{unit: phase} from a registration's per_phase.phases; a unit in two phases raises ValueError."""
    out: dict = {}
    for ph, units in phases.items():
        for u in units:
            if u in out:
                raise ValueError(f"{u!r} is in phases {out[u]!r} and {ph!r}")
            out[u] = ph
    return out


def _margin(margin: float | Mapping[str, float], phase: str | None) -> float:
    if isinstance(margin, Mapping):
        if phase is not None and phase in margin:
            return float(margin[phase])
        if "pooled" in margin:
            return float(margin["pooled"])
        raise KeyError(f"no margin for phase {phase!r} and no 'pooled' margin")
    return float(margin)


def per_phase_report(rows: Iterable[Mapping], *, metric: str, margin: float | Mapping[str, float],
                     worse: str = "higher", aggregate: str = "mean", pooled_pass: bool | None = None,
                     phases: Mapping | None = None) -> dict:
    """The metric pooled, by origin or period and by phase, with the G-A flag.

    rows:        each {"unit": origin or period, "d": difference, "phase": cycle phase (optional when phases is given)}.
    margin:      one number, or {phase: number, "pooled": number}; a cell fails when d is beyond it in the worse
                 direction ("higher": d > margin; "lower": d < -margin).
    pooled_pass: the gate's own pooled verdict when it uses a different statistic (a bootstrap bound, say);
                 by default the pooled aggregate is compared with the pooled margin.
    phases:      {unit: phase}, used where a row has no "phase".
    """
    if worse not in ("higher", "lower"):
        raise ValueError("worse must be 'higher' or 'lower'")
    agg = AGGREGATES[aggregate]
    by_unit: OrderedDict = OrderedDict()
    by_phase: OrderedDict = OrderedDict()
    allv: list[float] = []
    for r in rows:
        u, d = r["unit"], float(r["d"])
        ph = r.get("phase") if r.get("phase") is not None else (phases or {}).get(u)
        if ph is None:
            raise ValueError(f"row for {u!r} has no phase")
        by_unit.setdefault(u, {"phase": ph, "values": []})
        if by_unit[u]["phase"] != ph:
            raise ValueError(f"{u!r} is labelled {by_unit[u]['phase']!r} and {ph!r}")
        by_unit[u]["values"].append(d)
        by_phase.setdefault(ph, []).append(d)
        allv.append(d)
    if not allv:
        raise ValueError(f"{metric}: no rows")

    def fails(v: float, m: float) -> bool:
        return v > m if worse == "higher" else v < -m

    unit_rows = []
    for u, rec in by_unit.items():
        v, m = agg(rec["values"]), _margin(margin, rec["phase"])
        unit_rows.append({"unit": u, "phase": rec["phase"], "value": v, "n": len(rec["values"]), "margin": m,
                          "pass": not fails(v, m)})
    phase_rows = []
    for ph, vals in by_phase.items():
        v, m = agg(vals), _margin(margin, ph)
        phase_rows.append({"phase": ph, "value": v, "n": len(vals), "margin": m, "pass": not fails(v, m)})
    pv = agg(allv)
    pm = _margin(margin, None) if not isinstance(margin, Mapping) or "pooled" in margin else None
    if pm is None and pooled_pass is None:
        raise ValueError(f"{metric}: a per-phase margin map needs a 'pooled' margin or the gate's pooled_pass")
    pooled_ok = pooled_pass if pooled_pass is not None else not fails(pv, pm)
    failing = [f"{x['unit']} ({x['phase']})" for x in unit_rows if not x["pass"]] + \
              [f"phase {x['phase']}" for x in phase_rows if not x["pass"]]
    raised = bool(pooled_ok) and bool(failing)
    return {"metric": metric, "worse": worse, "aggregate": aggregate,
            "pooled": {"value": pv, "n": len(allv), "margin": pm, "pass": bool(pooled_ok)},
            "by_unit": unit_rows, "by_phase": phase_rows,
            "flag": {"guard": "G-A", "raised": raised, "failing": failing if raised else [],
                     "rule": "a pooled pass with any origin, period or phase beyond its margin; address it in the result"}}


def unaddressed_flags(reports: Iterable[Mapping], result: Mapping) -> list[str]:
    """Metrics whose G-A flag is raised but the result gives no written response under guards.G-A.<metric>.response."""
    ga = ((result.get("guards") or {}).get("G-A") or {}) if isinstance(result, Mapping) else {}
    out = []
    for rep in reports:
        if rep["flag"]["raised"]:
            resp = (ga.get(rep["metric"]) or {}).get("response") if isinstance(ga.get(rep["metric"]), Mapping) else None
            if not (isinstance(resp, str) and resp.strip()):
                out.append(rep["metric"])
    return out
