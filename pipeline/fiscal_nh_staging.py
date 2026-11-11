"""New Hampshire public budget inputs, staged for the freeze-5 regeneration (coordinator, after D-403).

What:   For every New Hampshire town (2020 county subdivision), the two inputs the fiscal calculation needs and the state
        sites cannot supply: the New Hampshire Department of Revenue Administration and Department of Education sites
        refuse automated access (robots.txt answers HTTP 403 to the guard; validation/fiscal/nh_fiscal_terms_evidence.json),
        and the coordinator ruled the refusal final, with no manual download. So:
          - per-pupil current spending: each school district's current spending for elementary and secondary education
            over its fall enrolment (Census Annual Survey of School System Finances, FY2023, elsec23.txt; source
            fiscal_school_finance_2023, TCURELSC x 1,000 over V33), measured at the district level; a town takes the
            districts that serve its 2020 blocks (unified, or elementary and secondary: the PL 94-171 block school
            district codes), weighted by the blocks' 2020 population under 18 (PL 94-171: P1 total less P3 18 and over;
            housing units where a town has none under 18), elementary and secondary districts combined by grade span
            (kindergarten to grade 8, nine grades; grades 9 to 12, four grades);
          - effective property tax rate: the town's median real estate taxes paid over its median home value (ACS
            2020-2024 5-year B25103 over B25077, county subdivision; source fiscal_acs5_values), estimated, with the
            reason "effective rate from median taxes paid over median home value, not the statutory rate"; where the
            town's estimate is suppressed or a margin of error exceeds its estimate, the county's value, labelled so.
        No budget figure is computed here: the regenerated New Hampshire run supplies the homes, and only then does
        pipeline/fiscal.py run for New Hampshire.
Output: validation/fiscal/staged_inputs_33.json
Usage:  uv run --frozen python -m pipeline.fiscal_nh_staging
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import zipfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data/raw"
OUT = ROOT / "validation/fiscal/staged_inputs_33.json"
PL = RAW / "census_pl_occupancy/nh2020.pl.zip"
ST = "33"
RATE_WHY = "effective rate from median taxes paid over median home value, not the statutory rate"
GRADES = {"elementary": 9, "secondary": 4}  # kindergarten to grade 8; grades 9 to 12
REFUSAL = ("The New Hampshire Department of Revenue Administration (www.revenue.nh.gov) and Department of Education "
           "(www.education.nh.gov) refuse automated access: robots.txt answers HTTP 403, so the guard refuses both "
           "(validation/fiscal/nh_fiscal_terms_evidence.json); the coordinator ruled the refusal final, with no manual download.")


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def pl_blocks(path: Path = PL) -> list[dict]:
    """Every 2020 block: town, county, population under 18, housing units, and its school district codes."""
    z = zipfile.ZipFile(path)
    seg1 = {p[4]: int(p[5]) for p in (l.split("|") for l in io.TextIOWrapper(z.open("nh000012020.pl"), encoding="latin-1"))}
    seg2 = {p[4]: int(p[5]) for p in (l.split("|") for l in io.TextIOWrapper(z.open("nh000022020.pl"), encoding="latin-1"))}
    out = []
    for line in io.TextIOWrapper(z.open("nhgeo2020.pl"), encoding="latin-1"):
        p = line.rstrip("\r\n").split("|")
        if p[2] != "750":
            continue
        lr = p[7]
        code = lambda x: None if not x or x == "99999" else ST + x  # noqa: E731
        out.append({"town": ST + p[14] + p[17], "county": ST + p[14], "under18": seg1[lr] - seg2[lr], "hu": int(p[91]),
                    "elementary": code(p[80]), "secondary": code(p[81]), "unified": code(p[82])})
    return out


def district_per_pupil(path: Path = RAW / "fiscal_school_finance_2023/elsec23.txt") -> dict[str, dict]:
    """{NCES id: name, per-pupil current spending, enrolment} for New Hampshire districts with pupils."""
    out = {}
    with path.open(encoding="latin-1") as f:
        for r in csv.DictReader(f):
            if r["FIPST"] != ST:
                continue
            v33, cur = float(r["V33"] or 0), float(r["TCURELSC"] or 0)
            if v33 > 0 and cur > 0:
                out[r["NCESID"]] = {"name": r["NAME"], "per_pupil": round(cur * 1000 / v33), "pupils": int(v33)}
    return out


def town_per_pupil(blocks: list[dict], dpp: dict[str, dict]) -> dict[str, dict]:
    """Each town's per-pupil current spending from the districts serving its blocks (see the module docstring)."""
    w: dict = defaultdict(lambda: defaultdict(float))
    pop: dict = defaultdict(float)
    for b in blocks:
        pop[b["town"]] += b["under18"]
    for b in blocks:
        wt = b["under18"] if pop[b["town"]] > 0 else b["hu"]
        if wt <= 0:
            continue
        if b["unified"] and b["unified"] in dpp:
            w[b["town"]][b["unified"]] += wt
            continue
        legs = [(k, b[k]) for k in ("elementary", "secondary") if b[k] and b[k] in dpp]
        span = sum(GRADES[k] for k, _ in legs)
        for k, d in legs:
            w[b["town"]][d] += wt * GRADES[k] / span
    out = {}
    for t, ds in w.items():
        tot = sum(ds.values())
        val = sum(dpp[d]["per_pupil"] * x for d, x in ds.items()) / tot
        out[t] = {"value": round(val), "label": "measured at the district level",
                  "basis": "the districts that serve the town's 2020 blocks, weighted by 2020 population under 18 (housing units where none), elementary and secondary districts by grade span (9 and 4 grades)" if pop[t] > 0
                  else "the districts that serve the town's 2020 blocks, weighted by 2020 housing units (no population under 18), elementary and secondary districts by grade span (9 and 4 grades)",
                  "districts": {d: round(x / tot, 4) for d, x in sorted(ds.items())}}
    return out


def acs_cells(table: str, col: str) -> dict[str, tuple[float, float] | None]:
    """{county subdivision or county GEO_ID tail: (estimate, margin)} for New Hampshire; None where suppressed."""
    out = {}
    with (RAW / "fiscal_acs5_values" / f"acsdt5y2024-{table}.dat").open() as f:
        r = csv.reader(f, delimiter="|")
        head = next(r)
        ie, im = head.index(col), head.index(col.replace("_E", "_M"))
        for row in r:
            g = row[0]
            if g.startswith(f"0600000US{ST}") or g.startswith(f"0500000US{ST}"):
                e, m = row[ie], row[im]
                ok = e not in ("", "null") and not e.startswith("-") and m not in ("", "null") and not m.startswith("-")
                out[g.split("US")[1]] = (float(e), float(m)) if ok else None
    return out


def town_tax_rates(towns: dict[str, str]) -> dict[str, dict]:
    tax, val = acs_cells("b25103", "B25103_E001"), acs_cells("b25077", "B25077_E001")

    def usable(g: str) -> bool:
        return all(c is not None and c[0] > 0 and c[1] <= c[0] for c in (tax.get(g), val.get(g)))
    out = {}
    for t in towns:
        c = t[:5]
        if usable(t):
            out[t] = {"value": round(tax[t][0] / val[t][0], 5), "label": "estimated", "why": RATE_WHY, "from": "town"}
        elif usable(c):
            out[t] = {"value": round(tax[c][0] / val[c][0], 5), "label": "estimated (county value)", "why": RATE_WHY,
                      "from": "county", "county_because": "the town's ACS estimate is suppressed or a margin of error exceeds its estimate"}
        else:
            raise SystemExit(f"{t}: neither the town nor county {c} has a usable ACS estimate")
    return out


def build() -> dict:
    blocks = pl_blocks()
    towns: dict[str, str] = {}
    for line in io.TextIOWrapper(zipfile.ZipFile(PL).open("nhgeo2020.pl"), encoding="latin-1"):
        p = line.split("|")
        if p[2] == "060":
            towns[p[9]] = p[87]
    dpp = district_per_pupil()
    pp = town_per_pupil(blocks, dpp)
    # a town whose district operates no school (it pays tuition elsewhere, so the survey records no enrolment) or that has
    # no district (unorganized places): the county value, the towns' values weighted by their 2020 population under 18
    u18: dict = defaultdict(float)
    for b in blocks:
        u18[b["town"]] += b["under18"]
    for c in {t[:5] for t in towns}:
        have = [(pp[t]["value"], u18[t]) for t in pp if t[:5] == c and u18[t] > 0]
        cv = round(sum(v * w for v, w in have) / sum(w for _, w in have))
        for t in towns:
            if t[:5] == c and t not in pp:
                pp[t] = {"value": cv, "label": "county value", "basis": "the town's school district operates no school (it pays tuition to other districts, so the survey records no enrolment for it) or the place has no school district; the county's towns weighted by 2020 population under 18"}
    rates = town_tax_rates(towns)
    files = [{"source": s, "file": f, "sha256": _sha(RAW / s / f)} for s, f in (("fiscal_school_finance_2023", "elsec23.txt"),
             ("fiscal_acs5_values", "acsdt5y2024-b25103.dat"), ("fiscal_acs5_values", "acsdt5y2024-b25077.dat"), ("census_pl_occupancy", "nh2020.pl.zip"))]
    return {"what": "New Hampshire fiscal inputs staged for the freeze-5 regeneration: per-pupil current spending and the effective property tax rate for each town; no budget figure is computed until the regenerated New Hampshire run exists",
            "decision": "D-404", "state_fips": ST, "why_not_state_sources": REFUSAL, "built_by": "uv run --frozen python -m pipeline.fiscal_nh_staging",
            "districts": dpp, "towns": {t: {"name": towns[t], "county": t[:5], "per_pupil_current_spending": pp[t], "effective_property_tax_rate": rates[t]} for t in sorted(towns)},
            "files": files}


def main() -> int:
    out = build()
    OUT.write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
    n = len(out["towns"])
    print(f"wrote {OUT.relative_to(ROOT)}: {n} towns, {sum(1 for t in out['towns'].values() if t['per_pupil_current_spending']['label'] == 'county value')} on the county per-pupil value, "
          f"{sum(1 for t in out['towns'].values() if t['effective_property_tax_rate']['from'] == 'county')} on the county rate")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
