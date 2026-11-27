"""Bill reader — Pennsylvania bills, clause by clause, with receipts.

What:   Turns the official text of a bill into a machine-readable definition the
        model can run as a scenario overlay through the CLI's flags
        (`node cli/run.ts --state 42 [--set id=value ...] [--exclude-places ...]
        [--middle-parking market]`, then the named scenario).
          fetch  downloads each bill's current printer's number (PDF) from the
                 Pennsylvania General Assembly site, records its SHA-256, and
                 writes the text as numbered lines ("p<page> l<line>: text",
                 the bill's own page and margin line numbers) to bills/sources/;
          read   applies the hand-written rules in bills/rules/<bill>.yaml to
                 that text and writes bills/definitions/<bill>.json, plus the
                 House-vs-Senate ADU comparison;
          check  rebuilds every definition in memory and fails if a committed
                 file differs (used by the tests; no network).
          results  extracts each ADU bill's own run (outputs/bill_<bill>/run_42.json,
                 git-ignored) into bills/results/pa_adu_runs.json, which `read`
                 adds to the House-vs-Senate comparison (D-175).
Why:    Bill reading is rule-based (CLAUDE.md §2: no AI computes or reads for
        the model). Each operative clause is located by a short quoted span
        (under 15 words) that must occur exactly once in the hashed text; the
        reader derives the page and line numbers itself (a clause may also cite
        a statute the bill amends, from a hashed excerpt), and any number a
        clause sets is extracted from that quote by a regular expression, so
        every value traces to the official words.
Mapping kinds (per clause):
          set           the clause changes an existing assumption; the value goes
                        into the overlay's `--set` list;
          default       the clause matches an existing assumption's current value
                        (or, with `parameters` and `bound`, every draw of several
                        parameters lies within a limit read from the quote, D-175);
          structural    the clause matches how the model is built (a named code
                        or file element, checked by the tests), with no parameter;
          flag          the clause is applied by a scenario input of the CLI (D-093):
                        --exclude-places (municipalities a bill does not reach) or
                        --middle-parking market (parking minimums removed for
                        missing-middle buildings) or --approval-clock pa_sb1346
                        (SB 1346's 14-day ADU deemed approval, E-080, a proposal) or
                        --adu-headline all_types (a bill that allows every ADU type is
                        headlined on all types, D-175);
          not_modeled   no existing parameter expresses the clause; the reason
                        says what the run therefore over- or understates.
        No parameter is invented: `set` and `default` must name an id that
        exists in assumptions/*.yaml.
Inputs: bills/rules/*.yaml, bills/sources/manifest.json, bills/sources/*.txt, bills/results/pa_adu_runs.json,
        assumptions/*.yaml (to check parameter ids and current values).
Output: bills/definitions/<bill>.json, bills/definitions/adu_hb2186_vs_sb1346.json,
        bills/results/pa_adu_runs.json (results).
Usage:  uv run python -m bills.reader fetch | read | check | results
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

KINDS = ("set", "default", "structural", "flag", "not_modeled")
# Scenario inputs a clause may map to (cli/run.ts options; D-093), with the values each accepts.
FLAGS = {"exclude-places": re.compile(r"^\d{7}:\d{5}(,\d{7}:\d{5})*$"), "middle-parking": re.compile(r"^market$"), "reach-population": re.compile(r"^hb2185$"),
         "approval-clock": re.compile(r"^pa_sb1346$"), "adu-headline": re.compile(r"^all_types$"),
         "adu-attached-lots": re.compile(r"^on$"), "adu-size-cap": re.compile(r"^(hb2186|sb1346)$")}  # D-440
MAX_QUOTE_WORDS = 14  # "under 15 words"
WORD_NUMBERS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}
LINE_RX = re.compile(r"^p(\d+) l(\d+): (.*)$")


# --------------------------------------------------------------------------- text


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def pdf_to_lines(pdf_path: Path, pages: list[int] | None = None) -> str:
    """A bill's numbered lines: 'p<page> l<line>: text', whitespace collapsed. Unnumbered lines (headers,
    sponsor lists, the footer) are dropped; they hold no operative text. With `pages` (a statute excerpt, whose
    pages carry no margin numbers), only those pages are kept and lines are counted from the top of each page."""
    import pypdf

    out = []
    for i, page in enumerate(pypdf.PdfReader(str(pdf_path)).pages, start=1):
        if pages is not None:
            if i in pages:
                rows = [re.sub(r"\s+", " ", r).strip() for r in page.extract_text().splitlines()]
                out += [f"p{i} l{n}: {r}" for n, r in enumerate((r for r in rows if r), start=1)]
            continue
        for raw in page.extract_text(extraction_mode="layout").splitlines():
            m = re.match(r"^\s*(\d+)\s\s(.*)$", raw)
            if m:
                out.append(f"p{i} l{int(m.group(1))}: " + re.sub(r"\s+", " ", m.group(2)).strip())
    return "\n".join(out) + "\n"


def load_text(src: dict) -> "BillText":
    text = (ROOT / src["text_path"]).read_text()
    if sha256_text(text) != src["text_sha256"]:
        raise ValueError(f"{src['text_path']}: SHA-256 differs from the manifest — rerun `fetch`")
    return BillText(text)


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


def param_range(p: dict, where: str) -> tuple[float, float]:
    """The lowest and highest value a parameter can take in a draw: its value if fixed, else its distribution's
    bounds (only bounded distributions; an unbounded one cannot be checked against a bill's limit)."""
    dist = p.get("distribution") or {"type": "fixed"}
    if dist["type"] == "fixed":
        return float(p["value"]), float(p["value"])
    if "min" in dist and "max" in dist:
        return float(dist["min"]), float(dist["max"])
    raise ValueError(f"{where}: distribution {dist['type']!r} has no bounds to check against the bill")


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
    bt = load_text(src)
    clauses, overlay_set, overlay_flags = [], {}, {}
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
        model = json.loads(json.dumps(c["model"]))  # a copy: the rules stay as loaded
        kind = model["kind"]
        if kind not in KINDS:
            raise ValueError(f"{where}: model.kind {kind!r} not in {KINDS}")
        if kind == "default" and "parameters" in model:
            # One clause, several parameters (D-175): each must exist, and with `bound` every draw of each parameter must
            # lie on the bill's side of a number read from the quote (at_least / at_most a value of this clause).
            if "parameter" in model:
                raise ValueError(f"{where}: give parameter or parameters, not both")
            bound = model.pop("bound", None)
            for pid in model["parameters"]:
                if pid not in assumptions:
                    raise ValueError(f"{where}: parameter {pid!r} not in assumptions/*.yaml (parameters are never invented)")
            if bound:
                if not isinstance(bound, dict) or len(bound) != 1:
                    raise ValueError(f"{where}: bound must be one of {{at_least: <value>}} or {{at_most: <value>}}")
                (side, key), = bound.items()
                if side not in ("at_least", "at_most"):
                    raise ValueError(f"{where}: bound side {side!r} is not at_least or at_most")
                if key not in values or isinstance(values[key], bool) or not isinstance(values[key], (int, float)):
                    raise ValueError(f"{where}: bound names {key!r}, which is not a number this clause reads from its quote")
                limit = values[key]
                ranges = {}
                for pid in model["parameters"]:
                    lo, hi = param_range(assumptions[pid], f"{where}.{pid}")
                    if (side == "at_least" and lo < limit) or (side == "at_most" and hi > limit):
                        raise ValueError(f"{where}: {pid} range {lo}-{hi} is not {side.replace('_', ' ')} the bill's {key} = {limit}")
                    ranges[pid] = {"file": assumptions[pid]["file"], "range": [lo, hi]}
                model["bound"] = {"side": side, "value_from": key, "value": limit}
                model["parameter_ranges"] = ranges
            else:
                model["parameter_files"] = {pid: assumptions[pid]["file"] for pid in model["parameters"]}
        elif kind in ("set", "default"):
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
        if kind == "flag":
            name = model["flag"]
            if name not in FLAGS or f'"{name}": {{' not in (ROOT / "cli/run.ts").read_text():
                raise ValueError(f"{where}: flag {name!r} is not a cli/run.ts scenario input")
            if model.get("value_from") == "municipal_exclusions":
                model.pop("value_from")
                model["value"] = ",".join(f"{m['place_fips']}:{m['county_fips']}" for m in rules["municipal_exclusions"])
            if not FLAGS[name].match(str(model["value"])):
                raise ValueError(f"{where}: --{name} {model['value']!r} is not a value it accepts")
            if name in overlay_flags:
                raise ValueError(f"{where}: --{name} is already set by another clause")
            overlay_flags[name] = model["value"]
        if kind == "not_modeled" and not model.get("reason"):
            raise ValueError(f"{where}: not_modeled needs a reason")
        supporting = []
        for sc in c.get("also_cites", []):
            if len(sc["quote"].split()) > MAX_QUOTE_WORDS:
                raise ValueError(f"{where}: supporting quote has more than {MAX_QUOTE_WORDS} words")
            other = manifest[sc["source"]]
            supporting.append({"source": sc["source"], "document": other["document"], **load_text(other).cite(sc["quote"]), "reading": sc["reading"],
                               **({"caveat": True} if sc.get("caveat") else {})})
        clauses.append({
            "id": c["id"], "topic": c["topic"], "section": c["section"],
            "citation": bt.cite(c["quote"]), "reading": c["reading"], "values": values,
            **({"value_citations": value_citations} if value_citations else {}),
            **({"supporting_citations": supporting} if supporting else {}), "model": model,
        })
    absence = []
    for chk in rules.get("absence_checks", []):
        hits = [{"pattern": pat, **bt.cite_at(i, len(pat))} for pat in chk["patterns"] for i in bt.find_all_ci(pat)]
        absence.append({"topic": chk["topic"], "patterns": chk["patterns"], "matches": hits, "reading": chk["reading"]})
    counts = {k: sum(1 for c in clauses if c["model"]["kind"] == k) for k in KINDS}
    flags = "".join(f" --set {k}={v}" for k, v in overlay_set.items()) + "".join(f" --{k} {v}" for k, v in overlay_flags.items())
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
            "flags": overlay_flags,
            "command": f"node cli/run.ts --state 42{flags}",
            "note": rules["overlay_note"],
            **({"result": check_result(rules["result"], where=rules["bill"])} if "result" in rules else {}),
        },
        "clauses": clauses,
        **({"coverage": check_coverage(rules["coverage"], {c["id"] for c in clauses}, rules["bill"])} if "coverage" in rules else {}),
        "municipal_exclusions": rules.get("municipal_exclusions", []),
        "absence_checks": absence,
        "summary": {"clauses": len(clauses), "encoded": len(clauses) - counts["not_modeled"], **counts},
    }


# --------------------------------------------------------------------------- results and coverage (D-175)

RESULTS = BILLS / "results" / "pa_adu_runs.json"  # committed extract of the ADU bill runs (`results` writes it)
# Where each ADU bill's own run is written (git-ignored outputs/), as in each bill's overlay command plus --out-dir.
RUN_FILES = {"hb2186": "outputs/bill_hb2186/run_42.json", "sb1346": "outputs/bill_sb1346/run_42.json"}
PATH_RX = re.compile(r"^(scenarios\[[a-z_]+\]|[a-z_]+)(\.[a-z0-9_]+)*$")


def check_result(spec: dict, where: str) -> dict:
    """A bill's result read from its run: a total and its parts, each a path into the run JSON
    (`scenarios[<scenario>].…` or `<block>.…`). An ADU-types part must name a type cli/run.ts reports."""
    run_ts = (ROOT / "cli/run.ts").read_text()
    for name, path in [("total", spec["total"]), *spec["parts"].items()]:
        if not PATH_RX.match(path):
            raise ValueError(f"{where}: result path {path!r} is not scenarios[<id>].… or <block>.…")
        if path.startswith("adu_all_types_scenario.parts_on_shared_lots."):
            comp = path.split(".")[2]
            if comp != name:
                raise ValueError(f"{where}: result part {name} points at shared-ledger part {comp}")
            if comp != "detached" and f'"{comp}"' not in run_ts:
                raise ValueError(f"{where}: result part {name}: {comp} is not an ADU type cli/run.ts reports")
        if path.startswith("adu_types_variant.components."):
            comp = path.split(".")[2]
            if f'"{comp}"' not in run_ts:
                raise ValueError(f"{where}: result part {name}: {comp} is not an ADU type cli/run.ts reports")
            if comp != name:
                raise ValueError(f"{where}: result part {name} points at component {comp}")
    return spec


def check_coverage(spec: dict, clause_ids: set[str], where: str) -> dict:
    """The coverage reading: which municipalities the bill reaches, on which clauses, and whose call it is."""
    for k in ("reading", "basis_clauses", "covers", "status"):
        if not spec.get(k):
            raise ValueError(f"{where}: coverage needs {k}")
    missing = [c for c in spec["basis_clauses"] if c not in clause_ids]
    if missing:
        raise ValueError(f"{where}: coverage cites clauses that do not exist: {missing}")
    alt = spec.get("narrower_reading")
    if alt and not FLAGS["exclude-places"].match(alt.get("exclude_places", "")):
        raise ValueError(f"{where}: narrower_reading.exclude_places is not an --exclude-places value")
    return spec


def resolve(run: dict, path: str):
    """Value at a result path in a run JSON (`scenarios[<id>]` picks the scenario by its id)."""
    head, *rest = path.split(".")
    m = re.match(r"^scenarios\[([a-z_]+)\]$", head)
    if m:
        node = next((s for s in run.get("scenarios", []) if s.get("scenario") == m.group(1)), None)
        if node is None:
            raise ValueError(f"{path}: scenario {m.group(1)} not in the run")
    elif head in run:
        node = run[head]
    else:
        raise ValueError(f"{path}: block {head} not in the run")
    for k in rest:
        if not isinstance(node, dict) or k not in node:
            raise ValueError(f"{path}: {k} not in the run")
        node = node[k]
    return node


def q3(x: dict) -> dict:
    return {k: x[k] for k in ("p10", "p50", "p90")}


def extract_results(defs: dict[str, dict]) -> dict:
    """Each ADU bill's own run, reduced to what the comparison cites: run ID, command, file hash, the all-types headline
    and its parts (the same paths on both runs; both bills allow every ADU type), plus the two big cities' counties."""
    hb = defs["hb2186.json"]
    spec = hb["overlay"]["result"]
    out = {"note": ("Extract of the ADU bill runs (bills/reader.py results, D-175). Each run is its bill's overlay command "
                    "with --out-dir; the full run JSONs are git-ignored. Five-year totals 2027–2031, homes relative to current law."),
           "parts_from": hb["bill"], "runs": {}}
    for key, rel in RUN_FILES.items():
        raw = (ROOT / rel).read_bytes()
        run = json.loads(raw)
        d = defs[f"{key}.json"]
        counties = {c["name"]: q3(c["five_year_total"]) for c in resolve(run, "scenarios[adu_benchmark].counties")
                    if c["name"] in ("Philadelphia County", "Allegheny County")}
        out["runs"][d["bill"]] = {
            "run_file": rel, "run_sha256": hashlib.sha256(raw).hexdigest(), "run_id": run["run_id"],
            "command": run["reproduce"]["command"], "model_code_sha256": run["reproduce"]["model_code_sha256"],
            "total": q3(resolve(run, spec["total"])),
            "parts": {k: q3(resolve(run, v)) for k, v in spec["parts"].items()},
            "detached_by_county": counties,
            **({"approval_clock_separate": q3(run["approval_clock_scenario"]["increment_vs_baseline"]["five_year_total"])}
               if "approval_clock_scenario" in run else {}),
        }
    return out


REPRODUCE_PREFIXES = ("make setup && make data && ", "make setup && make data-live && ")  # D-292: a run on live data says data-live


def run_command(reproduce_command: str) -> str:
    """The `node cli/run.ts …` part of a run's reproduce command."""
    for pre in REPRODUCE_PREFIXES:
        if reproduce_command.startswith(pre):
            return reproduce_command.removeprefix(pre)
    return reproduce_command


def check_results(res: dict, defs: dict[str, dict]) -> dict:
    """The committed extract must come from runs of the bills' current overlay commands, with the House bill's
    current result parts."""
    hb = defs["hb2186.json"]
    if res.get("parts_from") != hb["bill"]:
        raise ValueError(f"{RESULTS.relative_to(ROOT)}: parts_from is not {hb['bill']} — re-run `results`")
    for key in RUN_FILES:
        d = defs[f"{key}.json"]
        r = res["runs"][d["bill"]]
        if set(r["parts"]) != set(hb["overlay"]["result"]["parts"]):
            raise ValueError(f"{RESULTS.relative_to(ROOT)}: {d['bill']} parts differ from {hb['bill']}'s overlay.result — re-run `results`")
        if run_command(r["command"]) != d["overlay"]["command"]:
            raise ValueError(f"{RESULTS.relative_to(ROOT)}: {d['bill']} run command {r['command']!r} is not its overlay "
                             f"command {d['overlay']['command']!r} — re-run the bill and `results`")
    return res


# --------------------------------------------------------------------------- House vs Senate ADU


def compare(a: dict, b: dict, results: dict | None = None) -> dict:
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
                "parameters": sorted({p for c in cs for p in ([c["model"]["parameter"]] if "parameter" in c["model"] else list(c["model"].get("parameter_ranges", {})))}),
            }
        va, vb = side[a["bill"]]["values"], side[b["bill"]]["values"]
        rows.append({"topic": topic, "differs": va != vb or not ta.get(topic) or not tb.get(topic), **side})
    ex_a = {m["place_fips"] for m in a["municipal_exclusions"]}
    ex_b = {m["place_fips"] for m in b["municipal_exclusions"]}
    sa, sb = a["overlay"]["set"], b["overlay"]["set"]
    fa, fb = a["overlay"]["flags"], b["overlay"]["flags"]
    return {
        "schema_version": 1,
        "bills": [a["bill"], b["bill"]],
        "printers_numbers": {a["bill"]: a["printers_number"], b["bill"]: b["printers_number"]},
        "overlay_set_diff": {k: {a["bill"]: sa.get(k), b["bill"]: sb.get(k)} for k in sorted(set(sa) | set(sb)) if sa.get(k) != sb.get(k)},
        "overlay_flags_diff": {k: {a["bill"]: fa.get(k), b["bill"]: fb.get(k)} for k in sorted(set(fa) | set(fb)) if fa.get(k) != fb.get(k)},
        "commands": {a["bill"]: a["overlay"]["command"], b["bill"]: b["overlay"]["command"]},
        "scenario": {a["bill"]: a["overlay"]["scenario"], b["bill"]: b["overlay"]["scenario"]},
        "excluded_only_by": {
            a["bill"]: [m for m in a["municipal_exclusions"] if m["place_fips"] not in ex_b],
            b["bill"]: [m for m in b["municipal_exclusions"] if m["place_fips"] not in ex_a],
        },
        "reach": {
            d["bill"]: [{"document": src, **{k: c[k] for k in ("page", "line", "quote")}, **({"reading": c["reading"]} if "reading" in c else {})}
                        for cl in d["clauses"] if cl["topic"] == "jurisdiction"
                        for src, c in [(f"{d['bill']} PN {d['printers_number']}", cl["citation"])] + [(x["document"], x) for x in cl.get("supporting_citations", []) if not x.get("caveat")]]
            for d in (a, b)
        },
        "topics": rows,
        # The coverage reading and its noted alternative; who decided it stays in the bill file (coverage.status).
        **({"coverage": {d["bill"]: {k: v for k, v in d["coverage"].items() if k != "status"} for d in (a, b) if "coverage" in d}}
           if "coverage" in a or "coverage" in b else {}),
        **({"results": results} if results else {}),
        "note": (
            "Topic values are what each bill's clauses say (read from the quoted text). Model mapping per topic: "
            "set = a --set pin; flag = a scenario input (--exclude-places; --approval-clock pa_sb1346 for SB 1346's "
            "14-day ADU deemed approval over every ADU its clause covers, run as a proposal with its own increment, E-080, E-083); default / structural = the model already "
            "matches; not_modeled = no model input. The difference that matters most for homes is reach: HB 2186 "
            "amends Title 53, whose 'Municipality' includes every city, so it reaches Philadelphia and Pittsburgh; "
            "SB 1346 amends the Municipalities Planning Code, whose 'Municipality' (section 107) covers cities of "
            "the second class A and third class, so it leaves out Philadelphia (first class) and Pittsburgh (second "
            "class): the MPC's § 107 does not name first- or second-class cities, so Philadelphia and Pittsburgh are treated as excluded; whether \"home rule municipality\" brings them in is a question for counsel (D-204). The SB 1346 run applies that reading: Philadelphia County drops out and Allegheny County's "
            "increment is scaled by the share of its homes in the rest of the county. HB 2186 covers Philadelphia and Pittsburgh "
            "(Title 53 reading; coverage.status, D-175). Results (when bills/results/pa_adu_runs.json is "
            "present): each bill's own run, headlined on all ADU types (both bills allow detached, attached and interior "
            "ADUs; D-175), with detached ADUs and each other type as their own parts; SB 1346's 14-day clause "
            "stays a separate line, never in the total."
        ),
    }


# --------------------------------------------------------------------------- commands


def load_rules() -> dict[str, dict]:
    return {f.stem: yaml.safe_load(f.read_text()) for f in sorted(RULES.glob("*.yaml"))}


def build_all() -> dict[str, dict]:
    manifest = {e["id"]: e for e in json.loads(MANIFEST.read_text())["sources"]}
    assumptions = load_assumptions()
    out = {f"{k}.json": read_bill(r, manifest, assumptions) for k, r in load_rules().items()}
    results = check_results(json.loads(RESULTS.read_text()), out) if RESULTS.exists() else None
    out["adu_hb2186_vs_sb1346.json"] = compare(out["hb2186.json"], out["sb1346.json"], results)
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


def cmd_results() -> None:
    """Write the committed extract of the ADU bill runs (needs the run files from each bill's overlay command)."""
    manifest = {e["id"]: e for e in json.loads(MANIFEST.read_text())["sources"]}
    assumptions = load_assumptions()
    defs = {f"{k}.json": read_bill(r, manifest, assumptions) for k, r in load_rules().items()}
    res = check_results(extract_results(defs), defs)
    RESULTS.parent.mkdir(parents=True, exist_ok=True)
    RESULTS.write_text(dumps(res))
    print(f"wrote {RESULTS.relative_to(ROOT)}")


def cmd_fetch() -> None:
    import pypdf

    from pipeline.http import download, sha256_of

    doc = json.loads(MANIFEST.read_text())
    today = dt.date.today().isoformat()
    for e in doc["sources"]:
        pdf = RAW / f"{e['id']}.pdf"
        info = download(e["pdf_url"], pdf)
        pages = e.get("excerpt_pages")
        text = pdf_to_lines(pdf, pages)
        (ROOT / e["text_path"]).write_text(text)
        changed = e.get("pdf_sha256") not in (None, info["sha256"])
        how = (f"pypdf {pypdf.__version__}; excerpt of page(s) {', '.join(map(str, pages))}, non-empty lines counted from the top of each page as 'p<page> l<line>: text'"
               if pages else f"pypdf {pypdf.__version__} layout mode; numbered lines kept as 'p<page> l<line>: text', whitespace collapsed")
        e.update({"retrieved": today, "pdf_sha256": sha256_of(pdf), "pdf_bytes": pdf.stat().st_size,
                  "text_sha256": sha256_text(text), "extraction": how})
        print(f"{e['id']}: {info['bytes']:,} bytes, sha256 {info['sha256'][:12]}{'  (CHANGED since last fetch)' if changed else ''}")
    MANIFEST.write_text(dumps(doc))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("command", choices=["fetch", "read", "check", "results"])
    a = ap.parse_args(argv)
    if a.command == "fetch":
        cmd_fetch()
    elif a.command == "results":
        cmd_results()
    elif a.command == "read":
        cmd_read()
    else:
        return cmd_check()
    return 0


if __name__ == "__main__":
    sys.exit(main())
