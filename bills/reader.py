"""Bill reader — Pennsylvania bills, clause by clause, with receipts.

What:   Turns the official text of a bill into a machine-readable definition the
        model can run as a scenario overlay, through existing flags only
        (`node cli/run.ts --state 42 --set id=value ...`, then the named scenario).
          fetch  downloads each bill's current printer's number (PDF) from the
                 Pennsylvania General Assembly site, records its SHA-256, and
                 writes the text as numbered lines ("p<page> l<line>: text",
                 the bill's own page and margin line numbers) to bills/sources/;
          read   applies the hand-written rules in bills/rules/<bill>.yaml to
                 that text and writes bills/definitions/<bill>.json, plus the
                 House-vs-Senate ADU comparison;
          check  rebuilds every definition in memory and fails if a committed
                 file differs (used by the tests; no network).
Why:    Bill reading is rule-based (CLAUDE.md §2: no AI computes or reads for
        the model). Each operative clause is located by a short quoted span
        (under 15 words) that must occur exactly once in the hashed text; the
        reader derives the page and line numbers itself, and any number a
        clause sets is extracted from that quote by a regular expression, so
        every value traces to the official words.
Mapping kinds (per clause):
          set           the clause changes an existing assumption; the value goes
                        into the overlay's `--set` list;
          default       the clause matches an existing assumption's current value;
          structural    the clause matches how the model is built (a named code
                        or file element, checked by the tests), with no parameter;
          not_modeled   no existing parameter expresses the clause; the reason
                        says what the run therefore over- or understates.
        No parameter is invented: `set` and `default` must name an id that
        exists in assumptions/*.yaml.
Inputs: bills/rules/*.yaml, bills/sources/manifest.json, bills/sources/*.txt,
        assumptions/*.yaml (to check parameter ids and current values).
Output: bills/definitions/<bill>.json, bills/definitions/adu_hb2186_vs_sb1346.json.
Usage:  uv run python -m bills.reader fetch | read | check
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
BILLS = ROOT / "bills"
RULES = BILLS / "rules"
SOURCES = BILLS / "sources"
DEFS = BILLS / "definitions"
MANIFEST = SOURCES / "manifest.json"
RAW = ROOT / "data" / "raw" / "bills"  # PDFs are not committed (git-ignored data/); the manifest keeps their checksums

KINDS = ("set", "default", "structural", "not_modeled")
MAX_QUOTE_WORDS = 14  # "under 15 words"
WORD_NUMBERS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}
LINE_RX = re.compile(r"^p(\d+) l(\d+): (.*)$")


# --------------------------------------------------------------------------- text


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def pdf_to_lines(pdf_path: Path) -> str:
    """The bill's numbered lines: 'p<page> l<line>: text', whitespace collapsed. Unnumbered lines (headers,
    sponsor lists, the footer) are dropped; they hold no operative text."""
    import pypdf

    out = []
    for i, page in enumerate(pypdf.PdfReader(str(pdf_path)).pages, start=1):
        for raw in page.extract_text(extraction_mode="layout").splitlines():
            m = re.match(r"^\s*(\d+)\s\s(.*)$", raw)
            if m:
                out.append(f"p{i} l{int(m.group(1))}: " + re.sub(r"\s+", " ", m.group(2)).strip())
    return "\n".join(out) + "\n"


class BillText:
    """Numbered lines joined into one searchable string, with a map from character offset back to (page, line)."""

    def __init__(self, text: str):
        self.lines: list[tuple[int, int, str]] = []
        for row in text.splitlines():
            m = LINE_RX.match(row)
            if not m:
                raise ValueError(f"not a numbered line: {row!r}")
            self.lines.append((int(m.group(1)), int(m.group(2)), m.group(3)))
        parts, self.starts = [], []
        pos = 0
        for _, _, body in self.lines:
            self.starts.append(pos)
            parts.append(body)
            pos += len(body) + 1
        self.joined = " ".join(parts)

    def _line_at(self, offset: int) -> tuple[int, int]:
        lo, hi = 0, len(self.starts) - 1
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if self.starts[mid] <= offset:
                lo = mid
            else:
                hi = mid - 1
        p, ln, _ = self.lines[lo]
        return p, ln

    def find_all(self, quote: str) -> list[int]:
        out, i = [], self.joined.find(quote)
        while i >= 0:
            out.append(i)
            i = self.joined.find(quote, i + 1)
        return out

    def find_all_ci(self, s: str) -> list[int]:
        return [m.start() for m in re.finditer(re.escape(s), self.joined, re.IGNORECASE)]

    def cite_at(self, offset: int, length: int) -> dict:
        p0, l0 = self._line_at(offset)
        p1, l1 = self._line_at(offset + length - 1)
        return {"page": p0, "line": l0, "page_end": p1, "line_end": l1, "quote": self.joined[offset:offset + length]}

    def cite(self, quote: str) -> dict:
        hits = self.find_all(quote)
        if len(hits) != 1:
            raise ValueError(f"quote must occur exactly once in the bill text (found {len(hits)}): {quote!r}")
        return self.cite_at(hits[0], len(quote))

    def span(self, c: dict) -> str:
        """The text of the cited lines (start to end), joined — the quote must lie inside it."""
        rows = [b for p, ln, b in self.lines if (c["page"], c["line"]) <= (p, ln) <= (c["page_end"], c["line_end"])]
        return " ".join(rows)


# --------------------------------------------------------------------------- assumptions


def load_assumptions() -> dict[str, dict]:
    out = {}
    for f in sorted((ROOT / "assumptions").glob("*.yaml")):
        for p in (yaml.safe_load(f.read_text()) or {}).get("parameters", []):
            out[p["id"]] = {**p, "file": f"assumptions/{f.name}"}
    return out


# --------------------------------------------------------------------------- reading


def extract_value(spec, quote: str, where: str):
    """A non-numeric literal, or {extract: regex with one group, type: int | number | percent | word_number,
    quote?: own span} applied to the clause's quote (or to the value's own quote). Numbers are never typed in:
    every number comes from the bill's words."""
    if not isinstance(spec, dict):
        if isinstance(spec, (int, float)) and not isinstance(spec, bool):
            raise ValueError(f"{where}: numeric literal {spec} — extract it from a quote instead")
        return spec
    q = spec.get("quote", quote)
    m = re.search(spec["extract"], q)
    if not m:
        raise ValueError(f"{where}: pattern {spec['extract']!r} not found in its quote {q!r}")
    s = m.group(1)
    kind = spec.get("type", "number")
    if kind == "int":
        return int(s.replace(",", ""))
    if kind == "word_number":
        return WORD_NUMBERS[s.lower()]
    if kind == "percent":
        return float(s) / 100
    return float(s.replace(",", ""))


def read_bill(rules: dict, manifest: dict, assumptions: dict) -> dict:
    src = manifest[rules["source"]]
    text = (ROOT / src["text_path"]).read_text()
    if sha256_text(text) != src["text_sha256"]:
        raise ValueError(f"{src['text_path']}: SHA-256 differs from the manifest — rerun `fetch`")
    bt = BillText(text)
    clauses, overlay_set = [], {}
    for c in rules["clauses"]:
        where = f"{rules['bill']}:{c['id']}"
        if len(c["quote"].split()) > MAX_QUOTE_WORDS:
            raise ValueError(f"{where}: quote has more than {MAX_QUOTE_WORDS} words")
        specs = c.get("values") or {}
        values = {k: extract_value(v, c["quote"], f"{where}.{k}") for k, v in specs.items()}
        value_citations = {}
        for k, v in specs.items():
            if isinstance(v, dict) and "quote" in v:
                if len(v["quote"].split()) > MAX_QUOTE_WORDS:
                    raise ValueError(f"{where}.{k}: quote has more than {MAX_QUOTE_WORDS} words")
                value_citations[k] = bt.cite(v["quote"])
        model = dict(c["model"])
        kind = model["kind"]
        if kind not in KINDS:
            raise ValueError(f"{where}: model.kind {kind!r} not in {KINDS}")
        if kind in ("set", "default"):
            pid = model["parameter"]
            if pid not in assumptions:
                raise ValueError(f"{where}: parameter {pid!r} not in assumptions/*.yaml (parameters are never invented)")
            model["parameter_file"] = assumptions[pid]["file"]
            model["current_value"] = assumptions[pid]["value"]
            if "value_from" in model:
                model["value"] = values[model.pop("value_from")]
        if kind == "set":
            if model["value"] == model["current_value"]:
                raise ValueError(f"{where}: 'set' to the current value — use 'default'")
            overlay_set[model["parameter"]] = model["value"]
        if kind == "default" and "value" in model and model["value"] != model["current_value"]:
            raise ValueError(f"{where}: 'default' but the bill's value {model['value']} differs from {model['current_value']}")
        if kind == "structural":
            el = model["model_element"]
            f = ROOT / el["file"]
            if not f.exists() or el["contains"] not in f.read_text():
                raise ValueError(f"{where}: model element {el} not found — re-check this mapping")
        if kind == "not_modeled" and not model.get("reason"):
            raise ValueError(f"{where}: not_modeled needs a reason")
        clauses.append({
            "id": c["id"], "topic": c["topic"], "section": c["section"],
            "citation": bt.cite(c["quote"]), "reading": c["reading"], "values": values,
            **({"value_citations": value_citations} if value_citations else {}), "model": model,
        })
    absence = []
    for chk in rules.get("absence_checks", []):
        hits = [{"pattern": pat, **bt.cite_at(i, len(pat))} for pat in chk["patterns"] for i in bt.find_all_ci(pat)]
        absence.append({"topic": chk["topic"], "patterns": chk["patterns"], "matches": hits, "reading": chk["reading"]})
    counts = {k: sum(1 for c in clauses if c["model"]["kind"] == k) for k in KINDS}
    flags = "".join(f" --set {k}={v}" for k, v in overlay_set.items())
    return {
        "schema_version": 1,
        "bill": rules["bill"],
        "title": rules["title"],
        "session": src["session"],
        "chamber": rules["chamber"],
        "prime_sponsor": rules["prime_sponsor"],
        "printers_number": src["printers_number"],
        "source": {k: src[k] for k in ("pdf_url", "bill_page_url", "retrieved", "pdf_sha256", "pdf_bytes", "text_path", "text_sha256", "extraction")},
        "status": rules["status"],
        "overlay": {
            "state_fips": "42",
            "scenario": rules["scenario"],
            "set": overlay_set,
            "command": f"node cli/run.ts --state 42{flags}",
            "note": rules["overlay_note"],
        },
        "clauses": clauses,
        "municipal_exclusions": rules.get("municipal_exclusions", []),
        "absence_checks": absence,
        "summary": {"clauses": len(clauses), "encoded": len(clauses) - counts["not_modeled"], **counts},
    }


# --------------------------------------------------------------------------- House vs Senate ADU


def compare(a: dict, b: dict) -> dict:
    """Topic-by-topic comparison of two bill definitions: the values each bill's clauses set, how each maps to the
    model, the overlay flags, and the municipalities one excludes that the other covers."""
    def by_topic(d):
        out: dict[str, list] = {}
        for c in d["clauses"]:
            out.setdefault(c["topic"], []).append(c)
        return out

    ta, tb = by_topic(a), by_topic(b)
    rows = []
    for topic in sorted(set(ta) | set(tb)):
        side = {}
        for name, t in ((a["bill"], ta), (b["bill"], tb)):
            cs = t.get(topic, [])
            vals: dict = {}
            for c in cs:
                vals.update(c["values"])
            side[name] = {
                "clauses": [f"{c['section']} (p{c['citation']['page']} l{c['citation']['line']})" for c in cs],
                "values": vals,
                "model": sorted({c["model"]["kind"] for c in cs}),
                "parameters": sorted({c["model"]["parameter"] for c in cs if "parameter" in c["model"]}),
            }
        va, vb = side[a["bill"]]["values"], side[b["bill"]]["values"]
        rows.append({"topic": topic, "differs": va != vb or not ta.get(topic) or not tb.get(topic), **side})
    ex_a = {m["place_fips"] for m in a["municipal_exclusions"]}
    ex_b = {m["place_fips"] for m in b["municipal_exclusions"]}
    sa, sb = a["overlay"]["set"], b["overlay"]["set"]
    return {
        "schema_version": 1,
        "bills": [a["bill"], b["bill"]],
        "printers_numbers": {a["bill"]: a["printers_number"], b["bill"]: b["printers_number"]},
        "overlay_set_diff": {k: {a["bill"]: sa.get(k), b["bill"]: sb.get(k)} for k in sorted(set(sa) | set(sb)) if sa.get(k) != sb.get(k)},
        "scenario": {a["bill"]: a["overlay"]["scenario"], b["bill"]: b["overlay"]["scenario"]},
        "excluded_only_by": {
            a["bill"]: [m for m in a["municipal_exclusions"] if m["place_fips"] not in ex_b],
            b["bill"]: [m for m in b["municipal_exclusions"] if m["place_fips"] not in ex_a],
        },
        "topics": rows,
        "note": (
            "Topic values are what each bill's clauses say (read from the quoted text). Model mapping per topic: "
            "set = an overlay flag; default / structural = the model already matches; not_modeled = no existing "
            "parameter. With existing flags both ADU bills run as the same adu_benchmark for Pennsylvania; the "
            "difference that matters most for homes — the Senate bill's exclusion of Philadelphia and Pittsburgh — "
            "has no parameter yet, so it is listed here by FIPS code for the model to apply when it can."
        ),
    }


# --------------------------------------------------------------------------- commands


def load_rules() -> dict[str, dict]:
    return {f.stem: yaml.safe_load(f.read_text()) for f in sorted(RULES.glob("*.yaml"))}


def build_all() -> dict[str, dict]:
    manifest = {e["id"]: e for e in json.loads(MANIFEST.read_text())["sources"]}
    assumptions = load_assumptions()
    out = {f"{k}.json": read_bill(r, manifest, assumptions) for k, r in load_rules().items()}
    out["adu_hb2186_vs_sb1346.json"] = compare(out["hb2186.json"], out["sb1346.json"])
    return out


def dumps(obj: dict) -> str:
    return json.dumps(obj, indent=2, ensure_ascii=False) + "\n"


def cmd_read() -> None:
    DEFS.mkdir(parents=True, exist_ok=True)
    for name, d in build_all().items():
        (DEFS / name).write_text(dumps(d))
        print(f"wrote bills/definitions/{name}")


def cmd_check() -> int:
    bad = [n for n, d in build_all().items() if not (DEFS / n).exists() or (DEFS / n).read_text() != dumps(d)]
    for n in bad:
        print(f"bills/definitions/{n} is out of date — run `uv run python -m bills.reader read`")
    return 1 if bad else 0


def cmd_fetch() -> None:
    import pypdf

    from pipeline.http import download, sha256_of

    doc = json.loads(MANIFEST.read_text())
    today = dt.date.today().isoformat()
    for e in doc["sources"]:
        pdf = RAW / f"{e['id']}.pdf"
        info = download(e["pdf_url"], pdf)
        text = pdf_to_lines(pdf)
        (ROOT / e["text_path"]).write_text(text)
        changed = e.get("pdf_sha256") not in (None, info["sha256"])
        e.update({"retrieved": today, "pdf_sha256": sha256_of(pdf), "pdf_bytes": pdf.stat().st_size,
                  "text_sha256": sha256_text(text),
                  "extraction": f"pypdf {pypdf.__version__} layout mode; numbered lines kept as 'p<page> l<line>: text', whitespace collapsed"})
        print(f"{e['id']}: {info['bytes']:,} bytes, sha256 {info['sha256'][:12]}{'  (CHANGED since last fetch)' if changed else ''}")
    MANIFEST.write_text(dumps(doc))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("command", choices=["fetch", "read", "check"])
    a = ap.parse_args(argv)
    if a.command == "fetch":
        cmd_fetch()
    elif a.command == "read":
        cmd_read()
    else:
        return cmd_check()
    return 0


if __name__ == "__main__":
    sys.exit(main())
