"""Evidence base for the key parameters (W1, D-106): meta-analysis and the "literature vs Glassbox" tables.

What:   Reads every validation/evidence/k*.json (the included and excluded studies for one key parameter group,
        collected under the protocol registered in validation/evidence/protocol.json before any search), combines
        the included estimates of each comparable group, compares the result with the Glassbox range, writes the
        computed `result` and `comparison` back into the file, and renders the tables in docs/EVIDENCE-BASE.md
        between the GENERATED markers.
Why:    Every key range must be traceable to the whole credible literature, not a few studies picked along the way;
        a range that sits outside or inside the literature must be either changed by an experiment or justified in
        DECISIONS (D-106).
Method: DerSimonian-Laird random-effects pooling (DerSimonian & Laird 1986) where at least three estimates share
        quantity and units and each has a standard error (reported, or recovered from a 95% CI or a t statistic):
        Q = sum w(y - y_FE)^2, tau^2 = max(0, (Q - (k - 1)) / (sum w - sum w^2 / sum w)), weights 1/(v + tau^2);
        95% CI with the normal quantile; 95% prediction interval mu +/- t_{k-2} sqrt(tau^2 + SE^2) (Higgins,
        Thompson & Spiegelhalter 2009); I^2 = max(0, (Q - (k - 1)) / Q). On the log scale when the group says so
        (ratios, elasticities that are positive by construction), back-transformed for display. Otherwise a range
        synthesis: n, min, quartiles, median, max of the included estimates, with the reason pooling is not valid.
        Pure Python (no numpy): the t quantile comes from the regularized incomplete beta function by bisection.
Compare: protocol rule. A Glassbox range DEVIATES if (a) its central value is outside the 95% prediction interval
        (pooled) or the min-max of included estimates (range), (b) it excludes the pooled estimate or the median, or
        (c) it is narrower than the pooled 95% CI or the interquartile range of the estimates.
Usage:  uv run python -m pipeline.evidence          # recompute and render
        uv run python -m pipeline.evidence --check  # fail if any stored result or the rendered doc is stale
"""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
EVIDENCE_DIR = ROOT / "validation/evidence"
DOC = ROOT / "docs/EVIDENCE-BASE.md"
BEGIN = "<!-- GENERATED:evidence-tables BEGIN (python -m pipeline.evidence) -->"
END = "<!-- GENERATED:evidence-tables END -->"
Z975 = 1.959963984540054


# ----------------------------------------------------------------------------------------------- distributions


def norm_cdf(x: float) -> float:
    return 0.5 * math.erfc(-x / math.sqrt(2.0))


def norm_pdf(x: float) -> float:
    return math.exp(-0.5 * x * x) / math.sqrt(2.0 * math.pi)


def norm_ppf(p: float) -> float:
    """Inverse standard normal CDF by bisection on erfc (|error| < 1e-12; speed is not a concern here)."""
    if not 0.0 < p < 1.0:
        raise ValueError("p must be in (0, 1)")
    lo, hi = -40.0, 40.0
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if norm_cdf(mid) < p:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def _betacf(a: float, b: float, x: float) -> float:
    """Continued fraction for the incomplete beta function (modified Lentz)."""
    tiny = 1e-300
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c, d = 1.0, 1.0 - qab * x / qap
    d = 1.0 / (d if abs(d) > tiny else tiny)
    h = d
    for m in range(1, 400):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > tiny else tiny)
        c = 1.0 + aa / c
        c = c if abs(c) > tiny else tiny
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > tiny else tiny)
        c = 1.0 + aa / c
        c = c if abs(c) > tiny else tiny
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-15:
            break
    return h


def betainc(a: float, b: float, x: float) -> float:
    """Regularized incomplete beta I_x(a, b)."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    lbeta = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1.0 - x)
    if x < (a + 1.0) / (a + b + 2.0):
        return math.exp(lbeta) * _betacf(a, b, x) / a
    return 1.0 - math.exp(lbeta) * _betacf(b, a, 1.0 - x) / b


def t_cdf(t: float, df: float) -> float:
    x = df / (df + t * t)
    tail = 0.5 * betainc(df / 2.0, 0.5, x)
    return 1.0 - tail if t >= 0 else tail


def t_ppf(p: float, df: float) -> float:
    lo, hi = -1e4, 1e4
    for _ in range(300):
        mid = 0.5 * (lo + hi)
        if t_cdf(mid, df) < p:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


# ----------------------------------------------------------------------------------------------- pooling


def study_se(s: dict, scale: str) -> float | None:
    """Standard error on the pooling scale: reported SE, else from a 95% CI, else from a t statistic."""
    est = s["estimate"]
    if scale == "log":
        if est <= 0:
            return None
        if s.get("ci_low") is not None and s.get("ci_high") is not None and s["ci_low"] > 0:
            return (math.log(s["ci_high"]) - math.log(s["ci_low"])) / (2 * Z975)
        if s.get("se") is not None:
            return s["se"] / est  # delta method
        if s.get("t_stat"):
            return abs(1.0 / s["t_stat"])
        return None
    if s.get("se") is not None:
        return float(s["se"])
    if s.get("ci_low") is not None and s.get("ci_high") is not None:
        return (s["ci_high"] - s["ci_low"]) / (2 * Z975)
    if s.get("t_stat"):
        return abs(est / s["t_stat"])
    return None


def dl_pool(ys: list[float], ses: list[float]) -> dict:
    """DerSimonian-Laird random-effects pool on the given scale."""
    k = len(ys)
    if k < 2 or any(se is None or se <= 0 for se in ses):
        raise ValueError("pooling needs at least two estimates, each with a positive SE")
    w = [1.0 / se**2 for se in ses]
    sw = sum(w)
    y_fe = sum(wi * yi for wi, yi in zip(w, ys)) / sw
    q = sum(wi * (yi - y_fe) ** 2 for wi, yi in zip(w, ys))
    df = k - 1
    c = sw - sum(wi * wi for wi in w) / sw
    tau2 = max(0.0, (q - df) / c) if c > 0 else 0.0
    ws = [1.0 / (se**2 + tau2) for se in ses]
    mu = sum(wi * yi for wi, yi in zip(ws, ys)) / sum(ws)
    se_mu = math.sqrt(1.0 / sum(ws))
    out = {
        "k": k, "mu": mu, "se": se_mu, "ci_low": mu - Z975 * se_mu, "ci_high": mu + Z975 * se_mu,
        "tau2": tau2, "q": q, "df": df, "i2": max(0.0, (q - df) / q) if q > 0 else 0.0, "fixed_effect": y_fe,
    }
    if k >= 3:
        tq = t_ppf(0.975, k - 2)
        half = tq * math.sqrt(tau2 + se_mu**2)
        out.update({"pi_low": mu - half, "pi_high": mu + half, "pi_t": tq})
    return out


def quantile(xs: list[float], q: float) -> float:
    """Linear-interpolation quantile (type 7, as R and numpy default)."""
    s = sorted(xs)
    if not s:
        raise ValueError("empty")
    h = (len(s) - 1) * q
    lo = math.floor(h)
    return s[lo] + (h - lo) * (s[min(lo + 1, len(s) - 1)] - s[lo])


def range_synthesis(xs: list[float]) -> dict:
    return {"n": len(xs), "min": min(xs), "q1": quantile(xs, 0.25), "median": quantile(xs, 0.5), "q3": quantile(xs, 0.75), "max": max(xs)}


# ----------------------------------------------------------------------------------------------- Glassbox side


def load_parameters() -> dict[str, dict]:
    out: dict[str, dict] = {}
    for f in sorted((ROOT / "assumptions").glob("*.yaml")):
        doc = yaml.safe_load(f.read_text())
        for p in (doc or {}).get("parameters", []) or []:
            out[p["id"]] = {**p, "_file": f"assumptions/{f.name}"}
    return out


def dist_range(p: dict) -> dict:
    """min / central (the stated central value) / max, plus `median`, the median of the draws (D-230)."""
    from pipeline.input_medians import draw_median
    return {**_dist_range(p), "median": draw_median(p["distribution"], p["value"])}


def _dist_range(p: dict) -> dict:
    d = p["distribution"]
    v = p["value"]
    if d["type"] == "fixed":
        return {"min": v, "central": v, "max": v}
    if d["type"] in ("uniform", "triangular"):
        return {"min": d["min"], "central": d.get("mode", v), "max": d["max"]}
    if d["type"] == "normal":
        return {"min": d["mean"] - Z975 * d["sd"], "central": d["mean"], "max": d["mean"] + Z975 * d["sd"]}
    if d["type"] == "lognormal":  # D-224: 2.5th-97.5th percentiles, as for normal
        return {"min": d["median"] * math.exp(-Z975 * d["sdlog"]), "central": d["median"], "max": d["median"] * math.exp(Z975 * d["sdlog"])}
    if d["type"] == "two_piece_uniform":  # D-384: the central is the median of the draws
        return {"min": d["min"], "central": d["median"], "max": d["max"]}
    raise ValueError(d["type"])


def _draw(rng: random.Random, d: dict, v: float) -> float:
    if d["type"] == "fixed":
        return v
    if d["type"] == "uniform":
        return rng.uniform(d["min"], d["max"])
    if d["type"] == "triangular":
        return rng.triangular(d["min"], d["max"], d["mode"])
    if d["type"] == "normal":
        return rng.gauss(d["mean"], d["sd"])
    if d["type"] == "lognormal":
        return d["median"] * math.exp(d["sdlog"] * rng.gauss(0.0, 1.0))
    if d["type"] == "two_piece_uniform":  # D-384: half the mass on each side of the median
        return rng.uniform(d["min"], d["median"]) if rng.random() < 0.5 else rng.uniform(d["median"], d["max"])
    raise ValueError(d["type"])


def implied_response(p_now: float, sigma: float) -> float:
    """Marginal % more homes per 1% cut in development cost in the cost-only scenarios (fees, parking).

    The share that pencils is P = 1 - Phi((ln r - ln y) / sigma); a cost change of d ln c moves ln y by -d ln c, so
    d ln P / d(-ln c) = phi(z) / (sigma P) with z = Phi^-1(1 - P). Same formula the model's pencilAfterCostRatio
    differentiates (model/src/benchmarks.ts); runs report the finite-cut version (implied_output_response...)."""
    z = norm_ppf(1.0 - p_now)
    return norm_pdf(z) / (sigma * p_now)


def derived_glassbox(name: str, params: dict[str, dict]) -> dict:
    """Glassbox range for a quantity the model does not hold as one parameter."""
    if name == "implied_output_response":
        pn, sg = params["share_penciling_now"], params["yield_dispersion"]
        rng = random.Random(20261017)
        xs = [implied_response(_draw(rng, pn["distribution"], pn["value"]), _draw(rng, sg["distribution"], sg["value"])) for _ in range(20000)]
        return {
            "min": quantile(xs, 0.05), "central": implied_response(pn["value"], sg["value"]), "max": quantile(xs, 0.95), "median": quantile(xs, 0.5),
            "how": "5th-95th percentile of phi(z)/(sigma p) over 20,000 draws of share_penciling_now and yield_dispersion from their assumption distributions (seed 20261017); central at their central values (the comparison rule's reference); median over the draws (the published figure, D-230)",
        }
    raise KeyError(name)


def glassbox_range(spec: dict, params: dict[str, dict]) -> dict:
    if "derived" in spec:
        g = derived_glassbox(spec["derived"], params)
    elif "reported" in spec:
        # A quantity the model estimates at run time rather than holding in assumptions/*.yaml (e.g. the baseline's
        # persistence rho, printed in each run's persistence block); the spec records the reported numbers and where.
        r = spec["reported"]
        g = {"min": r["min"], "central": r["central"], "max": r["max"], "how": r["how"]}
    else:
        p = params[spec["id"]]
        g = dist_range(p)
        g["how"] = f"{p['_file']}:{spec['id']} {p['distribution']['type']} distribution"
    mult = spec.get("multiply", 1.0)
    for k in ("min", "central", "max", "median"):
        if k in g:
            g[k] = g[k] * mult
    if mult != 1.0:
        g["how"] += f", times {mult} ({spec.get('multiply_why', 'unit conversion')})"
    return g


# ----------------------------------------------------------------------------------------------- comparison


def compare(g: dict, res: dict, method: str) -> dict:
    flags = []
    if method == "random_effects_dl":
        lo_c, hi_c = res.get("pi_low_display", res["ci_low_display"]), res.get("pi_high_display", res["ci_high_display"])
        center = res["mu_display"]
        inner = (res["ci_low_display"], res["ci_high_display"])
        inner_name = "pooled 95% CI"
        outer_name = "95% new-setting interval" if "pi_low_display" in res else "95% CI (k = 2: no new-setting interval)"
    else:
        lo_c, hi_c, center = res["min"], res["max"], res["median"]
        inner = (res["q1"], res["q3"])
        inner_name, outer_name = "interquartile range of the estimates", "min-max of the estimates"
    if not (lo_c <= g["central"] <= hi_c):
        flags.append(f"central value {fmt(g['central'])} outside the {outer_name} [{fmt(lo_c)}, {fmt(hi_c)}]")
    if not (g["min"] <= center <= g["max"]):
        flags.append(f"range [{fmt(g['min'])}, {fmt(g['max'])}] excludes the literature centre {fmt(center)}")
    if (g["max"] - g["min"]) < (inner[1] - inner[0]):
        flags.append(f"range width {fmt(g['max'] - g['min'])} narrower than the {inner_name} width {fmt(inner[1] - inner[0])}")
    side = "inside"
    if g["central"] < lo_c:
        side = "below"
    elif g["central"] > hi_c:
        side = "above"
    return {"deviates": bool(flags), "flags": flags, "glassbox_central_vs_literature": side}


def fmt(x: float) -> str:
    if x is None:
        return "—"
    a = abs(x)
    if a >= 1000:
        return f"{x:,.0f}"
    if a >= 100:
        return f"{x:.0f}"
    if a >= 10:
        return f"{x:.1f}"
    if a >= 1:
        return f"{x:.2f}"
    return f"{x:.3f}"


def synthesize(ev: dict, params: dict[str, dict]) -> dict:
    studies = {s["id"]: s for s in ev["studies"]}
    for syn in ev["syntheses"]:
        members = [studies[i] for i in syn["studies"]]
        method, scale = syn["method"], syn.get("scale", "linear")
        if method == "random_effects_dl":
            if len(members) < 3:
                raise ValueError(f"{ev['key']}/{syn['group']}: the protocol pools only three or more estimates")
            ys, ses = [], []
            for s in members:
                se = study_se(s, scale)
                if se is None:
                    raise ValueError(f"{ev['key']}/{syn['group']}: {s['id']} has no SE; use a range synthesis or drop it")
                ys.append(math.log(s["estimate"]) if scale == "log" else s["estimate"])
                ses.append(se)
            res = dl_pool(ys, ses)
            tr = math.exp if scale == "log" else (lambda x: x)
            for k in ("mu", "ci_low", "ci_high", "pi_low", "pi_high"):
                if k in res:
                    res[f"{k}_display"] = tr(res[k])
        elif method == "range":
            res = range_synthesis([s["estimate"] for s in members])
        else:
            raise ValueError(method)
        syn["result"] = {k: (round(v, 6) if isinstance(v, float) else v) for k, v in res.items()}
        if syn.get("glassbox"):
            g = glassbox_range(syn["glassbox"], params)
            syn["glassbox_range"] = {k: (round(v, 6) if isinstance(v, float) else v) for k, v in g.items()}
            syn["comparison"] = compare(g, res, method)
        else:
            syn.pop("glassbox_range", None)
            syn.pop("comparison", None)
    return ev


# ----------------------------------------------------------------------------------------------- rendering


def render_tables(evs: list[dict]) -> str:
    lines = [BEGIN, ""]
    lines.append("## Summary: literature vs Glassbox")
    lines.append("")
    lines.append("| Key | Quantity (comparable group) | Studies included / excluded | Literature (pooled or range) | Glassbox range (central; draw median) | Verdict | Action |")
    lines.append("| --- | --- | --- | --- | --- | --- | --- |")
    for ev in evs:
        for syn in ev["syntheses"]:
            r = syn["result"]
            if syn["method"] == "random_effects_dl":
                lit = f"pooled {fmt(r['mu_display'])} (95% CI {fmt(r['ci_low_display'])}–{fmt(r['ci_high_display'])}"
                if "pi_low_display" in r:
                    lit += f"; new-setting interval {fmt(r['pi_low_display'])}–{fmt(r['pi_high_display'])}"
                lit += f"; I² {r['i2']*100:.0f}%, k {r['k']})"
            else:
                lit = f"range {fmt(r['min'])}–{fmt(r['max'])}, median {fmt(r['median'])} (IQR {fmt(r['q1'])}–{fmt(r['q3'])}, n {r['n']})"
            g = syn.get("glassbox_range")
            gtxt = (f"{fmt(g['min'])}–{fmt(g['max'])} (central {fmt(g['central'])}" + (f"; draw median {fmt(g['median'])}" if "median" in g else "") + ")") if g else "not used by the model"
            cmp_ = syn.get("comparison")
            verdict = "—" if not cmp_ else ("deviates" if cmp_["deviates"] else "consistent")
            lines.append(f"| {ev['key']} | {syn['group']} | {len(syn['studies'])} / {len(ev.get('excluded', []))} | {lit} | {gtxt} | {verdict} | {syn.get('action', '—')} |")
    lines.append("")
    for ev in evs:
        lines.append(f"## {ev['key']}. {ev['title']}")
        lines.append("")
        lines.append(f"Glassbox parameters: {', '.join('`' + i + '`' for i in ev['glassbox_ids']) or 'none (W6)'}. Table: `validation/evidence/{ev['_file']}`.")
        lines.append(f"Literature quantity: {ev['literature_quantity']}")
        lines.append("")
        lines.append("| Study | Place, data years | Method | Estimate | Uncertainty | Group | Verified |")
        lines.append("| --- | --- | --- | --- | --- | --- | --- |")
        for s in ev["studies"]:
            unc = s.get("uncertainty_note") or ""
            if s.get("se") is not None:
                unc = f"SE {fmt(s['se'])}" + (f"; {unc}" if unc else "")
            elif s.get("ci_low") is not None:
                unc = f"CI {fmt(s['ci_low'])}–{fmt(s['ci_high'])}" + (f"; {unc}" if unc else "")
            cite = f"{s['authors']} ({s['year']}), {s['title']}, {s['venue']}"
            lines.append(f"| {cite} | {s['place']}, {s['data_years']} | {s['method']} | {fmt(s['estimate'])} {s['units']} | {unc or '—'} | {s['comparable_group']} | {s['verified']} |")
        lines.append("")
        for syn in ev["syntheses"]:
            r = syn["result"]
            lines.append(f"**{syn['group']}** ({'random-effects pool' if syn['method'] == 'random_effects_dl' else 'range synthesis'}, {syn.get('scale', 'linear')} scale). {syn['why']}")
            if syn.get("comparison"):
                c = syn["comparison"]
                g = syn["glassbox_range"]
                lines.append(f"Glassbox: {fmt(g['min'])}–{fmt(g['max'])}, central {fmt(g['central'])}" + (f", draw median {fmt(g['median'])}" if "median" in g else "") + f" ({g['how']}). " + ("Deviation: " + "; ".join(c["flags"]) + "." if c["deviates"] else "Consistent with the literature under the protocol rule."))
            lines.append(f"Action: {syn.get('action', '—')}. {syn.get('action_note', '')}".rstrip())
            lines.append("")
        if ev.get("excluded"):
            lines.append("Excluded: " + "; ".join(f"{x['citation']} — {x['reason']}" for x in ev["excluded"]) + ".")
            lines.append("")
        if ev.get("gaps"):
            lines.append(f"Gaps: {ev['gaps']}")
            lines.append("")
    lines.append(END)
    return "\n".join(lines)


def evidence_files() -> list[Path]:
    return sorted(EVIDENCE_DIR.glob("k*.json"))


def build(check: bool = False) -> int:
    params = load_parameters()
    evs, stale = [], []
    for f in evidence_files():
        before = f.read_text()
        ev = json.loads(before)
        ev = synthesize(ev, params)
        after = json.dumps(ev, indent=1, ensure_ascii=False) + "\n"
        if after != before:
            stale.append(str(f.relative_to(ROOT)))
            if not check:
                f.write_text(after)
        ev["_file"] = f.name
        evs.append(ev)
    text = DOC.read_text() if DOC.exists() else ""
    if BEGIN not in text or END not in text:
        raise SystemExit(f"{DOC} needs the generated-section markers")
    new = text[: text.index(BEGIN)] + render_tables(evs) + text[text.index(END) + len(END):]
    if new != text:
        stale.append(str(DOC.relative_to(ROOT)))
        if not check:
            DOC.write_text(new)
    if check and stale:
        print("stale (run: uv run python -m pipeline.evidence):", ", ".join(stale))
        return 1
    print(f"evidence: {len(evs)} tables, {sum(len(e['syntheses']) for e in evs)} syntheses" + (" (up to date)" if check else ""))
    return 0


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true")
    sys.exit(build(check=ap.parse_args().check))


if __name__ == "__main__":
    main()
