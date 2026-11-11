# Writes the freeze-5 app fixture bundles (synthetic numbers, fixture: true) to tests/app/fixtures/f5/bundles/pa.
import json, os, sys, hashlib
OUT = sys.argv[1]
def w(p, d):
    p = os.path.join(OUT, p); os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as f: json.dump(d, f, indent=1, sort_keys=False); f.write("\n")
def h(*a):
    return int(hashlib.sha256("|".join(map(str, a)).encode()).hexdigest()[:8], 16) / 0xFFFFFFFF
def trio(c, spread=0.3):
    return {"p10": int(round(c * (1 - spread))), "p50": int(round(c)), "p90": int(round(c * (1 + spread)))}
def strio(s):
    return {"p10": round(max(0, s * 0.6), 4), "p50": round(s, 4), "p90": round(min(1, s * 1.4), 4)}
FIX = "tests/app/fixtures/f5 (synthetic)"
MUNIS = [
    {"id": "4200361000", "name": "Pittsburgh city", "county": "42003", "house": ["019"], "senate": ["042"]},
    {"id": "4200300724", "name": "Aleppo township", "county": "42003", "house": ["012"], "senate": ["037"]},
    {"id": "4200100116", "name": "Abbottstown borough", "county": "42001", "house": ["193"], "senate": ["033"]},
    {"id": "4200102928", "name": "Arendtsville borough", "county": "42001", "house": ["193"], "senate": ["033"]},
]
AREAS = [("state", "42", "Pennsylvania", 3_000_000), ("county", "42003", "Allegheny County", 250_000), ("county", "42001", "Adams County", 30_000),
         ("house", "012", "State House District 12", 15_000), ("senate", "037", "State Senate District 37", 60_000)] + \
        [("municipality", m["id"], m["name"], 90_000 if m["id"] == "4200361000" else 3_000) for m in MUNIS]
BILLS = {"hb2186": {"name": "HB 2186", "kind": "adu"}, "sb1346": {"name": "SB 1346", "kind": "adu"}, "hb2185": {"name": "HB 2185", "kind": "middle"}, "hb2155": {"name": "HB 2155", "kind": "adu"}}
SETTINGS = {"hb2186": ["official", "adu_min_800"], "sb1346": ["official"], "hb2185": ["official", "mm_u3_market"], "hb2155": ["official"]}
STEP_BASIS = {"q2": "proxy", "room": "modelled", "q4": "proxy", "q5": "judgment", "q7": "proxy", "q8": "judgment"}
w("funnel_geo/index.json", {
    "schema_version": "f5-funnel-geo-1", "fixture": True, "decision": "D-392", "draws": 5000, "seed": 20261110,
    "run": {"path": "fixture/run_42.json", "run_id": "fixture-run", "sha256": "0" * 64},
    "bills": BILLS,
    "settings": {"official": {"lever_run": None}, "adu_min_800": {"lever_run": "adu_min_800"}, "mm_u3_market": {"lever_run": "mm_u3_market"}},
    "steps": ["q2", "room", "q4", "q5", "q7", "q8"],
    "areas": {"state": ["42"], "county": ["42003", "42001"], "house": ["012"], "senate": ["037"], "municipality": MUNIS},
})
def block(kind, aid, base, bill, key):
    pit = aid == "4200361000"
    reach = "reached"
    if pit and bill == "sb1346": reach = "not_reached"
    elif pit and bill == "hb2185": reach = "uncertain"
    elif kind in ("state", "county") and aid in ("42", "42003") and bill == "sb1346": reach = "partly_reached"
    hpl = {"min": 1, "max": 2 if key == "adu_min_800" else 1} if BILLS[bill]["kind"] == "adu" else {"min": 2, "max": 3 if key == "mm_u3_market" else 4}
    lots = 0 if reach == "not_reached" else base * (0.55 + 0.2 * h(aid, bill))
    lots_left = lots
    steps = {}
    for s in ["q2", "room", "q4", "q5", "q7", "q8"]:
        applies = not (s == "q7" and BILLS[bill]["kind"] == "adu")
        share = 0 if not applies else {"q2": 0.04, "room": 0.3, "q4": 0.03, "q5": 0.01, "q7": 0.12, "q8": 0.02}[s] * (0.8 + 0.4 * h(aid, s))
        rem = lots_left * share
        lots_left -= rem
        st = {"applies": applies, "share": strio(share), "removed": trio(rem), "basis": STEP_BASIS[s], "county_rate": kind != "county" and kind != "state", "source": f"{FIX} funnel_geo/{kind}/{aid}.json#/bills/{bill}/settings/{key}/fits/steps/{s}"}
        if not applies: st["why_not_applied"] = "Accessory homes use the house's own sewer or septic connection, so this step keeps every lot."
        steps[s] = st
    hp = (hpl["min"] + hpl["max"]) / 2
    ptr = f"{FIX} funnel_geo/{kind}/{aid}.json#/bills/{bill}/settings/{key}"
    b = {"reach": reach, "homes_per_lot": hpl,
         "unlocked": {"lots": trio(lots, 0.08), "homes": trio(lots * hp, 0.08), "source": ptr + "/unlocked"},
         "fits": {"lots": trio(lots_left, 0.25), "homes": trio(lots_left * hp, 0.25), "source": ptr + "/fits", "steps": steps},
         "likely_built": {"homes": trio(0 if reach == "not_reached" else lots * 0.004, 0.6), "source": ptr + "/likely_built", "basis": "shared_from_county_by_fits" if kind == "municipality" else "run"}}
    if reach == "uncertain":
        b["other_reading"] = {"label": "If the bill does not reach this city (a question for counsel)", "unlocked": {"lots": trio(0), "homes": trio(0), "source": ptr + "/other_reading/unlocked"}, "fits": {"lots": trio(0), "homes": trio(0), "source": ptr + "/other_reading/fits"}}
    return b
for kind, aid, name, base in AREAS:
    d = {"schema_version": "f5-funnel-geo-1", "kind": kind, "id": aid, "name": name}
    if kind == "municipality": d["county"] = next(m["county"] for m in MUNIS if m["id"] == aid)
    if kind in ("house", "senate"): d["split_municipalities"] = 2
    d["bills"] = {b: {"settings": {k: block(kind, aid, base, b, k) for k in SETTINGS[b]}} for b in BILLS}
    w(f"funnel_geo/{kind}/{aid}.json", d)
    # pencils
    places = {"state": 2560, "county": 130 if aid == "42003" else 34, "house": 6, "senate": 18, "municipality": 1}[kind]
    blds = int(base * 0.0004 * (0.5 + h(aid, "obs")))
    pd = {"schema_version": "f5-pencils-1", "kind": kind, "id": aid, "name": name,
          "observed": {"buildings": blds, "homes": blds * 3 - (blds // 4), "places_with_any": min(places, max(0 if blds == 0 else 1, int(places * 0.4))), "places_total": places, "covered": True,
                       "source": f"{FIX} pencils/{kind}/{aid}.json#/observed"},
          "modelled": {"bills": {b: {"settings": {k: {"share": strio(0.2), "lots": trio(base * 0.1), "homes": trio(base * 0.12), "source": f"{FIX} pencils/{kind}/{aid}.json#/modelled/bills/{b}/settings/{k}"} for k in SETTINGS[b]}} for b in BILLS}}}
    if kind == "municipality" and aid == "4200102928":
        pd["observed"].update({"buildings": 0, "homes": 0, "places_with_any": 0})
    w(f"pencils/{kind}/{aid}.json", pd)
    # lenses
    def result(policy, key):
        col = ["green", "yellow", "red"]
        pick = lambda *a: col[int(h(aid, policy, key, *a) * 3) % 3]
        strip = [{"lens": l, "outcome": pick(l), "basis": "full", "fragile": False} for l in ["rules", "site", "market"]]
        strip += [{"lens": l, "outcome": pick(l), "basis": "limited", "basis_label": "limited: does not test whether the building pays", "fragile": False} for l in ["money", "builder"]]
        if kind == "municipality": strip[2]["basis"] = "county_value"; strip[2]["basis_label"] = "county value"
        checks = [
            {"lens": "rules", "id": "rules.parking", "label": "Parking required per home", "outcome": strip[0]["outcome"], "value": 0.5, "units": "spaces per home", "band": "Half a space per home or less.", "source": "packages/lenses/thresholds.yaml rules.parking", "used": True},
            {"lens": "site", "id": "site.lot_fit", "label": "Lots with room for the building type", "outcome": strip[1]["outcome"], "value": 0.83, "units": "share", "band": "At least 80% of the reference place's lot room.", "source": "packages/lenses/thresholds.yaml site.lot_fit", "used": True, "county_value": kind == "municipality"},
            {"lens": "market", "id": "market.absorption", "label": "Share of added homes the market absorbs", "outcome": strip[2]["outcome"], "value": 0.94, "units": "share", "band": "92% or more absorbed.", "source": "packages/lenses/thresholds.yaml market.absorption", "used": True, "county_value": kind == "municipality"},
            {"lens": "money", "id": "money.buyer_affordability", "label": "Buyers who can afford the new home", "outcome": strip[3]["outcome"], "value": 0.31, "units": "share of households", "band": "A quarter of households or more.", "source": "packages/lenses/thresholds.yaml money.buyer_affordability", "used": True},
            {"lens": "money", "id": "money.dscr", "label": "Rent covers the loan payments", "outcome": "not_used", "value": None, "units": "ratio", "band": "Debt coverage of 1.25 or more.", "source": "packages/lenses/thresholds.yaml money.dscr", "used": False, "not_used_reason": "Needs the building-economics layer, which has not passed its registered test (E-193)."},
            {"lens": "builder", "id": "builder.value_gap", "label": "Value of a new home against its cost", "outcome": strip[4]["outcome"], "value": 1.08, "units": "ratio", "band": "Value at least 1.05 times cost.", "source": "packages/lenses/thresholds.yaml builder.value_gap", "used": True},
            {"lens": "builder", "id": "builder.margin", "label": "Builder margin over the hurdle", "outcome": "not_used", "value": None, "units": "share", "band": "Margin above zero.", "source": "packages/lenses/thresholds.yaml builder.margin", "used": False, "not_used_reason": "Needs the building-economics layer, which has not passed its registered test (E-193)."},
        ]
        reds = [s["lens"] for s in strip if s["outcome"] == "red"]
        bn = {"lens": reds[0], "text": f"Bottleneck: {reds[0].capitalize()}, the earliest lens that reads as a barrier."} if reds else {"lens": None, "text": "No lens reads as a barrier here."}
        return {"strip": strip, "bottleneck": bn, "checks": checks}
    LP = {"hb2186": ["official", "adu_min_800"], "sb1346": ["official"], "hb2185": ["official"], "hb2155": ["official"], "middle": ["official"]}
    w(f"lenses/{kind}/{aid}.json", {"schema_version": "f5-lenses-1", "kind": kind, "id": aid, "name": name,
        "results": {p: {"settings": {k: result(p, k) for k in ks}} for p, ks in LP.items()}})
w("pencils/index.json", {"schema_version": "f5-pencils-1", "fixture": True, "status": "not_passed", "registration": "E-193", "tranche": None, "pass_record": None,
    "observed": {"label": "Where small buildings were permitted in the last five years (observed, not a model estimate)", "first_year": 2021, "last_year": 2025, "source": f"{FIX} Census Building Permits Survey place files 2021 to 2025, 2-unit and 3-4-unit buildings"}})
w("lenses/index.json", {"schema_version": "f5-lenses-1", "fixture": True, "register": "lenses-thresholds-v1", "package_version": "fixture", "money_builder_basis": "fallback",
    "results": {"hb2186": {"label": "HB 2186", "settings": ["official", "adu_min_800"]}, "sb1346": {"label": "SB 1346", "settings": ["official"]}, "hb2185": {"label": "HB 2185", "settings": ["official"]},
                "hb2155": {"label": "HB 2155", "settings": ["official"]}, "middle": {"label": "Missing middle benchmark", "settings": ["official"]}}})

# A pass record for the tests of the pass gate (a test builds a "passed" index pointing at it; the shipped fixture index
# above stays not_passed). Resolved against tests/app/fixtures/f5, the fixture repository root.
rec = os.path.join(OUT, "..", "..", "validation", "builder_econ", "fixture", "pass_A.json")
os.makedirs(os.path.dirname(rec), exist_ok=True)
with open(rec, "w") as f: json.dump({"registration": "E-193", "tranche": "A", "pass": True, "fixture": True}, f, indent=1); f.write("\n")
