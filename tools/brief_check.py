"""Brief number validator — Rules Gate R14 (D-170; CLAUDE.md §15 "number validator", Phase 7).

What:   Checks every number in the generated briefs (docs/generated/**/*.md, *.html, *.pdf) against the committed
        run JSON each brief cites. A number passes only if it sits in an anchor that names its source and JSON
        Pointer (RFC 6901) and a rounding rule, and the shown text matches the value under that rule. A digit
        anywhere else in the visible text fails ("number without an anchor"), except in a labelled literal of a
        narrow, listed kind (the 80% interval, quantile names, the challenge's benchmark definitions, decision and
        section references). PDFs must be prints of the current HTML (hash recorded at print time) and every number in
        a PDF's text must appear in that HTML.
Why:    Text, tables and model output drift apart unless a machine checks them (BRIEF standard; CLAUDE.md §14c).
        Written independently of the generator (pipeline/briefs.py): it re-reads the JSON and re-applies each rule
        from the shown text, so a formatting bug in the generator fails here.
Inputs: docs/generated/** and the sources each file names (docs/generated/runs/*.json, bills/definitions/*.json).
Output: a list of problems (empty = pass) and counts; exit 1 on any problem.

Anchor markup (the same inline HTML in Markdown and HTML files):
  <span class="n" data-src="run" data-path="/scenarios/0/increment_vs_baseline/five_year_total/p10" data-rule="sig2">2,100</span>
  rules: exact | int | sig2 | sig3 | dp1 | dp2 | pct (value is a share; shown ×100, data-dp decimals) |
         pct_of (100 × path ÷ path2, data-dp decimals) | str (text = string value) | prefix (text starts the string,
         at least 8 characters) | keynum (number = the last number in the pointer's final token) |
         odds_q (shown "a in b" = 1 − NN/100 for a pointer ending in pNN) | odds_qle (shown "a in b" = NN/100) |
         pct_under_log (a median signed log error v, actual over estimate, shown as the share the estimate runs under:
         100 × (1 − e^−v), whole percent) | pct_over_log (the same v shown as the share the estimate runs over:
         100 × (e^−v − 1), whole percent) | ratio_exp_neg (D-223: a log error v shown as a whole-number ratio,
         e^−v to the nearest whole number)
  <span class="k" data-lit="interval">80%</span>   literal kinds: see LITERALS below
Sources: HTML <meta name="glassbox-sources" content='{"run": "docs/generated/runs/pa.json", ...}'>;
         Markdown first line <!-- glassbox-sources: {...} -->.
Usage:  uv run python tools/brief_check.py [--root .]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

GENERATED = "docs/generated"
SOURCE_PREFIXES = ("docs/generated/runs/", "bills/definitions/", "validation/experiments/", "validation/baseline_cycle_bias.json",
                   "validation/calibration_card.json",  # D-222: the Portland retrocast in the missing-middle limits
                   "validation/evidence/k01_output_response.json",  # D-224: the long-run literature note beside fee and parking results
                   "validation/humming.json", "validation/sensitivity_sobol.json",  # D-228: generated document blocks
                   "validation/experiments/e166/headlines.json",  # D-226: the σ-shape sensitivity (also under validation/experiments/; kept explicit)
                   "validation/input_medians.json",  # D-230: stated central values beside their draw medians
                   "validation/sweep/judge_sweep.json",  # D-236: the judge sweep report
                   "validation/revision1/sensitivity.json")  # D-287: the Census-basis sensitivity beside missing-middle results
# Deliverables outside docs/generated/ (Paul, 2026-10-19: remaining documents; numbers anchored for R14). CHECKED_DOCS are checked like a brief (every
# digit anchored). ANCHORED_DOCS carry many cited records, dates and section numbers, so only their anchors are checked:
# each anchor must match its source, and digits outside anchors are not read.
CHECKED_DOCS = ("docs/POLICY_SCENARIO_COMPARISON.md",)
RECORD_DOCS = ("docs/DECISIONS.md", "docs/JUDGE-SWEEP.md")  # D-226: the decision record anchors its σ-shape figures; D-236: the judge sweep (diagnosis); neither is a bias-disclosure document
ANCHORED_DOCS = ("docs/MODEL_ASSUMPTIONS_OVERVIEW.md", "docs/MODEL_AND_ASSUMPTIONS.md", "docs/EXTERNAL-BENCHMARKS.md", "docs/TUNING-PROGRAM.md", "docs/G3-DESIGN.md")  # TUNING-PROGRAM: D-207; G3-DESIGN: D-212
# Bias disclosure (Paul, 2026-10-19): wherever the baseline bias is disclosed, both the expansion-period figure and the
# full-cycle figure, anchored to the cycle file so they follow it when it is regenerated. BIAS_DOCS must cite both;
# any other checked file that cites one must cite the other.
CYCLE = "validation/baseline_cycle_bias.json"
BIAS_POINTERS = ("/windows/e058_existing/overall/median_signed_log_error", "/windows/full_cycle/overall/median_signed_log_error")
BIAS_DOCS = CHECKED_DOCS + ANCHORED_DOCS
PDF_SOURCES = "docs/generated/pdf_sources.json"

# Literal kinds: text that contains digits but is not a model number. Each kind is a closed list or a narrow pattern.
LITERALS: dict[str, object] = {
    "interval": {"80%"},
    "quantile": {"P05", "P10", "P50", "P90", "P95"},
    # Benchmark definitions fixed by the challenge (docs/CHALLENGE_SPEC.md), and the Treasury maturity.
    "def": {"600 sq ft", "2–6", "3 stories", "$50,000", "50%", "10-year",
            "15 minutes"},  # D-239/D-279: the frequent-bus standard (PRC 21155(b) service interval)
    # Decision, experiment, weakness and limit references; statute sections.
    "ref": {"K7", "E-166", "limit 43", "input medians", "E-065", "E-117", "limit 23", "Title 53", "E-043", "E-058", "E-108b", "T2", "T9", "limit 32", "D-093", "D-175", "53 Pa.C.S. § 2962", "§ 18", "§ 107",
            # D-222: the missing-middle limits (Model and Assumptions limits 3, 4, 5, 13, 33; D-099; E-107, E-108c)
            "limit 3", "limit 4", "limit 5", "limit 13", "limit 33", "D-099", "E-107", "E-108c", "E-074", "D-113",
            # D-228: references in the generated document blocks
            "D-207", "D-078", "E-061", "D-086", "D-220", "D-228", "make humming",
            # D-245: the vintage audit (back-tested on revised historical data)
            "D-245",
            # D-251: missing-middle cost scaling disclosed as a known limit
            "limit 46",
            # D-252: ADU rate base disclosed as a known limit
            "limit 47", "limit 51",
            # D-271: the district shortage balance shown as not assessed (D-246)
            "D-246",
            # D-273: retrocast override settings, deferred checks and the pre-freeze disclosures (limits 52-59)
            "D-252", "D-273", "D-083", "D-084", "limit 52", "limit 53", "limit 54", "limit 55", "limit 56", "limit 57", "limit 58", "limit 59",
            # D-279: SEPTA's frequent-bus stops not included for Pennsylvania
            "D-279",
            # D-287: the Census-basis sensitivity note beside missing-middle and HB 2185 results
            "D-287", "HB 2185", "D-281"},
    # D-222: digit runs inside Model and Assumptions limit titles quoted in briefs (limit 3: "No cost step for 3–6 home buildings")
    # and the scored measure's building size ("2–4 unit buildings").
    "lim": {"3–6", "2–4"},
}

# Text fields whose quoted strings may contain digits (identifiers, vintages, and the run's own labels, notes and
# method text, quoted verbatim). Any other field anchored with rule str must be digit-free, so a number cannot ride
# into a brief inside an unchecked string. `prefix` is limited to checksums and timestamps.
QUOTE_FIELDS = {
    "run_id", "model_code_sha256", "command", "source", "version", "assumptions_versions", "note",
    "bill", "title", "prime_sponsor", "session", "as_of", "last_action", "section", "reading",
    "label", "variant", "what_if", "limits", "method", "measure", "not_additive", "why_decisive", "assumption",
    "origins",  # D-228: the origin-safe start years, quoted as identifiers
    "district",  # D-205: legislative district identifiers ("001"), quoted as identifiers, not numbers
    "lens_band",  # D-237 (V6): the Five Lenses threshold register's band text (docs/LENSES-THRESHOLDS.md), quoted verbatim
    "fragile_on",  # D-244: the register line (check label) and the value it moves to, quoted
}
PREFIX_FIELDS = {"model_code_sha256", "table_sha256", "fetched_at"}

NUMBER_TEXT = re.compile(r"^[−+-]?\$?\d[\d,]*(?:\.\d+)?(?:%|×)?$")
ODDS_TEXT = re.compile(r"^(\d+) in (\d+)$")


def pointer_get(doc, pointer: str):
    """RFC 6901 JSON Pointer lookup; raises KeyError/IndexError when the path does not exist."""
    if pointer == "":
        return doc
    if not pointer.startswith("/"):
        raise KeyError(f"pointer must start with '/': {pointer}")
    for raw in pointer[1:].split("/"):
        tok = raw.replace("~1", "/").replace("~0", "~")
        if isinstance(doc, list):
            if not tok.isdigit() or (len(tok) > 1 and tok.startswith("0")):
                raise KeyError(f"list index expected, got {tok!r}")
            doc = doc[int(tok)]
        elif isinstance(doc, dict):
            doc = doc[tok]
        else:
            raise KeyError(f"cannot descend into {type(doc).__name__} at {tok!r}")
    return doc


def quote_field(pointer: str) -> str:
    """The field a string anchor quotes: the last non-index token of its pointer."""
    toks = [t for t in pointer.split("/")[1:] if not t.isdigit()]
    return toks[-1].replace("~1", "/").replace("~0", "~") if toks else ""


def last_token(pointer: str) -> str:
    return pointer.rsplit("/", 1)[-1].replace("~1", "/").replace("~0", "~")


def shown_number(text: str) -> float:
    t = text.strip().replace(" ", "").replace(" ", "")
    if not NUMBER_TEXT.match(t):
        raise ValueError(f"not a number: {text!r}")
    t = t.replace(",", "").replace("−", "-").replace("$", "").rstrip("%×")
    return float(t)


def sig_digits(text: str) -> int:
    t = re.sub(r"[^\d.]", "", text)
    if "." in t:
        t = t.replace(".", "").lstrip("0")
    else:
        t = t.lstrip("0").rstrip("0")
    return max(len(t), 1)


def decimals(text: str) -> int:
    t = text.rstrip("%×")
    return len(t.split(".", 1)[1]) if "." in t else 0


def check_rule(rule: str, text: str, value, value2=None, pointer: str = "", dp: int = 0) -> str | None:
    """None if `text` shows `value` under `rule`, else the reason it does not."""
    def need_number(v):
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise ValueError(f"value is {type(v).__name__}, not a number")
        return float(v)

    try:
        field = quote_field(pointer)
        if rule == "str":
            if not (isinstance(value, str) and text == value):
                return f"text {text!r} != value {value!r}"
            if field == "district" and not (re.fullmatch(r"/district_increments/(lower|upper)/\d+/district|/districts/(lower|upper)/[0-9]{1,3}[A-Z]?/district", pointer) and re.fullmatch(r"[0-9]{1,3}[A-Z]?", text)):
                return f"district identifier {text!r} at {pointer!r}: only /district_increments/<chamber>/<i>/district ids are quoted"
            if re.search(r"\d", text) and field not in QUOTE_FIELDS:
                return f"string field {field!r} carries digits but is not a listed quote field"
            return None
        if rule == "prefix":
            if field not in PREFIX_FIELDS:
                return f"prefix rule on field {field!r} (checksums and timestamps only)"
            ok = isinstance(value, str) and len(text) >= 8 and value.startswith(text)
            return None if ok else f"text {text!r} is not an 8+ character prefix of {value!r}"
        if rule in ("odds_q", "odds_qle"):
            need_number(value)
            m = ODDS_TEXT.match(text.strip())
            q = re.fullmatch(r"p(\d\d)", last_token(pointer))
            if not m or not q:
                return f"odds need 'a in b' text and a pointer ending in pNN ({text!r}, {pointer})"
            shown = int(m.group(1)) / int(m.group(2))
            want = 1 - int(q.group(1)) / 100 if rule == "odds_q" else int(q.group(1)) / 100
            return None if abs(shown - want) < 1e-9 else f"odds {text!r} != {want:g}"
        if rule == "keynum":
            nums = re.findall(r"-?\d+(?:\.\d+)?", last_token(pointer))
            pointer_value_ok = value is not None
            if not nums or not pointer_value_ok:
                return f"no number in the pointer's last token ({pointer})"
            return None if shown_number(text) == float(nums[-1]) else f"text {text!r} != key number {nums[-1]}"
        d = shown_number(text)
        t = text.strip()
        if rule.startswith("pct"):
            pass
        elif t.endswith(("%", "×")) or "$" in t:
            return f"text {text!r}: unit signs belong outside a {rule} anchor"
        if rule == "ratio_exp_neg":
            # D-223: a log error shown as a whole-number ratio, exp(-value) to the nearest whole number.
            v = need_number(value)
            want = math.exp(-v)
            return None if "." not in t and abs(d - want) <= 0.5 + 1e-9 else f"text {text!r} is not exp(-{v!r}) = {want:.3g} to the nearest whole number"
        if rule == "exact":
            v = need_number(value)
            return None if d == v else f"text {text!r} != value {v!r}"
        if rule == "int":
            v = need_number(value)
            return None if abs(d - v) <= 0.5 and "." not in t else f"text {text!r} is not {v!r} to the nearest whole number"
        if rule in ("sig2", "sig3"):
            n = int(rule[-1])
            v = need_number(value)
            if v == 0:
                return None if d == 0 else f"text {text!r} != 0"
            tol = 0.5 * 10 ** (math.floor(math.log10(abs(v))) - n + 1)
            if sig_digits(text) > n:
                return f"text {text!r} shows more than {n} significant figures"
            return None if abs(d - v) <= tol * (1 + 1e-9) else f"text {text!r} is not {v!r} to {n} significant figures"
        if rule in ("dp1", "dp2"):
            n = int(rule[-1])
            v = need_number(value)
            if decimals(text) != n:
                return f"text {text!r} does not show {n} decimals"
            return None if abs(d - v) <= 0.5 * 10 ** -n * (1 + 1e-9) else f"text {text!r} is not {v!r} to {n} decimals"
        if rule in ("pct_under_log", "pct_over_log"):
            v = need_number(value)
            want = 100 * (1 - math.exp(-v)) if rule == "pct_under_log" else 100 * (math.exp(-v) - 1)
            if decimals(text) != 0 or not text.strip().endswith("%"):
                return f"text {text!r} should be a whole percent"
            return None if abs(d - want) <= 0.5 + 1e-9 else f"text {text!r} != {want:.3g}%"
        if rule in ("pct", "pct_of"):
            v = need_number(value)
            if rule == "pct_of":
                b = need_number(value2)
                if b == 0:
                    return "pct_of with a zero denominator"
                v = v / b
            want = 100 * v
            if decimals(text) != dp or not text.strip().endswith("%"):
                return f"text {text!r} should show {dp} decimals and a % sign"
            return None if abs(d - want) <= 0.5 * 10 ** -dp * (1 + 1e-9) else f"text {text!r} != {want:.4g}%"
        return f"unknown rule {rule!r}"
    except ValueError as e:
        return str(e)


def literal_ok(kind: str, text: str) -> bool:
    allowed = LITERALS.get(kind)
    if allowed is None:
        return False
    if isinstance(allowed, set):
        return text in allowed
    return bool(allowed.fullmatch(text))


class _Scan(HTMLParser):
    """Walks visible text; collects anchors, literals and unanchored digits."""

    SKIP = {"style", "script", "head"}

    def __init__(self, allowed_tags: set[str] | None = None):
        super().__init__(convert_charrefs=True)
        self.allowed_tags = allowed_tags
        self.skip_depth = 0
        self.span: dict | None = None
        self.items: list[dict] = []  # anchors and literals, in order
        self.bare: list[str] = []    # unanchored text runs that contain a digit
        self.visible: list[str] = []
        self.title = ""
        self.h1 = ""
        self._in_title = self._in_h1 = False
        self.meta_sources: str | None = None
        self.errors: list[str] = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if self.allowed_tags is not None and tag not in self.allowed_tags:
            self.errors.append(f"tag <{tag}> in Markdown (escape '<' in text; only span and code are used)")
        if tag == "meta" and a.get("name") == "glassbox-sources":
            self.meta_sources = a.get("content")
        if tag == "title":
            self._in_title = True
        if tag in self.SKIP:
            self.skip_depth += 1
            return
        if tag == "h1":
            self._in_h1 = True
        if tag == "span" and ("data-path" in a or "data-lit" in a):
            if self.span is not None:
                self.errors.append("nested anchor spans")
            self.span = {**a, "text": ""}
        elif tag == "span" and self.span is not None:
            self.errors.append("a span inside an anchor")

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        if tag in self.SKIP:
            self.skip_depth -= 1
            return
        if tag == "h1":
            self._in_h1 = False
        if tag == "span" and self.span is not None:
            self.items.append(self.span)
            self.span = None

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        if self.skip_depth:
            return
        self.visible.append(data)
        if self._in_h1:
            self.h1 += data
        if self.span is not None:
            self.span["text"] += data
        elif re.search(r"\d", data):
            self.bare.append(data.strip())


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def load_sources(root: Path, rel: str, spec: str | None, cache: dict) -> tuple[dict, list[str]]:
    if not spec:
        return {}, [f"{rel}: no glassbox-sources declaration"]
    try:
        names = json.loads(spec)
    except json.JSONDecodeError as e:
        return {}, [f"{rel}: glassbox-sources is not JSON ({e})"]
    out, errs = {}, []
    for name, path in names.items():
        if not isinstance(path, str) or not path.startswith(SOURCE_PREFIXES) or ".." in path:
            errs.append(f"{rel}: source {name} -> {path!r} is not a committed run extract or bill definition")
            continue
        p = root / path
        if not p.is_file():
            errs.append(f"{rel}: source {name} -> {path} does not exist")
            continue
        if path not in cache:
            cache[path] = json.loads(p.read_text())
        out[name] = cache[path]
    return out, errs


def check_text_file(root: Path, path: Path, cache: dict, anchors_only: bool = False,
                    cited: set | None = None) -> tuple[list[str], int, str]:
    """anchors_only: check every anchor against its source but not digits outside anchors (ANCHORED_DOCS).
    cited: if given, collects (source file, pointer) for every number anchor."""
    rel = path.relative_to(root).as_posix()
    raw = path.read_text()
    scan = _Scan({"span", "code"} if path.suffix == ".md" and not anchors_only else None)
    if path.suffix == ".md":
        m = re.match(r"<!-- glassbox-sources: (.*?) -->\n", raw)
        spec = m.group(1) if m else None
        body = re.sub(r"<!--.*?-->", "", raw, flags=re.S)
        body = re.sub(r"\]\([^)\s]*\)", "]", body)  # link targets are addresses, not shown text
        scan.feed(body)
        heading = re.search(r"^# (.+)$", body, flags=re.M)
        h1 = re.sub(r"<[^>]+>", "", heading.group(1)) if heading else ""
        title = None
    else:
        scan.feed(raw)
        spec, h1, title = scan.meta_sources, scan.h1, scan.title
    scan.close()
    problems = [f"{rel}: {e}" for e in scan.errors]
    if title is not None and norm(title) != norm(h1):
        problems.append(f"{rel}: <title> {norm(title)!r} differs from the h1 {norm(h1)!r}")
    sources, errs = load_sources(root, rel, spec, cache)
    problems += errs
    try:
        src_paths = json.loads(spec) if spec else {}
    except json.JSONDecodeError:
        src_paths = {}
    for run in [] if anchors_only else scan.bare:
        problems.append(f"{rel}: number without an anchor in {run[:80]!r}")
    checked = 0
    for it in scan.items:
        text = it["text"]
        if "data-lit" in it:
            if not literal_ok(it["data-lit"], text):
                problems.append(f"{rel}: literal {text!r} is not an allowed {it['data-lit']!r} literal")
            continue
        src_name = it.get("data-src", "run")
        src = sources.get(src_name)
        if src is None:
            problems.append(f"{rel}: anchor {text!r} cites unknown source {src_name!r}")
            continue
        ptr, ptr2 = it.get("data-path", ""), it.get("data-path2")
        try:
            value = pointer_get(src, ptr)
            value2 = pointer_get(src, ptr2) if ptr2 else None
        except (KeyError, IndexError, ValueError) as e:
            problems.append(f"{rel}: {src_name}{ptr}: path not in the source ({e})")
            continue
        if it.get("data-rule") == "pct_of" and ptr2 is None:
            problems.append(f"{rel}: pct_of anchor {text!r} has no data-path2")
            continue
        why = check_rule(it.get("data-rule", ""), text, value, value2, ptr, int(it.get("data-dp", "0")))
        if why:
            problems.append(f"{rel}: {src_name}{ptr}: {why}")
        if cited is not None:
            cited.add((src_paths.get(src_name), ptr))
        checked += 1
    return problems, checked, norm(" ".join(scan.visible))


def check_pdf(root: Path, pdf: Path, html_visible: dict[str, str], recorded: dict) -> list[str]:
    rel = pdf.relative_to(root).as_posix()
    html_rel = rel[:-4] + ".html"
    html_path = root / html_rel
    if not html_path.is_file():
        return [f"{rel}: no HTML source {html_rel}"]
    problems = []
    want = hashlib.sha256(html_path.read_bytes()).hexdigest()
    if recorded.get(rel) != want:
        problems.append(f"{rel}: not printed from the current {html_rel} (re-run make briefs)")
    from pypdf import PdfReader
    text = " ".join(page.extract_text() or "" for page in PdfReader(str(pdf)).pages)
    # The same digits, counted (text extraction may read table cells out of order, and wrapping can split a token;
    # neither changes the count of each digit). The recorded hash above ties the PDF to the exact HTML.
    if sorted(re.findall(r"\d", text)) != sorted(re.findall(r"\d", html_visible.get(html_rel, ""))):
        problems.append(f"{rel}: the digits in the PDF differ from those in {html_rel}")
    return problems


def pdf_pages(path: Path) -> int:
    from pypdf import PdfReader
    return len(PdfReader(str(path)).pages)


def bias_problems(rel: str, cited: set, required: bool) -> list[str]:
    """Both bias figures, or neither (required: both)."""
    have = [p for p in BIAS_POINTERS if (CYCLE, p) in cited]
    # Any anchored bias figure (any cycle window or county type, or an experiment record's bias field) is a disclosure.
    discloses = any((src == CYCLE and ptr.endswith("median_signed_log_error")) or
                    (src or "").startswith("validation/experiments/") and "bias" in ptr for src, ptr in cited)
    if (required or discloses) and len(have) < len(BIAS_POINTERS):
        missing = [p for p in BIAS_POINTERS if p not in have]
        return [f"{rel}: baseline bias disclosure needs both the expansion-period and the full-cycle figure anchored to {CYCLE} (missing {missing})"]
    return []


def panel_problems(root: Path) -> list[str]:
    """D-254: a published run's sensitivity panel must have been built for that run's own flags. A panel read from the
    build-time cache carries the flags of the run that built it (sensitivity.computed_for); they must equal the run's own
    (reproduce.panel_flags). A panel computed in the run itself has no cache path and needs no check."""
    out = []
    for path in sorted((root / GENERATED / "runs").glob("*.json")):
        try:
            d = json.loads(path.read_text())
        except (json.JSONDecodeError, UnicodeDecodeError):
            continue
        sens = d.get("sensitivity") if isinstance(d, dict) else None
        if not isinstance(sens, dict) or not ({"cache", "scenarios", "baseline"} & sens.keys()):
            continue
        rel = path.relative_to(root).as_posix()
        own = (d.get("reproduce") or {}).get("panel_flags")
        if own is None:
            out.append(f"{rel}: reproduce.panel_flags missing: cannot show which run built the sensitivity panel (remake the run)")
        elif "cache" in sens and sens.get("computed_for") != own:
            out.append(f"{rel}: sensitivity panel was built by another run ({sens.get('computed_for')!r}, not this run's {own!r}): "
                       "delete outputs/cache and remake the run")
    return out


def check_tree(root: Path) -> tuple[list[str], dict]:
    gen = root / GENERATED
    problems: list[str] = []
    stats = {"files": 0, "numbers": 0, "pdfs": 0}
    cache: dict = {}
    for rel in CHECKED_DOCS + ANCHORED_DOCS + RECORD_DOCS:
        path = root / rel
        if not path.is_file():  # a test tree without the deliverables; the repository's own are checked by tests
            continue
        cited: set = set()
        p, n, _vis = check_text_file(root, path, cache, anchors_only=rel in ANCHORED_DOCS + RECORD_DOCS, cited=cited)
        problems += p + bias_problems(rel, cited, rel in BIAS_DOCS)
        stats["files"] += 1
        stats["numbers"] += n
    hp, hn = hero_problems(root)
    problems += hp
    stats["numbers"] += hn
    stats["files"] += 1 if hn else 0
    wp, wn = workspace_problems(root)
    problems += wp
    stats["numbers"] += wn
    stats["files"] += 2 if wn else 0
    if not gen.exists():
        return problems, stats
    problems += panel_problems(root)
    visible: dict[str, str] = {}
    for path in sorted(gen.rglob("*")):
        if not path.is_file() or path.suffix not in (".md", ".html"):
            continue
        cited = set()
        p, n, vis = check_text_file(root, path, cache, cited=cited)
        problems += p + bias_problems(path.relative_to(root).as_posix(), cited, False)
        stats["files"] += 1
        stats["numbers"] += n
        visible[path.relative_to(root).as_posix()] = vis
    pdfs = sorted(gen.rglob("*.pdf"))
    if pdfs:
        rec_path = root / PDF_SOURCES
        recorded = json.loads(rec_path.read_text()) if rec_path.is_file() else {}
        for pdf in pdfs:
            problems += check_pdf(root, pdf, visible, recorded)
            stats["pdfs"] += 1
        printed = {p.relative_to(root).as_posix()[:-4] for p in pdfs}
        for rel in visible:
            if rel.endswith(".html") and rel[:-5] not in printed:
                problems.append(f"{rel}: PDFs are present but this page has none (re-run make briefs-pdf)")
    return problems, stats


# --------------------------------------------------------------------------- hero prototype extract (R14 extension)
HERO_EXTRACT = "app/public/bundles/hero.json"


def hero_problems(root: Path) -> tuple[list[str], int]:
    """The hero prototype's compact extract (app/scripts/build-hero-bundles.ts; Paul, 2026-10-25): every figure is a
    P10 <= P50 <= P90 integer triple citing a recorded run (run ID, SHA-256) and a JSON Pointer. Checked against the
    committed outputs it overlaps (each bill run's ID and SHA-256 against the PA answer bundle's record; the bundle's top
    counties; HB 2185's committed run extract) and, where the run files are present (GLASSBOX_FREEZE3_OUTPUTS, else
    <root>/outputs), each run file's SHA-256 against its record and every figure against the value at its pointer.
    Returns (problems, numbers checked)."""
    import hashlib
    import os
    path = root / HERO_EXTRACT
    if not path.is_file():
        return [], 0
    rel = HERO_EXTRACT
    doc = json.loads(path.read_text())
    probs: list[str] = []
    n = 0
    runs = doc.get("runs", {})
    pinned = os.environ.get("GLASSBOX_FREEZE3_OUTPUTS")  # set: every recorded run file must be there and match
    outputs = Path(pinned or (root / "outputs"))
    loaded: dict[str, object] = {}

    def run_doc(key: str):
        if key not in loaded:
            rec = runs[key]
            f = (root if rec.get("committed") else outputs) / rec["path"]
            raw = f.read_bytes() if f.is_file() else None
            if raw is not None and hashlib.sha256(raw).hexdigest() == rec["sha256"]:
                loaded[key] = json.loads(raw)
            else:  # without the pinned folder, a missing or different file is another run: not compared
                if pinned or rec.get("committed"):
                    probs.append(f"{rel}: run {key} ({rec['path']}) {'missing from' if raw is None else 'SHA-256 differs in'} {pinned}")
                loaded[key] = None
        return loaded[key]

    def check(where: str, key: str, ptr: str, fig: dict) -> None:
        nonlocal n
        vals = [fig.get(k) for k in ("p10", "p50", "p90")]
        if key not in runs:
            probs.append(f"{rel}: {where} cites unrecorded run {key}")
            return
        if not all(isinstance(v, int) for v in vals) or not vals[0] <= vals[1] <= vals[2]:
            probs.append(f"{rel}: {where} is not an ordered P10/P50/P90 triple")
            return
        n += 3
        d = run_doc(key)
        if d is not None:
            try:
                q = pointer_get(d, ptr)
            except (KeyError, IndexError):
                probs.append(f"{rel}: {where}: pointer {ptr} not in run {key}")
                return
            if [q.get("p10"), q.get("p50"), q.get("p90")] != vals:
                probs.append(f"{rel}: {where} differs from run {key} at {ptr}")

    for key, rec in runs.items():
        if not all(rec.get(k) for k in ("path", "run_id", "sha256")):
            probs.append(f"{rel}: run {key} lacks path, run_id or sha256")
    for b in doc.get("baselines", []):
        check(f"baseline {b['abbr']}", b["run"], b["pointer"], b)
        pub = f"docs/generated/runs/{b['abbr'].lower()}.json"
        if (root / pub).is_file():  # a state with a published run shows that run's baseline (Paul, 2026-10-25)
            rec = runs.get(b["run"], {})
            if not rec.get("committed") or rec.get("path") != pub:
                probs.append(f"{rel}: baseline {b['abbr']} does not cite its published run {pub}")
            bundle = root / f"app/public/bundles/{b['abbr'].lower()}/answers.json"
            if bundle.is_file():
                q = json.loads(bundle.read_text())["context"]["baseline_five_year"]
                if [b["p10"], b["p50"], b["p90"]] != [q["p10"], q["p50"], q["p90"]]:
                    probs.append(f"{rel}: baseline {b['abbr']} differs from {bundle.relative_to(root)}")
    pa = json.loads((root / "app/public/bundles/pa/answers.json").read_text())
    for bill, entry in doc.get("counties", {}).get("PA", {}).items():
        choice = next((c for c in pa["choices"] if c["id"] == bill), None)
        k = entry.get("typical")
        if not choice or not k:
            continue
        ref = pa["runs"][choice["run"]]
        rec = runs.get(k["run"], {})
        if rec.get("run_id") != ref["run_id"] or rec.get("sha256") != ref["run_json_sha256"]:
            probs.append(f"{rel}: {bill} run record differs from the PA answer bundle's (run ID or SHA-256)")
        for i, r in enumerate(k["rows"]):
            check(f"{bill} county {r['geoid']}", k["run"], f"{k['pointer']}/{i}/five_year_total", r)
        for t in choice["top_counties"]:
            r = next((x for x in k["rows"] if x["name"] == t["name"]), None)
            if not r or [r["p10"], r["p50"], r["p90"]] != [t["five_year"]["p10"], t["five_year"]["p50"], t["five_year"]["p90"]]:
                probs.append(f"{rel}: {bill} {t['name']} differs from the PA answer bundle's top counties")
        if bill == "hb2185":
            ext = json.loads((root / "docs/generated/runs/pa_hb2185.json").read_text())
            ec = next((s.get("counties") for s in ext["scenarios"] if s.get("scenario") == choice["scenario"]), None) or []
            if [(c["geoid"], c["five_year_total"]["p10"], c["five_year_total"]["p50"], c["five_year_total"]["p90"]) for c in ec] != \
                    [(r["geoid"], r["p10"], r["p50"], r["p90"]) for r in k["rows"]]:
                probs.append(f"{rel}: hb2185 counties differ from docs/generated/runs/pa_hb2185.json")
    return probs, n


# --------------------------------------------------------------------------- workspace extracts (R14 extension, Phase C)
WORKSPACE = "app/public/bundles/pa/workspace.json"
HISTORY = "app/public/bundles/pa/history.json"


def workspace_problems(root: Path) -> tuple[list[str], int]:
    """The workspace's forecast extract (app/scripts/build-workspace.ts): every cite { run, ptr, q } holds ordered
    P10 <= P50 <= P90 integer triples of a recorded run; each run record (run ID, SHA-256) equals the committed PA answer
    bundle's; with GLASSBOX_FREEZE3_OUTPUTS set, each run file must be there with that SHA-256 and every cite must equal
    the value at its pointer. The permit history (pipeline/workspace_history.py): county and state figures equal the
    Census BPS county files wherever those files are present with the recorded SHA-256 (the district allocation is
    rebuilt and compared by tests/python/test_workspace_history.py). Returns (problems, numbers checked)."""
    import hashlib
    import os
    probs: list[str] = []
    n = 0
    path = root / WORKSPACE
    if path.is_file():
        doc = json.loads(path.read_text())
        pa = json.loads((root / "app/public/bundles/pa/answers.json").read_text())
        runs = doc.get("runs", {})
        for key, rec in runs.items():
            ref = pa["runs"].get(key)
            if not ref or rec.get("run_id") != ref["run_id"] or rec.get("sha256") != ref["run_json_sha256"]:
                probs.append(f"{WORKSPACE}: run {key} record differs from the PA answer bundle's")
        pinned = os.environ.get("GLASSBOX_FREEZE3_OUTPUTS")
        loaded: dict[str, object] = {}

        def run_doc(key: str):
            if pinned and key not in loaded:
                f = Path(pinned) / runs[key]["path"]
                raw = f.read_bytes() if f.is_file() else None
                if raw is None or hashlib.sha256(raw).hexdigest() != runs[key]["sha256"]:
                    probs.append(f"{WORKSPACE}: run {key} ({runs[key]['path']}) missing or changed in {pinned}")
                    loaded[key] = None
                else:
                    loaded[key] = json.loads(raw)
            return loaded.get(key)

        def ok(t) -> bool:
            return isinstance(t, list) and len(t) == 3 and all(isinstance(v, int) for v in t) and t[0] <= t[1] <= t[2]

        def walk(x, where: str) -> None:
            nonlocal n
            if isinstance(x, dict) and {"run", "ptr", "q"} <= x.keys():
                q = x["q"]
                series = q if q and isinstance(q[0], list) else [q]
                if x["run"] not in runs or not all(ok(t) for t in series):
                    probs.append(f"{WORKSPACE}: {where}: not ordered P10/P50/P90 triples of a recorded run")
                    return
                n += 3 * len(series)
                d = run_doc(x["run"])
                if d is not None:
                    try:
                        v = pointer_get(d, x["ptr"])
                    except (KeyError, IndexError):
                        probs.append(f"{WORKSPACE}: {where}: pointer {x['ptr']} not in run {x['run']}")
                        return
                    vv = v if isinstance(v, list) else [v]
                    if [[e["p10"], e["p50"], e["p90"]] for e in vv] != series:
                        probs.append(f"{WORKSPACE}: {where} differs from run {x['run']} at {x['ptr']}")
                return
            if isinstance(x, dict):
                for k, v in x.items():
                    if k != "runs":
                        walk(v, f"{where}/{k}")
            elif isinstance(x, list):
                for i, v in enumerate(x):
                    walk(v, f"{where}/{i}")
        walk(doc, "")
    hpath = root / HISTORY
    if hpath.is_file():
        h = json.loads(hpath.read_text())
        years, types = h["years"], list(h["types"])
        for i, y in enumerate(years):
            rec = h["files"][str(y)]
            f = root / rec["county"]
            if not f.is_file() or hashlib.sha256(f.read_bytes()).hexdigest() != rec["county_sha256"]:
                continue  # inputs not present here (a clean checkout): the committed SHA-256 stands
            rows = {}
            for line in f.read_text(encoding="latin-1").splitlines():
                c = [x.strip() for x in line.split(",")]
                if len(c) >= 17 and c[0].isdigit() and c[1].zfill(2) == "42":
                    u = [int(c[k]) for k in (7, 10, 13, 16)]
                    rows["42" + c[2].zfill(3)] = [u[0], u[1] + u[2], u[3]]
            for g, v in rows.items():
                got = [h["counties"].get(g, {}).get(t, [None] * len(years))[i] for t in types]
                if got != v:
                    probs.append(f"{HISTORY}: county {g} {y} differs from {rec['county']}")
                n += 3
            if [h["state"][t][i] for t in types] != [sum(v[k] for v in rows.values()) for k in range(3)]:
                probs.append(f"{HISTORY}: state {y} is not the sum of the county file")
    return probs, n


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=str(Path(__file__).resolve().parent.parent))
    args = ap.parse_args()
    problems, stats = check_tree(Path(args.root))
    for p in problems:
        print(p)
    print(f"brief_check: {stats['numbers']} anchored numbers in {stats['files']} files, {stats['pdfs']} PDFs; "
          f"{len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
