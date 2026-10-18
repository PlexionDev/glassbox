"""Track A signals of the sentiment family (D-193; registrations E-146..E-150): x(s, o) for state s and last permit year o.

What:   Each signal is fixed in its registration (validation/experiments.json) and computed here from the archived
        vintages (pipeline/sentiment/series.py). o is the last permit year of a forecast (the back-test's origin); the
        forecast's first two years are o+1 and o+2. Every signal uses data of calendar year o (or o-1), all published by
        1 February o+1, before the annual permit file for o (May o+1), so no signal looks ahead of its forecast.
          E-146 indeed_q4      log(mean Q4(o) / mean Q4(o-1)) of the state's Indeed Job Postings Index; o >= 2021.
          E-147 pulse_behind   share of adults in renter or mortgaged-owner households NOT caught up on last month's
                               payment (Household Pulse tables 1a + 1b, Yes/No of the "caught up" question), mean over
                               the periods whose collection ended in year o; o in 2020..2024 (weeks 1-12, worded
                               "paid last month", are not used).
          E-148 sce_region     mean over the 12 months of year o of the SCE monthly median one-year-ahead expected home
                               price change (%) for the state's Census region; o >= 2014.
          E-149 wiki_stress    log(views(o) / views(o-1)) of the national housing-stress article index (sum of the
                               pre-registered stress titles present in the vintage; a month the API omits counts as 0);
                               the same x for every state; o >= 2017.
          E-150 wiki_state     log(views_s(o) / views_s(o-1)) of the state's own article, minus the mean of that log ratio
                               over all states with data; o >= 2017.
        Missing where the source has no value (x = None -> no shift).
Why:    One signal at a time, each alone (Paul, 2026-10-18), on the years its source covers.
Vintage note: these are current-vintage series (Indeed re-estimates its seasonal adjustment and revised history in
        November 2024; SCE revised derived series in June 2016; page views and Pulse tables are as published). Disclosed
        in each registration: not real-time vintages.
"""

from __future__ import annotations

import math
import statistics as st

from pipeline.sentiment import series as S

LAST_PERMIT_YEAR = 2025


def _mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def indeed_q4(data: dict | None = None) -> dict[int, dict[str, float]]:
    d = data or S.indeed()
    out: dict[int, dict[str, float]] = {}
    for s, ser in d["states"].items():
        q4 = {}
        for date, v in ser:
            if date[5:7] in ("10", "11", "12"):
                q4.setdefault(int(date[:4]), []).append(v)
        for y in q4:
            if y - 1 in q4 and len(q4[y]) >= 80 and len(q4[y - 1]) >= 80:  # a full quarter of daily values
                out.setdefault(y, {})[s] = math.log(_mean(q4[y]) / _mean(q4[y - 1]))
    return out


def pulse_behind(data: dict | None = None) -> dict[int, dict[str, float]]:
    d = data or S.pulse()
    per: dict[tuple[str, str], dict] = {}
    for r in d["rows"]:
        if r["wording"] != "caught_up" or r["state"] == "US" or not r["dates"]:
            continue
        k = (r["key"], r["state"])
        e = per.setdefault(k, {"year": int(r["dates"][1][:4]), "yes": 0.0, "no": 0.0, "parts": 0})
        e["yes"] += r["yes"]
        e["no"] += r["no"]
        e["parts"] += 1
    by: dict[int, dict[str, list]] = {}
    for (_, s), e in per.items():
        if e["parts"] == 2 and e["yes"] + e["no"] > 0:  # both tables (owners with a mortgage, renters) of the period
            by.setdefault(e["year"], {}).setdefault(s, []).append(e["no"] / (e["yes"] + e["no"]))
    return {y: {s: sum(v) / len(v) for s, v in m.items()} for y, m in by.items()}


def sce_region(data: dict | None = None) -> dict[int, dict[str, float]]:
    d = data or S.sce()
    out: dict[int, dict[str, float]] = {}
    for y in range(2013, LAST_PERMIT_YEAR + 1):
        reg = {}
        for name, ser in d["region_monthly"].items():
            vals = [ser.get(f"{y}-{m:02d}") for m in range(1, 13)]
            if all(v is not None for v in vals):
                reg[name] = sum(vals) / 12
        if reg:
            out[y] = {s: reg[r] for s, r in S.REGION.items() if r in reg}
    return out


def _annual(series: dict[str, int], last_full_year: int = LAST_PERMIT_YEAR) -> dict[int, int]:
    """Calendar-year totals for the full years inside the requested window (July 2015 on, so 2016..last_full_year).
    A month the per-article API leaves out counts as zero views (the API omits months without recorded views)."""
    return {y: sum(series.get(f"{y}-{m:02d}", 0) for m in range(1, 13)) for y in range(2016, last_full_year + 1)}


def wiki_stress(data: dict | None = None) -> dict[int, dict[str, float]]:
    d = data or S.wiki()
    keys = d["groups"].get("topic:housing_stress", [])
    ann = [_annual(d["series"][k]) for k in keys]
    years = sorted(ann[0]) if ann else []
    idx = {y: sum(a[y] for a in ann) for y in years}
    out = {}
    for y in years:
        if y - 1 in idx and idx[y - 1] > 0 and idx[y] > 0:
            x = math.log(idx[y] / idx[y - 1])
            out[y] = {s: x for s in S.REGION}
    return out


def wiki_state(data: dict | None = None) -> dict[int, dict[str, float]]:
    d = data or S.wiki()
    ann = {k.split(":")[1]: _annual(v) for k, v in d["series"].items() if k.startswith("state:")}
    out = {}
    for y in sorted({y for a in ann.values() for y in a}):
        raw = {s: math.log(a[y] / a[y - 1]) for s, a in ann.items() if y in a and y - 1 in a and a[y - 1] > 0 and a[y] > 0}
        if len(raw) >= 2:
            m = st.mean(raw.values())
            out[y] = {s: v - m for s, v in raw.items()}
    return out


SIGNALS = {"E-146": indeed_q4, "E-147": pulse_behind, "E-148": sce_region, "E-149": wiki_stress, "E-150": wiki_state}
