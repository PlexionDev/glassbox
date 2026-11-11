"""Part A eligible-lot funnel L0 to L8 per PA county and draw, NEXT VERSION (E-185; registration §1-§5a; D-319).

What:   For each bill (HB 2186 and SB 1346: one ADU per lot; HB 2185: duplex, the lowest tier of its 2-4 unit
        permission) and each PA county, the eight steps in the registered order on the L0 universe, per draw:
        R_k = L_(k-1) x q_k, L_k = L_(k-1) - R_k; step 5 removes nothing (counted, omega5); step 7 removes lots
        without public sewer for 2-6 unit options and counts them for ADUs (omega7). Proxy shares combine as
        independent within the county (labelled). Each step also reports its stand-alone count L0 x q_k. Every step
        carries its source, evidence label and availability; a source that stayed out or a step without data is
        labelled "not available" and removes nothing, and an unknown special-review count is null, never zero.
        Proxy mode only for every county here: measured mode in test counties waits for the E-185 scoring commit
        (the refusing reader), and E-185 is not scored (eligible_lot_result is not run). S1 (§5a) reruns the state
        total with each judgment value at low, central and high, one at a time.
Inputs: outputs/parta/l0_draws.json (node parta/l0.ts), outputs/parta/proxy_inputs.json (pipeline/parta/proxies.py),
        validation/parta/private_restrictions_override.json (o_b: the private_restrictions_override findings document),
        validation/registrations/e185_registration.json and validation/accuracy/e185_amendment_1.json (S1 settings).
Output: validation/parta/next_version/funnel_pa.json (P10, P50, P90 of every level and step, per county and state).
Usage:  uv run --frozen python -m pipeline.parta.funnel
"""

from __future__ import annotations

import hashlib
import json
import math
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
L0 = ROOT / "outputs/parta/l0_draws.json"
PROXY = ROOT / "outputs/parta/proxy_inputs.json"
GOLDEN = ROOT / "validation/parta/private_restrictions_override.json"  # the law check's findings document (D-319)
REG = ROOT / "validation/registrations/e185_registration.json"
AMEND1 = ROOT / "validation/accuracy/e185_amendment_1.json"
OUT = ROOT / "validation/parta/next_version/funnel_pa.json"
SEED = 20261025
BILLS = {"HB 2186": "adu", "SB 1346": "adu", "HB 2185": "units_2_6"}
NOT_AVAILABLE = (4, 5, 8)  # steps with no cleared source in this build (validation/parta/terms_review.json)
STEP_NAMES = {1: "policy reach", 2: "private restrictions", 3: "physical fit", 4: "hazards", 5: "special review",
              6: "existing use", 7: "infrastructure", 8: "protected land"}


def rng(key: str) -> random.Random:
    return random.Random(int(hashlib.sha256(f"{SEED}|{key}".encode()).hexdigest()[:12], 16))


def pct(xs: list[float]) -> dict:
    s = sorted(xs)
    n = len(s)
    q = lambda p: s[min(n - 1, max(0, int(round(p * (n - 1)))))]
    return {"p10": round(q(0.1)), "p50": round(q(0.5)), "p90": round(q(0.9))}


def tri(r: random.Random, lo: float, mode: float, hi: float) -> float:
    return r.triangular(lo, hi, mode)


def beta_draw(r: random.Random, mean: float, se: float) -> float:
    if se <= 0 or mean <= 0 or mean >= 1:
        return mean
    k = mean * (1 - mean) / (se * se) - 1
    if k <= 0:
        return mean
    return r.betavariate(mean * k, (1 - mean) * k)


def chol(A: list[list[float]]) -> list[list[float]]:
    n = len(A)
    L = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1):
            s = A[i][j] - sum(L[i][k] * L[j][k] for k in range(j))
            L[i][j] = math.sqrt(max(s, 0.0)) if i == j else (s / L[j][j] if L[j][j] > 0 else 0.0)
    return L


def judgment(reg: dict, am1: dict) -> dict[str, dict]:
    vals = {v["id"]: v for v in reg["judgment_values"]["values"]}
    for v in am1["judgment_values_as_amended"]["values"]:
        vals[v["id"]] = v
    return vals


class Inputs:
    def __init__(self, l0_path: Path = L0):
        self.l0 = json.loads(l0_path.read_text())
        self.px = json.loads(PROXY.read_text())
        self.golden = json.loads(GOLDEN.read_text())["findings"]
        self.jv = judgment(json.loads(REG.read_text()), json.loads(AMEND1.read_text()))
        self.draws = self.l0["draws"]
        from pipeline.parta.reader import split
        self.test = set(split()["test"])

    def o_b(self, bill: str) -> tuple[int, dict]:
        fs = sorted([f for f in self.golden if f["bill"] == bill], key=lambda f: int("".join(ch for ch in f["version"] if ch.isdigit())))
        return fs[-1]["o_b"], fs[-1]


def hoa_draws(inp: Inputs, county: str, n0: float) -> tuple[list[float], dict]:
    """p_HOA,c per draw: sum over bands of w_c,y x s_hat_g(c),y; s_hat from a Beta with the replicate SE, one draw
    stream per geography and band so counties sharing a geography move together (registration §3.1)."""
    s2 = inp.px["step2"]
    geo = s2["geography"].get(county, "div_nonmetro")  # a county in no 2013 CBSA is not metro
    w = s2["band_weights"][county]
    ahs = s2["ahs"]
    out, basis = [], {}
    for band in ("pre1960", "1960_1979", "1980_1999", "2000_on"):
        div = ahs["div_nonmetro" if geo == "div_nonmetro" else "div_metro"][band]
        if geo == "phl" and ahs["phl"][band]["n"] >= 100:
            m = ahs["phl"][band]
            basis[band] = f"Philadelphia metro (n {m['n']}) shrunk toward the division metro share with n0 {n0:g}"
        else:
            m = None
            basis[band] = "Middle Atlantic division, " + ("not metro" if geo == "div_nonmetro" else "metro")
        basis[band] += f"; weight {w[band]:.3f}"
    draws = [0.0] * inp.draws
    for band in ("pre1960", "1960_1979", "1980_1999", "2000_on"):
        div_key = "div_nonmetro" if geo == "div_nonmetro" else "div_metro"
        div = ahs[div_key][band]
        rd = rng(f"ahs|{div_key}|{band}")
        rp = rng(f"ahs|phl|{band}")
        for d in range(inp.draws):
            sd = beta_draw(rd, div["share"], div["se"])
            sp = beta_draw(rp, ahs["phl"][band]["share"], ahs["phl"][band]["se"])
            if geo == "phl" and ahs["phl"][band]["n"] >= 100:
                n = ahs["phl"][band]["n"]
                s = (n * sp + n0 * sd) / (n + n0)
            else:
                s = sd
            draws[d] += w[band] * s
    return draws, basis


def sewer_draws(inp: Inputs, county: str, weights: dict[str, float] | None = None) -> list[float]:
    """p_sewer,c per draw: 2020 block groups' detached homes x the 1990 logit, coefficients from their covariance and
    one county log-odds shift from the hide-one-county residual spread; no CWNS calibration (not available)."""
    fit = inp.px["step7"]["fit"]
    b, L = fit["coefficients"], chol(fit["covariance"])
    sd = math.sqrt(sum(r["log_odds_error"] ** 2 for r in fit["hide_one_county"]) / len(fit["hide_one_county"]))
    bgs = inp.px["step7"]["block_groups_2020"].get(county, [])
    if weights is not None:  # pipeline/funnel_geo.py: only the part of each block group a bill reaches (D-391)
        bgs = [g | {"lots": g["lots"] * weights.get(g["bg"], 0.0)} for g in bgs]
        bgs = [g for g in bgs if g["lots"] > 0]
    tot = sum(g["lots"] for g in bgs)
    if tot <= 0:
        return None  # no 2020 block-group detached homes: the sewer share is not estimated (step 7 null, passed through)
    rc, rz = rng("sewer|coef"), rng(f"sewer|shift|{county}")
    out = []
    for d in range(inp.draws):
        z = [rc.gauss(0, 1) for _ in range(4)]
        bd = [b[i] + sum(L[i][k] * z[k] for k in range(4)) for i in range(4)]
        shift = rz.gauss(0, sd)
        num = 0.0
        for g in bgs:
            eta = bd[0] + bd[1] * g["ln_density"] + bd[2] * g["pre1940"] + bd[3] * (1.0 if g["ua"] >= 0.5 else 0.0) + shift
            num += g["lots"] / (1 + math.exp(-eta))
        out.append(num / tot)
    return out


def room_ratio(inp: Inputs, cls: str, setting: str) -> float:
    """Room share at the low or high room rule relative to the central rule, measured in development parcel counties
    by density class (rural: Bedford and Forest; suburban: Montgomery; urban: no development county, so Montgomery's)."""
    s3 = inp.px["step3"]
    if setting == "central":
        return 1.0
    key = f"ratio_{setting}"
    dev = {"rural": ["42009", "42053"], "suburban": ["42091"], "urban": ["42091"]}[cls]
    return sum(s3[g][key] for g in dev) / len(dev)


def q2_draws(inp: Inputs, county: str, bill: str, settings: dict) -> tuple[list[float], int, dict, dict]:
    """Step 2 share per draw: p_HOA,c x r_t x (1 - o_b) (registration §3.1); also read by pipeline/funnel_geo.py."""
    t = BILLS[bill]
    o_b, finding = inp.o_b(bill)
    hoa, hoa_basis = hoa_draws(inp, county, settings["n0"])
    rr = rng(f"r_t|{t}")
    rkey = "r_t_adu" if t == "adu" else "r_t_2_6"
    rv = inp.jv[rkey]
    r_t = [settings[rkey] if settings.get(rkey) is not None else tri(rr, rv["low"], rv["central"], rv["high"]) for _ in range(inp.draws)]
    return [hoa[d] * r_t[d] * (1 - o_b) for d in range(inp.draws)], o_b, finding, hoa_basis


def county_funnel(inp: Inputs, county: str, bill: str, settings: dict, no_parcels: bool = False) -> dict:
    c = dict(inp.l0["counties"][county])
    if no_parcels:  # A4 proxy mode: the county as if it had no parcels (registration §5)
        c["l0"], c["room_share"] = c["l0_no_parcels"], c["room_share_no_parcels"]
    t = BILLS[bill]
    D = inp.draws
    l0 = [float(x) for x in c["l0"]]
    # step 1
    ms = inp.px["step1"].get(county, {"municipalities": []})["municipalities"]
    from pipeline.parta.proxies import reached
    share_reached = sum(m["share"] for m in ms if reached(m, bill))
    q1 = [1 - share_reached * (c["sf_only_share"][d] if t == "units_2_6" else 1.0) for d in range(D)]
    # step 2
    q2, o_b, finding, hoa_basis = q2_draws(inp, county, bill, settings)
    # step 3
    ratio = room_ratio(inp, c["density_class"], settings["room_min_acres"])
    q3 = [1 - min(1.0, c["room_share"][d] * ratio) for d in range(D)]
    # steps 4, 5, 6: no available data removes anything in proxy mode
    q4 = [0.0] * D
    q6 = [0.0] * D
    # step 7
    psew = sewer_draws(inp, county)
    na = set(NOT_AVAILABLE)
    if psew is None:
        na.add(7)
        psew = [1.0] * D  # passed through, labelled: no lot is removed or counted from an unestimated share
    q7_count = [1 - p for p in psew]
    q7 = q7_count if t == "units_2_6" else [x * (1 - settings["omega7"]) for x in q7_count]
    # step 8
    q8 = [0.0] * D  # step 8 not available (D-319): passed through, never a measured zero
    qs = {1: q1, 2: q2, 3: q3, 4: q4, 5: [0.0] * D, 6: q6, 7: q7, 8: q8}
    L = {0: l0}
    R = {}
    for k in range(1, 9):
        R[k] = [L[k - 1][d] * qs[k][d] for d in range(D)]
        L[k] = [L[k - 1][d] - R[k][d] for d in range(D)]
    standalone = {k: [l0[d] * qs[k][d] for d in range(D)] for k in range(1, 9)}
    counted7 = [L[6][d] * q7_count[d] for d in range(D)]
    standalone_counted7 = [l0[d] * q7_count[d] for d in range(D)]
    return {"L": L, "R": R, "standalone": standalone, "counted7": counted7, "standalone_counted7": standalone_counted7, "not_available": sorted(na), "meta": {
        "density_class": c["density_class"], "l0_basis": c["basis"], "zoning_basis": c["zoning_basis"], "share_reached": round(share_reached, 4),
        "o_b": o_b, "o_b_reading": finding["reading"], "o_b_wording": finding["wording"], "hoa_basis": hoa_basis,
        "room_ratio": round(ratio, 4)}}


def step_labels(bill: str) -> dict[int, dict]:
    t = BILLS[bill]
    return {
        1: {"label": "measured (class and tier: statute and Census counts)" + ("; estimated from proxy (single-family-only zoning share, D-045)" if t == "units_2_6" else ""),
            "source": "law reach map (registration §2 step 1); ACS 2020-2024 B25024 and B01003 county subdivisions; 2020 block land area" + ("; validation/zoning_siblings.json" if t == "units_2_6" else ""),
            "status": "available", "note": "every municipality treated as having zoning: no open list of municipalities without a zoning ordinance was read (overstates where none exists)" if t == "adu" else "municipal density stands in for zoning-district density in the HB 2185 tiers"},
        2: {"label": "estimated from proxy (AHS share); judgment (r_t); sampling and judgment only, not validated", "source": "AHS 2015-2023 national PUFs; ACS 2020-2024 B25127; bill check private_restrictions_override",
            "status": "available", "note": "deed restrictions outside associations are not estimated (overstates); form term beta = 0 (3 development counties, needs 5; amendment 2)"},
        3: {"label": "estimated from proxy (room model, D-043; rho_fit = 1)", "source": "model/src/eligibility.ts room share; development parcel counts (room-rule ratios)",
            "status": "partial", "note": "width and open area not measured: no development county layer carries frontage or a footprint, so rho_fit = 1 (overstates lots that fit)"},
        4: {"label": "not available", "source": "FEMA NFHL refused by robots.txt for the project User-Agent; 3DEP service robots HTTP 403; landslide inventory (ScienceBase) refused by the AI-agent rule",
            "status": "not available", "note": "removes nothing here; hazards are not counted (overstates)"},
        5: {"label": "not available", "source": "NPS National Register download disallowed by robots.txt; local districts only in test counties (held)",
            "status": "not available", "note": "counted, not removed (omega5 = 1); the count is unknown, not zero"},
        6: {"label": "in the universe (ACS detached homes)", "source": "ACS 2020-2024 B25024 (L0)", "status": "available", "note": "removes 0 beyond the universe in proxy mode"},
        7: {"label": "estimated from proxy: density and age (1990 fit on 3 development counties); uncalibrated", "source": "1990 STF3A H023-H025, H001, H005; ACS 2020-2024 B25001, B25034, B25024; 1990 urbanized areas",
            "status": "available", "note": ("lots without public sewer removed" if t == "units_2_6" else "lots without public sewer counted and kept, omega7 = 1") + "; CWNS calibration not available (EPA terms not clearly open), so uncalibrated with the wider range; capacity limits not modeled (overstates)"},
        8: {"label": "not available", "source": "PAD-US (ScienceBase refused by the AI-agent rule); NCED (not reachable, terms not read); PA farmland easements taken out (D-319: indemnity terms not clearly open, site names very probably personal, not the registered source)",
            "status": "not available", "note": "no cleared easement or protected fee source; protected land is not counted (overstates)"},
    }


def run(inp: Inputs, settings: dict, keep_counties: bool = True) -> dict:
    out = {}
    for bill in BILLS:
        counties, state = {}, None
        for g in sorted(inp.l0["counties"]):
            f = county_funnel(inp, g, bill, settings)
            if state is None:
                state = {"L": {k: [0.0] * inp.draws for k in range(9)}, "R": {k: [0.0] * inp.draws for k in range(1, 9)},
                         "standalone": {k: [0.0] * inp.draws for k in range(1, 9)}, "counted7": [0.0] * inp.draws,
                         "standalone_counted7": [0.0] * inp.draws, "not_available": set()}
            state["not_available"] |= set(f["not_available"])
            for k in range(9):
                state["L"][k] = [a + b for a, b in zip(state["L"][k], f["L"][k])]
            for k in range(1, 9):
                state["R"][k] = [a + b for a, b in zip(state["R"][k], f["R"][k])]
                state["standalone"][k] = [a + b for a, b in zip(state["standalone"][k], f["standalone"][k])]
            state["counted7"] = [a + b for a, b in zip(state["counted7"], f["counted7"])]
            state["standalone_counted7"] = [a + b for a, b in zip(state["standalone_counted7"], f["standalone_counted7"])]
            if keep_counties:
                counties[g] = summarise(f, bill) | {"inputs": f["meta"]}
                if g in inp.test:
                    counties[g]["a4_proxy_mode"] = {"what": "L8 with the county run as if it had no parcels, fixed before any Part A measured value is read (A4 compares it with measured mode at the scoring commit)",
                                                   "L8": pct(county_funnel(inp, g, bill, settings, no_parcels=True)["L"][8])}
        st = summarise(state, bill)
        w = st["steps"]["2"]
        wording = counties and next(iter(counties.values()))["inputs"]["o_b_wording"] if keep_counties else None
        if wording:
            w["wording"] = wording.format(N=f"{w['removed']['p50']:,}")
            for cv in counties.values():
                cv["steps"]["2"]["wording"] = cv["inputs"]["o_b_wording"].format(N=f"{cv['steps']['2']['removed']['p50']:,}")
        out[bill] = {"state": st, **({"counties": counties} if keep_counties else {})}
    return out


def summarise(f: dict, bill: str) -> dict:
    lab = step_labels(bill)
    steps = {}
    for k in range(1, 9):
        na = k in f["not_available"]
        s = {"name": STEP_NAMES[k], **lab[k], "removed": None if na else pct(f["R"][k]), "standalone": None if na else pct(f["standalone"][k])}
        if na:
            s["passed_through"] = "not available: the step removes nothing it can count, so L is unchanged through it; the count is unknown, not zero"
            if lab[k]["status"] != "not available":
                s["status"], s["label"] = "not available", "not available (no estimate for this county)"
        if k == 5:
            s["counted"] = None
        if k == 7:
            s["counted"] = None if na else pct(f["counted7"])
            s["standalone_counted"] = None if na else pct(f["standalone_counted7"])
        steps[str(k)] = s
    return {"levels": {f"L{k}": pct(f["L"][k]) for k in range(9)}, "steps": steps}


def s1(inp: Inputs, central: dict) -> dict:
    """S1 (§5a): each judgment value at low, central and high, one at a time, the others at central; L8 and the step's
    own count for the state, per bill. Values with no effect here say why."""
    no_effect = {"yard_front_rear_ft": "open area is not measured (no frontage or footprint in any development layer)",
                 "yard_side_ft": "open area is not measured (no frontage or footprint in any development layer)",
                 "sfha_share": "step 4 not available", "steep_share": "step 4 not available", "slope_limit_pct": "step 4 not available",
                 "landslide_rule": "step 4 not available", "omega5": "step 5 not available (count unknown)",
                 "cwns_allocation_error": "CWNS not available (calibration not applied)",
                 "protected_share": "step 8 not available"}
    out = {}
    fixed = central | {"r_t_adu": inp.jv["r_t_adu"]["central"], "r_t_2_6": inp.jv["r_t_2_6"]["central"]}
    base = run(inp, fixed, keep_counties=False)
    for vid, v in inp.jv.items():
        if vid in no_effect:
            out[vid] = {"step": v["step"], "low": v["low"], "central": v["central"], "high": v["high"], "effect": "none", "why": no_effect[vid]}
            continue
        row = {"step": v["step"], "low": v["low"], "central": v["central"], "high": v["high"], "settings": {}}
        runs = [("low", v["low"]), ("central", v["central"]), ("high", v["high"])] + ([("also_run", v["also_run"])] if "also_run" in v else [])
        for name, val in runs:
            st = dict(fixed)
            st[vid] = "low" if vid == "room_min_acres" and name == "low" else "high" if vid == "room_min_acres" and name == "high" else ("central" if vid == "room_min_acres" else val)
            r = base if name == "central" else run(inp, st, keep_counties=False)
            row["settings"][name] = {b: {"L8_p50": r[b]["state"]["levels"]["L8"]["p50"], "step_removed_p50": r[b]["state"]["steps"][str(v["step"])]["removed"]["p50"],
                                         **({"step_counted_p50": r[b]["state"]["steps"]["7"]["counted"]["p50"]} if v["step"] == 7 else {})} for b in BILLS}
        out[vid] = row
    return out


def main() -> None:
    inp = Inputs()
    central = {"n0": inp.jv["n0"]["central"], "room_min_acres": "central", "omega7": inp.jv["omega7"]["central"], "r_t_adu": None, "r_t_2_6": None}
    res = run(inp, central)
    doc = {
        "what": "Part A eligible-lot funnel L0 to L8, Pennsylvania, per county and state, proxy mode (next version beside model-freeze-3; E-185 registration; D-319)",
        "status": "next version, not validated (E-185 deferred: no independent reviewer; cannot pass by construction). E-185 not scored (deferred, D-334): no eligible_lot_result run, hand-check sheets not filled in, no test-county measured value read; every step is 'not validated' until the score; the headline count (decision 9) is not set before scoring",
        "draws": inp.draws, "seed": SEED, "l0_seed": inp.l0["seed"],
        "counting_rule": "R_k = L_(k-1) x q_k; L_k = L_(k-1) - R_k; proxy shares independent within a county (labelled); stand-alone = L0 x q_k",
        "bills": {b: {"housing_type": BILLS[b]} for b in BILLS},
        "results": res,
        "s1": s1(inp, central),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(doc, indent=1) + "\n")
    print(OUT.relative_to(ROOT))
    for b in BILLS:
        print(b, {k: v["p50"] for k, v in res[b]["state"]["levels"].items()})


if __name__ == "__main__":
    main()
