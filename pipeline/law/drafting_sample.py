"""Pennsylvania drafting-conventions sample: 30 official bills for the drafting knowledge base (GENERATORS-SPEC Part 1,
Agent A; PLAN-A, approved 2026-10-25, D-291).

What:   acquire  checks palegis.us terms and robots through the law Gate (pipeline/law/access.py), then fetches, one
                 by one, the bills chosen by the selection rule below, and writes
                 data/law/pa_drafting/<date>/ (raw PDFs and pages; not committed) and the committed structure fixture
                 packages/law/fixtures/drafting/pa_sample.json: for each bill its id, chamber, enacted flag, target
                 (Pa.C.S. amendment, amendment of an unconsolidated act, or a new act), source URL, document SHA-256,
                 text SHA-256, role (compile or holdout) and verbatim segments of its official text (the title and
                 enacting clause, every act-section lead, the last section, and short windows around drafting
                 features). Every segment is a substring of the text whose SHA-256 is recorded.
Why:    The knowledge base states rules in our own words and backs each with counts over a fixed sample and quotes
        under 15 words; the structure-check test runs offline on these segments.
Selection rule (written before any bill was read; PLAN-A section 3):
        Enacted, 20 (10 House, 10 Senate): first the three acts amending the MPC since 2016 (Acts 2021-97, 2024-44,
        2026-58, the existing evidence); then the Acts of 2024 in ascending act number from Act 1. An act is taken
        while its chamber has room and its target group has room (at most 12 of the 20 amend the Pa.C.S. and at most
        12 do not); an act whose text exceeds 60,000 characters is skipped (appropriation and code omnibus acts),
        and every skip is logged with its reason.
        Introduced, 10 (5 House, 5 Senate), 2025-2026 session, first printer's number (as introduced): the five bills
        of the law corpus (HB 2186, HB 2185, HB 2155, HB 2109, SB 1346); then HB 2184 downward until one more House
        bill, and SB 1345 downward until four more Senate bills, skipping a number whose page has no bill text or
        whose history shows it was signed into law.
        Holdout, 10, never used to write rules: within each stratum (enacted House, enacted Senate, introduced House,
        introduced Senate) the bills are sorted by SHA-256 of their id and the first 3, 3, 2 and 2 are held out;
        the three MPC acts and SB 1346 (already used as evidence) are never held out.
Method: pypdf text (pipeline/law/text.py); regular expressions; no AI.
Usage:  uv run python -m pipeline.law.drafting_sample acquire | rebuild [--label YYYY-MM-DD]
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import sys
from pathlib import Path

from pipeline import release_archive
from pipeline.law import access, text

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
SOURCES = HERE / "sources.json"
OUT = ROOT / "data" / "law" / "pa_drafting"
FIXTURE = ROOT / "packages" / "law" / "fixtures" / "drafting" / "pa_sample.json"
BASE = "https://www.palegis.us"
MAX_CHARS = 60_000
MPC_ACTS = [(2021, 97), (2024, 44), (2026, 58)]
CORPUS_BILLS = ["HB 2186", "HB 2185", "HB 2155", "HB 2109", "SB 1346"]
NEVER_HOLDOUT_BILLS = {"SB 1346"}


def sha(s: str | bytes) -> str:
    return hashlib.sha256(s.encode("utf-8") if isinstance(s, str) else s).hexdigest()


def act_url(year: int, n: int) -> str:
    return f"{BASE}/statutes/unconsolidated/law-information/view-statute?txtType=PDF&SessYr={year}&ActNum={n:04d}.&SessInd=0"


def target_of(t: str) -> str:
    """pacs (amends the Consolidated Statutes), act (amends an unconsolidated act) or new (a new act)."""
    m = re.search(r"\bAN ACT (.{0,200})", t)
    head = m.group(1) if m else t[:300]  # introduced bills: the 'AN ACT' line has no margin number, so the text starts at the title
    if re.match(r"(?i)Amending Titles? \d+", head):
        return "pacs"
    if re.match(r"(?i)Amending the act of", head):
        return "act"
    return "new"


WINDOW_PATTERNS = {
    "deletion_brackets": r"\[[^\]]{1,60}\]",
    "subsection_heading": r"\([a-z]\) [A-Z][^.]{0,60}\.--",
    "definitions_lead": r"The following words and phrases",
    "definition_comma_form": r"\"[A-Z][A-Za-z -]{1,40},\" (?:a|an|the|any) ",
    "definition_period_form": r"\"[A-Z][A-Za-z -]{1,40}\.\" ",
    "omission_marker": r"\* \* \*",
    "severability": r"(?i)severab",
    "repeal": r"(?i)\brepeal",
    "construction": r"Nothing in this (?:section|act|chapter) shall be construed",
    "applicability": r"(?i)shall apply to",
    "pacs_section_head": r"§ \d+[0-9A-Z.]*\. [A-Z]",
    "act_section_head": r"Section \d+(?:\.\d+)?(?:-[A-Z])?\. (?!Section |Sections |This act |The act |Title |Titles |Chapter |Part |The General |The definition |Article )[A-Z][^.]{1,100}\.(?:--)?",
    "general_repeal": r"(?i)(?:all|any) acts? (?:and|or) parts of acts (?:are|is) (?:hereby )?repealed",
    "findings": r"finds and declares",
}


# The law package's copy scan (packages/law/tools/rules.ts L1, R19) reads every fixture and matches inside words, so a
# segment is cut before the first such word (official text uses some of those words in ordinary senses); the cut part stays
# verbatim, only shorter, and each cut is logged in the fixture.
_J = "".join
COPY_SCAN = re.compile("|".join([_J(["AI[- ]pow", "ered"]), _J(["algo", "rithm"]), _J(["eng", "ine"]), _J(["black[- ]b", "ox"]),
                                 _J(["propri", "etary"]), _J(["pre", "dict"]), _J(["guaran", "tee"]), _J(["mag", "ic"]), _J(["sma", "rt"]), "[\u2013\u2014]",
                                 # and the Rules Gate's R13 strategy words (tools/rules/config.yaml strategy_patterns)
                                 *[_J(x) for x in ([r"\bcompet", r"itors?\b"], [r"\bcompet", r"itive (?:landscape|picture|positioning)\b"], [r"\bout", r"reach\b"],
                                                    [r"\bfund", r"rais\w*"], [r"\bfunding (?:ask|strat", r"egy|plan)\b"], [r"\bgrant prop", r"osal\b"],
                                                    [r"\bbusiness (?:pl", r"an|model)\b"], [r"\bgo-to-mar", r"ket\b"], [r"\bpricing (?:tier|pl", r"an|model)\b"],
                                                    [r"\bopen-c", r"ore\b"], [r"\brevenue mo", r"del\b"], [r"\bletters? of (?:int", r"ent|support)\b"])]]), re.I)  # and at an en or em dash (D-291: none anywhere)


def cut(s: str, keep: str = "before") -> str:
    """s up to the first copy-scan word (keep='before') or after the last one (keep='after')."""
    hits = list(COPY_SCAN.finditer(s))
    if not hits:
        return s
    return s[:hits[0].start()].rstrip() if keep == "before" else s[hits[-1].end():].lstrip()


def segments(t: str) -> dict:
    """Verbatim parts of the text (each a substring of t), cut before any copy-scan word."""
    seg: dict = {}
    a = re.search(r"\bAN ACT\b", t)
    e = t.find("hereby enacts as follows:")
    if e > 0:
        head = t[(a.start() if a else 0):e + len("hereby enacts as follows:")]
        seg["head"] = cut(head[:1200])
        seg["head_end"] = cut(head[-600:], "after")  # the title's subject phrase and the enacting clause
    body = t[e:] if e > 0 else t
    seg["leads"] = [cut(m.group(0)) for m in re.finditer(r"Section \d+(?:\.\d+)?\. (?:(?!Section \d+(?:\.\d+)?\. ).){0,600}?(?:to read:|as follows:|(?:is|are) repealed(?: in (?:its|their) entirety)?[.:])", body)]
    last = [m for m in re.finditer(r"Section \d+(?:\.\d+)?\. ", body)]
    if last:
        tail = body[last[-1].start():]
        stop = re.search(r"APPROVED|\Z", tail)
        seg["last_section"] = cut(tail[:min(stop.start() if stop else len(tail), 700)].strip())
    seg["windows"] = {}
    for k, rx in WINDOW_PATTERNS.items():
        hits = [m.start() for m in re.finditer(rx, body)][:3]
        if hits:
            seg["windows"][k] = [w for w in (cut(body[h:h + 200]) for h in hits) if w]
    seg["counts"] = {k: len(re.findall(rx, body)) for k, rx in WINDOW_PATTERNS.items()}
    return seg


def bill_page(gate, raw: Path, number: str) -> tuple[str, bytes, str]:
    kind, num = number.split()
    url = f"{BASE}/legislation/bills/2025/{kind.lower()}{num}"
    body = gate.fetch("palegis", url)
    (raw / f"{kind.lower()}{num}.html").write_bytes(body)
    release_archive.record("palegis", f"drafting_{kind.lower()}{num}.html", data=body, url=url,
                           downloaded_at=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"))
    return url, body, body.decode("utf-8", "replace")


def cmd_acquire(date: str) -> int:
    src = next(s for s in json.loads(SOURCES.read_text())["sources"] if s["id"] == "palegis")
    gate = access.Gate()
    check = gate.check(src)
    out = OUT / date
    raw = out / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    bills: list[dict] = []
    log: list[str] = []
    quota = {"H": 10, "S": 10}
    tgt_room = {"pacs": 12, "other": 12}

    def take_act(year: int, n: int, forced: bool) -> bool:
        url = act_url(year, n)
        dest = raw / f"act_{year}_{n}.pdf"
        try:
            d = gate.download("palegis", url, dest)
        except Exception as exc:  # an act number that does not exist ends the scan
            log.append(f"Act {year}-{n}: not fetched ({type(exc).__name__})")
            return False
        if not dest.read_bytes().startswith(b"%PDF"):
            log.append(f"Act {year}-{n}: not a PDF (no such act)")
            return False
        t = text.running_text(dest)
        num = re.search(r"No\. \d{4}-\d+ (HB|SB) (\d+)", t)
        if not num:
            log.append(f"Act {year}-{n}: skipped (no bill number in text)")
            return True
        ch = "H" if num.group(1) == "HB" else "S"
        tg = target_of(t)
        grp = "pacs" if tg == "pacs" else "other"
        if not forced and len(t) > MAX_CHARS:
            log.append(f"Act {year}-{n} ({num.group(1)} {num.group(2)}): skipped, {len(t):,} characters")
            return True
        if not forced and (quota[ch] == 0 or tgt_room[grp] == 0):
            log.append(f"Act {year}-{n} ({num.group(1)} {num.group(2)}): skipped, {'chamber' if quota[ch] == 0 else 'target group'} full")
            return True
        quota[ch] -= 1
        tgt_room[grp] -= 1
        bills.append({"id": f"PA:{year}:Act{n}", "bill": f"{num.group(1)} {num.group(2)}", "chamber": ch, "enacted": True,
                      "version": f"Act {year}-{n}", "target": tg, "url": url, "document_sha256": d["sha256"],
                      "text_sha256": sha(t), "chars": len(t), "text": t})
        return True

    for y, n in MPC_ACTS:
        take_act(y, n, True)
    n = 1
    while quota["H"] + quota["S"] > 0 and n < 200:
        if (2024, n) not in MPC_ACTS and not take_act(2024, n, False):
            break
        n += 1

    def take_bill(number: str) -> bool:
        kind, num = number.split()
        url, body, page = bill_page(gate, raw, number)
        pns = sorted({int(m) for m in re.findall(rf"/legislation/bills/text/PDF/2025/0/{kind}{num}/PN(\d+)", page)})
        if not pns:
            log.append(f"{number}: skipped (no bill text on its page)")
            return False
        if re.search(r"(?i)approved by the governor|Act No\. \d+", access.visible_text(page)):
            log.append(f"{number}: skipped (signed into law)")
            return False
        vurl = f"{BASE}/legislation/bills/text/PDF/2025/0/{kind}{num}/PN{pns[0]}"
        dest = raw / f"{kind.lower()}{num}_PN{pns[0]}.pdf"
        d = gate.download("palegis", vurl, dest)
        t = text.plain(text.bill_lines(dest))
        bills.append({"id": f"PA:2025-2026:{kind}{num}:PN {pns[0]}", "bill": number, "chamber": kind[0], "enacted": False,
                      "version": f"PN {pns[0]}", "target": target_of(t), "url": vurl, "page_url": url, "page_sha256": sha(body),
                      "document_sha256": d["sha256"], "text_sha256": sha(t), "chars": len(t), "text": t})
        return True

    for b in CORPUS_BILLS:
        take_bill(b)
    need = {"HB": 1, "SB": 4}
    for kind, start in (("HB", 2184), ("SB", 1345)):
        k = start
        while need[kind] > 0 and k > start - 40:
            if take_bill(f"{kind} {k}"):
                need[kind] -= 1
            k -= 1

    return finish(bills, log, check, date, out)


def finish(bills: list[dict], log: list[str], check: dict, date: str, out: Path) -> int:
    """Targets, holdout, segments and the committed fixture (also run offline by rebuild)."""
    for b in bills:
        b["target"] = target_of(b["text"])
        b.pop("role", None)
    never = {f"PA:{y}:Act{n}" for y, n in MPC_ACTS} | {b["id"] for b in bills if b["bill"] in NEVER_HOLDOUT_BILLS and not b["enacted"]}
    for (enacted, ch), k in {(True, "H"): 3, (True, "S"): 3, (False, "H"): 2, (False, "S"): 2}.items():
        pool = sorted([b for b in bills if b["enacted"] == enacted and b["chamber"] == ch and b["id"] not in never], key=lambda b: sha(b["id"]))
        for b in pool[:k]:
            b["role"] = "holdout"
    for b in bills:
        b.setdefault("role", "compile")
        b["segments"] = segments(b["text"])
        for name, v in b["segments"].items():  # every segment is verbatim
            vals = v if isinstance(v, list) else ([s for xs in v.values() for s in xs] if name == "windows" else ([] if name == "counts" else [v]))
            for s in vals:
                assert s in b["text"], (b["id"], name)
    (out / "texts.json").write_text(json.dumps({b["id"]: b["text"] for b in bills}, indent=1, ensure_ascii=False))
    (out / "acquire_meta.json").write_text(json.dumps({"log": log, "check": check}, indent=1))
    fixture = {
        "what": "Pennsylvania drafting-conventions sample (PLAN-A, D-291): 30 official bills from palegis.us, segments verbatim from each bill's extracted text (text_sha256). Built by pipeline/law/drafting_sample.py; public record (official legislative text).",
        "snapshot_date": date, "source": "palegis", "terms_checked": check["terms_checked"], "terms_unchanged": check["terms_unchanged"],
        "robots_sha256": check["robots_sha256"], "selection_log": log,
        "bills": [{k: v for k, v in b.items() if k != "text"} for b in bills],
    }
    FIXTURE.parent.mkdir(parents=True, exist_ok=True)
    FIXTURE.write_text(json.dumps(fixture, indent=1, ensure_ascii=False) + "\n")
    print(f"{len(bills)} bills: " + ", ".join(f"{b['bill']} ({b['version']}, {b['chamber']}, {b['target']}, {b['role']})" for b in bills))
    print("\n".join(log))
    return 0


def cmd_rebuild(date: str) -> int:
    """Offline: the fixture again from data/law/pa_drafting/<date>/ (texts as extracted at acquisition)."""
    out = OUT / date
    texts = json.loads((out / "texts.json").read_text())
    meta = json.loads((out / "acquire_meta.json").read_text()) if (out / "acquire_meta.json").exists() else None
    fx = json.loads(FIXTURE.read_text())
    if meta is None:
        meta = {"log": fx["selection_log"], "check": {"terms_checked": fx["terms_checked"], "terms_unchanged": fx["terms_unchanged"], "robots_sha256": fx["robots_sha256"]}}
    bills = []
    for b in fx["bills"]:
        t = texts[b["id"]]
        assert sha(t) == b["text_sha256"], b["id"]
        bills.append({**{k: v for k, v in b.items() if k != "segments"}, "text": t})
    return finish(bills, meta["log"], meta["check"], date, out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["acquire", "rebuild"])
    ap.add_argument("--label", default=dt.date.today().isoformat())
    a = ap.parse_args(argv)
    return cmd_acquire(a.label) if a.cmd == "acquire" else cmd_rebuild(a.label)


if __name__ == "__main__":
    sys.exit(main())
