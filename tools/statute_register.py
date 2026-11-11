"""Build the statute register (D-105) and its readable table.

Input: helper result files (JSON arrays, one object per statute) passed on the
command line, or the committed validation/statute_register.json alone.
Output: validation/statute_register.json and docs/STATUTE-REGISTER.md.

The register records, for each statute a policy lever cites, the primary
source read (URL, retrieval date, SHA-256 of the text), each catalog claim,
what the primary text says, short quoted spans and a verdict. The texts
themselves stay under outputs/statute_texts/ (git-ignored).

    uv run python tools/statute_register.py [helper.json ...]   # rebuild
    uv run python tools/statute_register.py --check            # verify quotes against saved texts
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTER = ROOT / "validation/statute_register.json"
TABLE = ROOT / "docs/STATUTE-REGISTER.md"

VERDICTS = ("verified", "corrected", "not enacted", "not found", "unverified — secondary only")
LEVERS = {
    "commercial_by_right": "1. Housing by right on commercial land (P1)",
    "lot_size_caps": "2. Minimum-lot-size caps / starter homes (P1)",
    "shot_clocks_third_party": "3. Shot clocks and third-party review (P1)",
    "single_stair": "4. Single-stair buildings (P1)",
    "manufactured_modular": "5. Manufactured / modular (P1)",
    "lihtc": "6. LIHTC expansion (P1)",
    "office_conversion": "7. Office-to-residential conversion (P1)",
    "occupancy_coliving": "8. Occupancy limits / co-living (P1)",
    "infrastructure_funds": "9. Infrastructure funds (P1)",
    "rent_stabilization": "10. Rent stabilization (stress scenario)",
    "senior_mobility": "11. Senior mobility: property-tax portability, capital-gains exclusion (lever library, D-130)",
    "adu_bills": "ADU bills (Pennsylvania bill layer, D-092; HB 2186's own run, D-175)",
}
MAX_QUOTE_WORDS = 14
# Worst first: an entry's overall verdict is the worst of its claims' verdicts,
# leaving out claims marked "estimate" (a non-statutory figure quoted beside the law).
SEVERITY = ("not found", "not enacted", "corrected", "unverified — secondary only", "verified")


def words(s: str) -> int:
    return len(s.split())


def validate(entries: list[dict]) -> list[str]:
    errs = []
    ids = set()
    for e in entries:
        i = e.get("id", "?")
        if i in ids:
            errs.append(f"{i}: duplicate id")
        ids.add(i)
        if e.get("lever") not in LEVERS:
            errs.append(f"{i}: unknown lever {e.get('lever')}")
        if e.get("overall_verdict") not in VERDICTS:
            errs.append(f"{i}: overall verdict {e.get('overall_verdict')!r}")
        statutory = [c.get("verdict") for c in e.get("claims", []) if not c.get("estimate")]
        if statutory and all(v in SEVERITY for v in statutory):
            worst = min(statutory, key=SEVERITY.index)
            if e.get("overall_verdict") != worst:
                errs.append(f"{i}: overall verdict {e.get('overall_verdict')!r} is not the worst claim verdict {worst!r}")
        for c in e.get("claims", []):
            if c.get("verdict") not in VERDICTS:
                errs.append(f"{i}: claim verdict {c.get('verdict')!r}")
            if c.get("verdict") == "corrected" and not c.get("correction"):
                errs.append(f"{i}: corrected claim without a correction")
            for q in c.get("quotes", []):
                if words(q.get("text", "")) > MAX_QUOTE_WORDS:
                    errs.append(f"{i}: quote over {MAX_QUOTE_WORDS} words: {q['text'][:40]}")
                if not q.get("section"):
                    errs.append(f"{i}: quote without a section")
        for s in e.get("sources", []):
            for k in ("sha256_raw", "sha256_text"):
                v = s.get(k)
                if v is not None and not re.fullmatch(r"[0-9a-f]{64}", v):
                    errs.append(f"{i}: {k} is not a SHA-256")
    return errs


def norm_quote(s: str) -> str:
    """Typography and whitespace only (a quote keeps its own leading numbers)."""
    s = s.replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
    s = s.replace("\u2014", "-").replace("\u2013", "-")
    return re.sub(r"\s+", " ", s).strip().lower()


def norm(s: str) -> str:
    """A saved text: also drop bill line numbers and join words split at a line-break hyphen."""
    s = s.replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
    s = s.replace("\u00a7", "§").replace("\u2014", "-").replace("\u2013", "-")
    s = re.sub(r"\bp\d+ l\d+:", " ", s)  # PA numbered-line prefixes
    s = re.sub(r"(?m)^\s*\d{1,3}\s+", " ", s)  # bill line numbers
    s = re.sub(r"-[ \t]*\n\s*", "-", s)  # a hyphen at a line break joins the word
    return re.sub(r"\s+", " ", s).strip().lower()


def check(entries: list[dict], root: Path = ROOT) -> list[str]:
    """Each saved file must match its recorded hash, and each quote must occur in a saved text."""
    out = []
    for e in entries:
        texts = []
        for s in e.get("sources", []):
            for path_key, hash_key in (("file", "sha256_raw"), ("text_file", "sha256_text")):
                f = s.get(path_key)
                if not f or not s.get(hash_key):
                    continue
                p = root / f
                if not p.exists():
                    out.append(f"{e['id']}: missing {f} (git-ignored; re-fetch)")
                    continue
                data = p.read_bytes()
                if hashlib.sha256(data).hexdigest() != s[hash_key]:
                    out.append(f"{e['id']}: {f} hash differs from register ({hash_key})")
                if path_key == "text_file":
                    texts.append(norm(data.decode("utf-8", "replace")))
        joined = " ".join(texts)
        quotes = [q for c in e.get("claims", []) for q in c.get("quotes", [])]
        if quotes and not texts:
            out.append(f"{e['id']}: has quotes but no saved text to check them against")
        for q in quotes:
            if texts and norm_quote(q["text"]) not in joined:
                out.append(f"{e['id']}: quote not found in saved text: {q['text']!r}")
    return out


def md_escape(s: object) -> str:
    return str(s if s is not None else "not recorded").replace("|", "\\|").replace("\n", " ")


def plain(text: str) -> str:
    """The table as plain text (D-372 review): no em or en dashes. A figure range reads "X to Y"; any other dash
    becomes a comma (the register's own verdict for secondary-only claims, written with an em dash, reads "unverified, secondary only")."""
    text = re.sub(r"(\d)\s*[\u2013\u2014]\s*(\d)", r"\1 to \2", text)
    return re.sub(r"\s*[\u2013\u2014]\s*", ", ", text)


def render(reg: dict) -> str:
    entries = reg["statutes"]
    lines = [
        "# Statute Register (D-105)",
        "",
        "Every statute that a P1 lever in docs/POLICY-LEVER-CATALOG.md cites, checked against its primary text "
        "(legislature, official code site, govinfo.gov, or the official agency page). Machine-readable copy: "
        "validation/statute_register.json (built by tools/statute_register.py). The texts read are kept under "
        "outputs/statute_texts/ (git-ignored); their SHA-256 hashes are in the JSON. "
        f"Retrieved {reg['retrieved']}. Method: docs/DECISIONS.md D-105.",
        "",
        "Verdicts: **verified** (primary text matches the catalog) · **corrected** (a number, date, bill number or scope "
        "is wrong; the correct fact is given) · **not enacted** · **not found** · **unverified — secondary only** "
        "(no primary text reached; nothing here may be encoded from it). Quotes are under 15 words.",
        "",
        "## Summary",
        "",
        "| Lever | Statutes | Verified | Corrected | Not enacted | Not found | Secondary only |",
        "|---|---|---|---|---|---|---|",
    ]
    for lev, name in LEVERS.items():
        es = [e for e in entries if e["lever"] == lev]
        if not es:
            continue
        cnt = {v: sum(e["overall_verdict"] == v for e in es) for v in VERDICTS}
        lines.append(f"| {name} | {len(es)} | " + " | ".join(str(cnt[v]) for v in VERDICTS) + " |")
    corr = [(e, c) for e in entries for c in e["claims"] if c["verdict"] != "verified"]
    lines += ["", "## Corrections and findings (every claim not verified as stated)", "",
              "| Statute | Catalog claim | Verdict | Correct fact |", "|---|---|---|---|"]
    for e, c in corr:
        lines.append(f"| {md_escape(e['id'])} | {md_escape(c['claim'])} | **{c['verdict']}** | "
                     f"{md_escape(c.get('correction') or c.get('primary_text_says'))} |")
    clar = [(e, c) for e in entries for c in e["claims"] if c["verdict"] == "verified" and c.get("clarification")]
    lines += ["", "## Verified, with scope limits the catalog leaves out", "",
              "| Statute | Catalog claim | Scope limit |", "|---|---|---|"]
    for e, c in clar:
        lines.append(f"| {md_escape(e['id'])} | {md_escape(c['claim'])} | {md_escape(c['clarification'])} |")
    for lev, name in LEVERS.items():
        es = [e for e in entries if e["lever"] == lev]
        if not es:
            continue
        lines += ["", f"## {name}", "",
                  "| ID | Bill / act | Session | Status (signed; effective) | Claim → primary text | Quote (section) | Verdict | Source |",
                  "|---|---|---|---|---|---|---|---|"]
        for e in es:
            status = f"{e.get('status')} ({md_escape(e.get('date_signed'))}; {md_escape(e.get('effective_date'))})"
            src = "<br>".join(f"[{md_escape(s.get('kind') or 'source')}]({s['url']})"
                              + (f" ({md_escape(s['member'])})" if s.get("member") else "")
                              for s in e.get("sources", []) if s.get("url"))
            bill = md_escape(e.get("bill")) + (f": {md_escape(e['act_name'])}" if e.get("act_name") else "")
            for k, c in enumerate(e["claims"]):
                q = "<br>".join(f"“{md_escape(x['text'])}” ({md_escape(x['section'])})" for x in c.get("quotes", []))
                cell = f"{md_escape(c['claim'])} → {md_escape(c['primary_text_says'])}"
                if c.get("correction"):
                    cell += f" **Correction:** {md_escape(c['correction'])}"
                if c.get("clarification"):
                    cell += f" *Scope:* {md_escape(c['clarification'])}"
                head = (md_escape(e["id"]), bill, md_escape(e.get("session")), status) if k == 0 else ("", "", "", "")
                lines.append(f"| {' | '.join(head)} | {cell} | {q or 'none'} | {c['verdict']} | {src if k == 0 else ''} |")
            if e.get("notes"):
                lines.append(f"| | | | | *Notes:* {md_escape(e['notes'])} | | | |")
    lines.append("")
    return plain("\n".join(lines))


def main(argv: list[str]) -> int:
    if argv and argv[0] == "--check":
        reg = json.loads(REGISTER.read_text())
        errs = validate(reg["statutes"]) + check(reg["statutes"])
        print("\n".join(errs) or "ok: every quote found in its saved text")
        return 1 if errs else 0
    if argv:
        entries = []
        for f in argv:
            entries += json.loads(Path(f).read_text())
        reg = {"decision": "D-105", "retrieved": "2026-10-17",
               "catalog": "docs/POLICY-LEVER-CATALOG.md",
               "texts_dir": "outputs/statute_texts (git-ignored)",
               "verdicts": list(VERDICTS), "statutes": entries}
    else:
        reg = json.loads(REGISTER.read_text())
    order = list(LEVERS)
    reg["statutes"].sort(key=lambda e: (order.index(e["lever"]) if e["lever"] in order else 99, e["id"]))
    errs = validate(reg["statutes"])
    if errs:
        print("\n".join(errs))
        return 1
    REGISTER.write_text(json.dumps(reg, indent=1, ensure_ascii=False) + "\n")
    TABLE.write_text(render(reg))
    print(f"{len(reg['statutes'])} statutes -> {REGISTER.relative_to(ROOT)}, {TABLE.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
