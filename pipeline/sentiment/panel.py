"""Market pulse panel data (track B, D-193): current readings by state and metro, context only, for the app.

What:   Reads the latest archived vintages (pipeline/sentiment/series.py) and writes app/public/pulse/pulse.json: for each
        state (masked states excluded, D-157) the latest Indeed Job Postings Index and its change over a year, the SCE
        regional median expected home price change, the last Household Pulse reading of adults not caught up on housing
        payments, and the state article's Wikipedia views (last 12 months vs the 12 before); for each metro the Indeed
        index and, where pre-registered, the metro article's views; national readings. Every reading carries its
        source, data date, vintage and attribution, and the flag used_in_forecast (false: no track A test adopted it).
Why:    Paul, 2026-10-18: a clearly labelled panel, shown as a "Market context" tab in the state and district views (no page of its own), "not used in the forecast" unless a track A or C test adopts it,
        with attribution and data dates. Masked states (validation/no_inspection.json) never appear while masking holds;
        a metro is left out when its title names a masked state (e.g. one spanning OR-WA).
        District to metro (Paul, 2026-10-18: "the district's state readings plus its metro where one maps cleanly"): for
        each state with app bundles (app/bundles.config.json), a legislative district maps to a metro only when at least
        95% of its population (Census block assignment, data/processed/districts/sld_crosswalk.parquet, county targets)
        lies in counties of one CBSA (2023-07 OMB delineation, validation/experiments/e120/delineations.json) that has
        Indeed metro readings; other districts show their state's readings only.
Usage:  uv run python -m pipeline.sentiment.panel
"""

from __future__ import annotations

import datetime as dt
import json
import math
import re
import sys
from pathlib import Path
from urllib.parse import unquote

from pipeline.http import sha256_of
from pipeline.sentiment import series as S
from pipeline.sentiment.acquire import ARTICLES, OUT as DATA, load_sources

ROOT = Path(__file__).resolve().parents[2]
OUTF = ROOT / "app" / "public" / "pulse" / "pulse.json"
LABEL = "Context only — not used in the forecast"
USED = {"indeed_hiring_lab": False, "nyfed_sce": False, "census_household_pulse": False, "wikimedia_pageviews": False}


def masked() -> dict[str, str]:
    return {s["fips"]: s["abbr"] for s in json.loads((ROOT / "validation" / "no_inspection.json").read_text())["states"]}


def r(x: float | None, n: int = 1) -> float | None:
    return None if x is None else round(x, n)


def year_ago(series: list[tuple[str, float]]) -> tuple[str, float, float | None]:
    date, v = series[-1]
    d = dt.date.fromisoformat(date)
    prior = dict(series).get((d - dt.timedelta(days=364)).isoformat())
    return date, v, (None if prior is None else v - prior)


def views_12m(ser: dict[str, int], last: str) -> tuple[str | None, int | None, float | None]:
    """Views over the 12 months to `last` (the vintage's last complete month, so a series whose final months the API
    left out, zero views, is not shifted) and the change against the 12 months before."""
    if not ser:
        return None, None, None
    y, m = int(last[:4]), int(last[5:7])
    keys = [f"{y + (m - k - 1) // 12}-{(m - k - 1) % 12 + 1:02d}" for k in range(24)]
    cur = sum(ser.get(k, 0) for k in keys[:12])
    prev = sum(ser.get(k, 0) for k in keys[12:])
    return last, cur, (None if prev == 0 else 100 * (cur / prev - 1))


CLEAN_SHARE = 0.95
CHAMBERS = {"sldl": "house", "sldu": "senate"}


def district_metros(states: list[str], metro_codes: set[str]) -> dict[str, dict[str, dict[str, str]]]:
    """state FIPS -> chamber -> district id -> CBSA code, for districts that map cleanly (module header)."""
    import polars as pl
    dl = json.loads((ROOT / "validation" / "experiments" / "e120" / "delineations.json").read_text())
    cb = dl["vintages"]["2023-07"]
    xw = pl.read_parquet(ROOT / "data" / "processed" / "districts" / "sld_crosswalk.parquet",
                         columns=["state_fips", "chamber", "district", "is_unassigned", "target_type", "target_geoid", "share_of_district"])
    xw = xw.filter((pl.col("target_type") == "county") & pl.col("state_fips").is_in(states) & ~pl.col("is_unassigned"))
    out: dict[str, dict[str, dict[str, str]]] = {}
    share: dict[tuple, dict[str, float]] = {}
    for s, ch, d, g, w in xw.select("state_fips", "chamber", "district", "target_geoid", "share_of_district").iter_rows():
        if ch in CHAMBERS:
            m = share.setdefault((s, CHAMBERS[ch], d), {})
            k = cb.get(g, "none")
            m[k] = m.get(k, 0.0) + w
    for (s, ch, d), m in share.items():
        code, w = max(m.items(), key=lambda kv: kv[1])
        if code in metro_codes and w >= CLEAN_SHARE:
            out.setdefault(s, {}).setdefault(ch, {})[d] = code
    return out


def build() -> dict:
    mk = masked()
    srcs = load_sources()
    arts = json.loads(ARTICLES.read_text())
    ind, sce, wiki, pul = S.indeed(), S.sce(), S.wiki(), S.pulse()
    names = {f: v["title"] for f, v in arts["states"].items()}
    usps = {f: v["usps"] for f, v in arts["states"].items()}
    # Household Pulse: last period per state, both tables pooled
    last_key = max((r_["dates"][1], r_["key"]) for r_ in pul["rows"] if r_["dates"])[1]
    pulse_last: dict[str, dict] = {}
    for row in pul["rows"]:
        if row["key"] == last_key and row["wording"] == "caught_up":
            e = pulse_last.setdefault(row["state"], {"yes": 0.0, "no": 0.0, "dates": row["dates"]})
            e["yes"] += row["yes"]
            e["no"] += row["no"]
    wlast = max(m for ser in wiki["series"].values() for m in ser)  # the vintage's last complete month
    sce_month = max(m for ser in sce["region_monthly"].values() for m in ser)
    states = []
    for f in sorted(names):
        if f in mk:
            continue
        row = {"fips": f, "abbr": usps[f], "name": names[f].replace(" (U.S. state)", "").replace(" (state)", ""), "region": S.REGION[f], "readings": {}}
        if f in ind["states"]:
            d, v, ch = year_ago(ind["states"][f])
            row["readings"]["job_postings"] = {"value": r(v), "change_1y_points": r(ch), "date": d, "source": "indeed_hiring_lab"}
        rv = sce["region_monthly"][S.REGION[f]].get(sce_month)
        row["readings"]["expected_home_price_change"] = {"value": r(rv), "date": sce_month, "scope": f"Census region ({S.REGION[f]})", "source": "nyfed_sce"}
        p = pulse_last.get(f)
        if p and p["yes"] + p["no"] > 0:
            row["readings"]["behind_on_housing_payments"] = {"value": r(100 * p["no"] / (p["yes"] + p["no"])), "date": f"{p['dates'][0]} to {p['dates'][1]}",
                                                             "note": "one survey cycle, the last (survey ended September 2024); shown without a standard error; adults who did not report are left out", "source": "census_household_pulse"}
        last, cur, ch = views_12m(wiki["series"].get(f"state:{f}", {}), wlast)
        if cur is not None:
            row["readings"]["article_views"] = {"value": cur, "change_pct": r(ch), "date": f"12 months to {last}", "source": "wikimedia_pageviews"}
        states.append(row)
    bad = set(mk.values())
    metros = []
    for code, m in sorted(ind["metros"].items(), key=lambda kv: kv[1]["title"]):
        st_codes = set(re.findall(r"\b([A-Z]{2})\b", m["title"].split(",")[-1]))
        if st_codes & bad or not m["series"]:
            continue
        d, v, ch = year_ago(m["series"])
        row = {"cbsa": code, "name": m["title"], "readings": {"job_postings": {"value": r(v), "change_1y_points": r(ch), "date": d, "source": "indeed_hiring_lab"}}}
        last, cur, chv = views_12m(wiki["series"].get(f"metro:{code}", {}), wlast)
        if cur is not None:
            row["readings"]["article_views"] = {"value": cur, "change_pct": r(chv), "date": f"12 months to {last}", "source": "wikimedia_pageviews",
                                                "article": arts["metros"][code]["title"]}
        metros.append(row)
    nat = {}
    d, v, ch = year_ago(ind["national"])
    nat["job_postings"] = {"value": r(v), "change_1y_points": r(ch), "date": d, "source": "indeed_hiring_lab"}
    nm = max(sce["national_monthly"])
    nat["expected_home_price_change"] = {"value": r(sce["national_monthly"][nm]), "date": nm, "source": "nyfed_sce"}
    hy = max(sce["housing_annual"]["median_prob_buying_3y"])
    nat["probability_of_buying_3y"] = {"value": r(sce["housing_annual"]["median_prob_buying_3y"][hy]), "date": f"SCE Housing Survey {hy}", "source": "nyfed_sce"}
    for g, label in (("topic:housing_stress", "stress_article_views"), ("topic:housing_demand", "demand_article_views")):
        tot: dict[str, int] = {}
        for k in wiki["groups"].get(g, []):
            for mo, n in wiki["series"][k].items():
                tot[mo] = tot.get(mo, 0) + n
        last, cur, ch = views_12m(tot, wlast)
        nat[label] = {"value": cur, "change_pct": r(ch), "date": f"12 months to {last}", "source": "wikimedia_pageviews",
                      "articles": [unquote(k.split(":", 2)[2]).replace("_", " ") for k in wiki["groups"].get(g, [])]}
    if pulse_last.get("US"):
        p = pulse_last["US"]
        nat["behind_on_housing_payments"] = {"value": r(100 * p["no"] / (p["yes"] + p["no"])), "date": f"{p['dates'][0]} to {p['dates'][1]}",
                                             "note": "one survey cycle, the last (survey ended September 2024); shown without a standard error; adults who did not report are left out", "source": "census_household_pulse"}
    sources = {}
    for sid in USED:
        vdir = DATA / sid / json.loads((DATA / sid / "latest.json").read_text())["vintage"]
        sources[sid] = {"publisher": srcs[sid]["publisher"], "attribution": srcs[sid]["attribution"], "terms": srcs[sid]["terms_url"],
                        "vintage": vdir.name, "manifest_sha256": sha256_of(vdir / "manifest.json"), "used_in_forecast": USED[sid]}
    sources["nyfed_sce"]["attribution_in_file"] = ("Source: Survey of Consumer Expectations, © 2013-26 Federal Reserve Bank of New York (FRBNY). The SCE data are available "
                                                   "without charge at www.newyorkfed.org and may be used subject to license terms posted there. FRBNY disclaims any "
                                                   "responsibility or legal liability for this analysis and interpretation of Survey of Consumer Expectations data.")
    app_states = [s["fips"] for s in json.loads((ROOT / "app" / "bundles.config.json").read_text())["states"] if s["fips"] not in mk]
    dmap = district_metros(app_states, {m["cbsa"] for m in metros})
    return {"label": LABEL, "decision_record": "D-193",
            "about": "Current readings from four open sources, shown for context. None of them changes any estimate in Glassbox unless a pre-registered test "
                     "adopts it (track A, E-146 to E-150). Readings are as published, except changes over a year and shares computed here (labelled).",
            "masked_states_excluded": sorted(mk.values()), "units": {
                "job_postings": "Indeed Job Postings Index, seasonally adjusted, 1 Feb 2020 = 100; change in index points over about one year",
                "expected_home_price_change": "median expected change in home prices over the next 12 months, percent (SCE, monthly)",
                "behind_on_housing_payments": "percent of adults in renter or mortgaged-owner households not caught up on last month's payment (computed from HPS Housing Tables 1a and 1b)",
                "article_views": "English Wikipedia page views of the article, last 12 complete months; change versus the 12 months before, percent. Views fell in every state shown over this window, a platform-wide decline rather than a local signal",
                "probability_of_buying_3y": "median reported percent chance of buying a home within three years (SCE Housing Survey)"},
            "national": nat, "states": states, "metros": metros, "sources": sources,
            "district_metros": {"rule": f"a district shows a metro only when at least {int(CLEAN_SHARE * 100)}% of its population lies in one metro's counties "
                                        "(2023 OMB delineation, Census block populations)", "by_state": dmap}}


def main() -> int:
    doc = build()
    OUTF.parent.mkdir(parents=True, exist_ok=True)
    OUTF.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    print(f"{OUTF.relative_to(ROOT)}: {len(doc['states'])} states, {len(doc['metros'])} metros; {OUTF.stat().st_size} bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
