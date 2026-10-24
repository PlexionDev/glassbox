"""Clause library: split official texts into clauses and tag them (LAW-MOTOR-BUILD.md §3c clause, L3; D-186).

What:   sections()     a bill, session law or chaptered law split at its own section markers ('Sec. 3.', 'SECTION 2.',
                       '§ 6305.', 'Section 603.') into (label, text);
        subsections()  a section split at its top-level subsections ('(1)', '(2)' ... or 'I.', 'II.' ...);
        tag()          reform type, function, parameters and lever for one clause, by the keyword and number rules
                       below (no AI; every rule is listed here and tested);
        clauses_from() all of the above for one document, keeping clauses that carry a housing reform type (and, for
                       documents marked keep_all, every clause).
Why:    The starter-bill generator (L4) picks clauses by state, reform type and function, and every clause keeps its
        provenance (document, section, state, year, enacted or not).
Inputs: the document's running text (whitespace-normalised, as stored in the snapshot). Output: clause dicts (no
        provenance; the caller adds it). A clause's text is always an exact substring of the document text.
"""

from __future__ import annotations

import re

from pipeline import no_inspection

# Reform types (schema reform_type), first match wins; patterns are case-insensitive.
REFORM_RULES: list[tuple[str, str]] = [
    ("adu", r"accessory dwelling|accessory residential unit|\bADUs?\b"),
    ("single_stair", r"single[- ]exit|single stairway|one exit stairway|single means of egress"),
    ("manufactured_modular", r"manufactured hom|manufactured housing|modular (home|housing|dwelling)|mobile home"),
    ("occupancy_limits", r"occupancy limit|unrelated (individuals|persons)|familial relationship|live together in a single dwelling"),
    ("missing_middle", r"middle housing|cottage (housing|cluster)|duplex|triplex|quadplex|fourplex|cottage cluster|townhouse|units per lot|two[- ]family"),
    ("lot_size", r"minimum lot (size|area)|lot size|lot area"),
    ("commercial_to_residential", r"(zoned|zone|area|district)s? (zoned )?for commercial use|commercial (zone|district|property|building)|office (building|space)|adaptive reuse"),
    ("parking", r"off-street parking|parking (space|spot|stall|requirement|minimum|mandate|ratio)s?|required parking|(require|provide|additional) (any )?parking"),
    ("permit_deadlines", r"deemed approved|within \d+ (calendar |business )?days|days after (the )?(receipt|submission|filing)|shot clock"),
    ("third_party_review", r"third[- ]party review|private (plan )?review|licensed (design )?professional (may )?review"),
    ("fees", r"impact fee|permit fee|fees? (charged|imposed)|connection (fee|charge)|tap fee"),
    ("institutional_land", r"religious (organization|institution|land)|faith-based|nonprofit (land|property)"),
    ("lot_size", r"\blot splits?\b|split(ting)? (a|the) lot"),
]

# Function (schema function), first match wins.
FUNCTION_RULES: list[tuple[str, str]] = [
    ("define", r"\A\s*(§ ?\d+(\.\d+)? ?\.\s*Definitions\.|Section \d+(\.\d+)?\. Definitions\.)|\A\s*(Sec\. \S+\s+)?(\([a-zA-Z0-9]+\)\s*|[IVX]+\.\s*)*(As used in|For (the )?purposes of|[\"“][^\"”]{2,60}[\"”],? (means|includes)\b|[\"“][^\"”]{2,60}\.[\"”] )"),
    ("deadline", r"within \d+ (calendar |business )?days|deemed approved|no later than|not later than|by (January|February|March|April|May|June|July|August|September|October|November|December) \d"),
    ("fee_cap", r"\bfees?\b[^.]{0,120}(may not exceed|shall not exceed|not more than|limited to)"),
    ("enforcement", r"\bpenalt|civil action|attorney'?s? fees|cause of action|injunct|enforce"),
    ("preempt", r"\b(may not|shall not|must not|prohibited from|is prohibited|may not be required|notwithstanding)\b"),
    ("grant", r"\b(shall (allow|permit|authorize)|must (allow|permit|authorize|provide by ordinance)|permitted use|by right|shall be allowed|is allowed|are allowed|may (build|construct|develop))\b"),
    ("limit", r"\bmay (require|impose|establish|adopt|limit|regulate|apply)\b|reasonable (standards|regulations)"),
]

# Lever library entries (levers/<id>.yaml) by reform type: a pointer to documentation, not a model input.
LEVERS = {"adu": "adu_by_right", "missing_middle": "missing_middle", "lot_size": "min_lot_size_caps", "parking": "parking_minimums",
          "permit_deadlines": "permit_shot_clocks", "third_party_review": "third_party_review", "commercial_to_residential": "commercial_land_by_right",
          "single_stair": "single_stair", "manufactured_modular": "manufactured_housing", "occupancy_limits": "occupancy_coliving",
          "institutional_land": "institutional_land", "fees": "impact_fees"}

WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
NUM = r"(\d[\d,]*(?:\.\d+)?|one|two|three|four|five|six|seven|eight|nine|ten)"
PARAM_RULES: list[tuple[str, str]] = [
    ("square_feet", NUM + r"\s*(?:square feet|sq\.? ?ft)"),
    ("units", r"(?:at least |up to |no fewer than |no more than )?" + NUM + r" (?:dwelling |residential |housing )?units\b"),
    ("days", NUM + r" (?:calendar |business )?days\b"),
    ("percent", NUM + r"(?: percent|%)"),
    ("population", r"population of (?:at least |more than |less than )?" + NUM),
    ("stories", NUM + r" stor(?:y|ies)\b"),
    ("feet", NUM + r" feet\b(?! square)"),
    ("miles", r"(one-quarter|one-half|" + NUM[1:-1] + r") miles?\b"),
    ("dollars", r"\$\s?(\d[\d,]*(?:\.\d+)?)"),
]


def _num(s: str) -> float | str:
    s = s.lower().replace(",", "")
    if s in WORDS:
        return WORDS[s]
    try:
        v = float(s)
        return int(v) if v.is_integer() else v
    except ValueError:
        return s


LABEL = {"pa_title": "§ ", "pa_mpc": "Section ", "or": "Section ", "wa": "Sec. ", "me": "Sec. ", "nh": "Sec. "}
SECTION_MARKERS = {
    "wa": r"(?:NEW SECTION\.\s+)?Sec\. (\d+)\.\s",
    "or": r"SECTION (\d+[a-z]?)\.\s",
    "me": r"Sec\. ([A-Z]?-?\d+)\.\s",
    "pa_title": r"§ ?(\d+(?:\.\d+)?) ?\.\s",
    "pa_mpc": r"Section (\d+(?:\.\d+)?(?:-[A-Z])?)\.\s",
    # New Hampshire bills: '1 Accessory Dwelling Units. Amend RSA 674:72 ...' (number, short heading, full stop), at
    # the start of the body or after a sentence or list break. A chaptered final version numbers its sections
    # '<chapter>:<n>' (pipeline/law/nh.py adds that marker per chapter, so an RSA section number is never one).
    "nh": r"(?:^|(?<=[.:]\s))(\d{1,3}) (?=[A-Z][^.]{1,300}?\.\s)",
    "single": None,
}


def sections(text: str, style: str) -> list[tuple[str, str]]:
    """(label, text) per section. style 'single' = the whole text is one section (a code section page)."""
    rx = SECTION_MARKERS[style]
    if rx is None:
        return [("", text)]
    ms = list(re.finditer(rx, text))
    out = []
    for i, m in enumerate(ms):
        end = ms[i + 1].start() if i + 1 < len(ms) else len(text)
        out.append((m.group(1), text[m.start():end].strip()))
    return out


def subsections(text: str) -> list[tuple[str, str]]:
    """Top-level subsections '(1)', '(2)', ... (numbers must run 1, 2, 3 in order), else roman 'I.', 'II.', ...;
    none found: the whole section."""
    # A marker counts only at the start of the text or right after a sentence or list break ('. ', ': ', '; '), so a
    # reference such as "subsection (3) of this section" never splits a clause (an en dash, as after an RSA heading,
    # also counts).
    # Renumbered markers in amended text ('(((2))) (3)', '[(2)] (3)') also count, and '(2)(a)' opens subsection (2).
    for kind, mk in (("num", lambda k: rf"(?:^|(?<=[.:;–)\]-]\s)|(?<=[.:;-]))\({k}\)(?=\s|\()"), ("roman", lambda k: rf"(?:^|(?<=[.:;–]\s)){ROMAN[k]}\.\s")):
        starts, k, pos = [], 1, 0
        while k < len(ROMAN) - 1:
            # the next number, or the one after it (amended text renumbers: '(((2))) (3)' strikes 2 and inserts 3)
            hits = [(m, n) for n in (k, k + 1) if (m := re.compile(mk(n)).search(text, pos))]
            if not hits:
                break
            m, n = min(hits, key=lambda h: h[0].start())
            starts.append((str(n) if kind == "num" else ROMAN[n], m.start()))
            pos, k = m.end(), n + 1
        if len(starts) >= 2:
            # A '(1)' nested under an '(a)' is not a top-level subsection: keep the section whole.
            if kind == "num" and re.search(r"(?:^|[.:;]\s)\(a\)\s", text[:starts[0][1]]):
                break
            out = []
            intro = text[:starts[0][1]].strip()
            if len(intro) >= 40:
                out.append(("intro", intro))
            for i, (lab, st) in enumerate(starts):
                end = starts[i + 1][1] if i + 1 < len(starts) else len(text)
                out.append((lab, text[st:end].strip()))
            return out
    return [("", text)]


ROMAN = ["", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII", "XIII", "XIV", "XV", "XVI", "XVII", "XVIII", "XIX", "XX"]


def tag(text: str) -> dict:
    """Reform type, function, parameters and lever of one clause."""
    reform = next((t for t, rx in REFORM_RULES if re.search(rx, text, re.I)), "other")
    function = next((f for f, rx in FUNCTION_RULES if re.search(rx, text, re.I | re.M)), "other")
    params: dict[str, list] = {}
    for name, rx in PARAM_RULES:
        vals = []
        for m in re.finditer(rx, text, re.I):
            v = _num(m.group(1))
            if v not in vals:
                vals.append(v)
        if vals:
            params[name] = vals[:6]
    return {"reform_type": reform, "function": function, "parameters": params, "lever": LEVERS.get(reform)}


MIN_CHARS, MAX_CHARS = 40, 4000


def clauses_from(text: str, style: str, keep_all: bool = False) -> list[dict]:
    """Clauses of one document: [{label, text, reform_type, function, parameters, lever}]. A section longer than
    MAX_CHARS without subsections is kept whole (the text stays verbatim)."""
    out = []
    for slab, stext in sections(text, style):
        for ulab, utext in subsections(stext):
            if len(utext) < MIN_CHARS:
                continue
            t = tag(utext)
            if t["reform_type"] == "other" and not keep_all:
                continue
            label = (f"{LABEL.get(style, 'Sec. ')}{slab}" if slab else "") + (f"({ulab})" if ulab and ulab.isdigit() else f", {ulab}" if ulab else "")
            rec = {"label": label.strip(", ") or "whole section", "text": utext, **t}
            if len(utext) > MAX_CHARS:
                rec["split_note"] = f"long clause ({len(utext):,} characters): its subsections could not be separated by the rules; split by hand before reuse"
            out.append(rec)
    return out


def masked() -> set[str]:
    """D-157 states (validation/no_inspection.json, read each call; lifted D-284): model outputs only; law text may be collected."""
    return {s["abbr"] for s in no_inspection.rule()["states"]}


def records(jur: str, source_id: str, section_prefix: str, text: str, style: str, year: int, enacted: bool, provenance: dict,
            keep_all: bool = False, note: str | None = None) -> list[dict]:
    """Clause records (schema clause) for one source record. `source_id` is the snapshot record the text comes from;
    `provenance` is that record's (copied, with a clause note). Masked states get no lever mapping (D-157)."""
    out = []
    is_masked = jur in masked()
    for c in clauses_from(text, style, keep_all):
        label = f"{section_prefix} {c['label']}".strip() if c["label"] != "whole section" or not section_prefix else section_prefix
        rec = {"id": f"{source_id}:{label}", "text": c["text"], "source": source_id, "section": label, "jurisdiction": jur, "year": year,
               "enacted": enacted, "reform_type": c["reform_type"], "function": c["function"], "parameters": c["parameters"],
               "lever": None if is_masked else c["lever"],
               "provenance": {**provenance, "confidence": "derived_from_official_text",
                              "confidence_note": "text verbatim from the source record; reform type, function, parameters and lever by the rules in pipeline/law/clauses.py" + (f"; {note}" if note else "")}}
        if is_masked:
            rec["lever_note"] = "no lever mapping: D-157 no-inspection state (model outputs masked until the fresh cases are scored)"
        if "split_note" in c:
            rec["split_note"] = c["split_note"]
        out.append(rec)
    seen: dict[str, int] = {}
    for r in out:  # ids unique within a source
        n = seen.get(r["id"], 0)
        seen[r["id"]] = n + 1
        if n:
            r["id"] += f"#{n + 1}"
    return out
