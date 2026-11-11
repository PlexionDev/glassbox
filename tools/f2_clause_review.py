"""E-192 residential clause amendment (coordinator ruling 2026-11-11): from the value lists alone, no counts.
Reads validation/accuracy/e192/code_maps.json (after lane U/F's tightened codemap), excludes every taken value that
names a non-single-dwelling use, rewrites the clause, and writes the full included/excluded list with the rule that
placed each value to validation/accuracy/e192/residential_clause_review.json (D-393).
Usage:  after `tools/f2_room_counts.py codemap` for MN and NC: uv run --frozen python tools/f2_clause_review.py"""
import hashlib, json, re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CM = ROOT / "validation/accuracy/e192/code_maps.json"
OUT = ROOT / "validation/accuracy/e192/residential_clause_review.json"
RULES = [  # (rule id, what it names, pattern); applied to values the D-391 rules (as tightened by lane U/F) took
 ("X1_multi_unit", "two or more units, multifamily, duplex, triplex, apartment", r"\b(mfr|multi|duplex|dup|triplex|quad|apart|apt|[2-9][ -]?(unit|family|fam)|two|three|four)\w*"),
 ("X2_condominium_attached", "condominium, townhouse, attached or row housing", r"\b(cond|condo|condominium|twn|town ?h|townhome|attached|row ?house|patio home|zero lot)\w*"),
 ("X3_commercial", "commercial, office, industrial, retail (RET), marina, restaurant", r"\b(comm\b|comm land|comm/|com/|commercial|office|industrial|retail|marina|restaurant|business|ret\()\w*"),
 ("X4_institutional", "institutional, charitable, church, school, college, dormitory, cemetery, hospital, public or exempt", r"\b(institution|charitable|church|school|college|dormitory|cemetery|hospital|public|exempt|government)\w*"),
 ("X5_seasonal_recreational", "seasonal, recreational, camping, cabin, resort, short-term rental", r"\b(seas|seasonal|rec|recreation|recreational|camping|camp|cabin|short term|resort)\w*"),
 ("X6_manufactured_park", "mobile or manufactured home park, trailer", r"\b(mh park|mobile|manufactured|trailer)\w*"),
 ("X8_vacant_land", "vacant or unimproved land, V Land, VAC", r"\b(vacant|vac|v land|unimproved|land only)\b"),
 ("X7_mixed_other", "mixed or other non-single-dwelling use named with the dwelling (airport, utility, manure pits, converted, industrial land, boarding or rooming house, club or boat house, boat slips, common area, not livable, an unspecified other property class)", r"\b(mixed|airport|utility|manure|converted|indust|boarding|rooming|club ?house|boat ?house|boat slip|common|not livable|other propert)\w*"),
]

ZONE_PREFIX = re.compile(r"^\S+(?: \S+)? (?=\d\d-[A-Z]+-CONST\()")  # NC: '<zoning district> 01-SFR-CONST(...)': the zone is not the use


def classify(v):
    u = ZONE_PREFIX.sub("", v)  # rules read the use part only, so a house in a multifamily or commercial zone is kept
    for rid, _, pat in RULES:
        if re.search(pat, u, re.I):
            return rid
    return None

doc = json.loads(CM.read_text())
review = {"what": "E-192 residential clause amendment (coordinator ruling, 2026-11-11; D-393): every use value the codemap rules took, kept or excluded by the rule that placed it; decided from the layers' value lists alone, no count read",
          "code_maps_before_sha256": hashlib.sha256(CM.read_bytes()).hexdigest(),
          "rules": [{"id": r, "excludes": w, "pattern": p} for r, w, p in RULES], "states": {}}
q = lambda v: "'" + v.replace("'", "''") + "'"
for st, m in doc["states"].items():
    inc, exc = [], []
    for v in m["residential_values"]:
        rid = classify(v)
        (exc if rid else inc).append({"value": v, "rule": rid or "K1_single_dwelling: taken by the codemap rules and names no excluded use"})
    review["states"][st] = {"included": inc, "excluded": exc,
                            "not_taken_by_codemap": {"count": len(m["other_values"]), "rule": "codemap rules (D-391 as tightened by lane U/F): not single-family residential; listed in code_maps.json other_values"}}
    keep = [x["value"] for x in inc]
    m["residential_values"] = keep
    m["other_values"] = sorted(set(m["other_values"]) | {x["value"] for x in exc})
    m["residential_clause"] = f"{m['use_field']} IN ({', '.join(q(v) for v in keep)})"
    m["amendment"] = "D-393 residential clause review: see validation/accuracy/e192/residential_clause_review.json"
    print(st, "kept", len(inc), "excluded", len(exc))
CM.write_text(json.dumps(doc, indent=1) + "\n")
review["code_maps_after_sha256"] = hashlib.sha256(CM.read_bytes()).hexdigest()
OUT.write_text(json.dumps(review, indent=1, ensure_ascii=False) + "\n")
