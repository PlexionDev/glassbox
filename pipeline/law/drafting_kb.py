"""Pennsylvania drafting-conventions knowledge base (GENERATORS-SPEC Part 1, Agent A; PLAN-A, approved 2026-10-25, D-291).

What:   build  writes packages/law/data/drafting/pa.json (statewide bill profile) and pa_local.json (local ordinance
               profile) from the rule definitions below and the committed sample fixtures
               (packages/law/fixtures/drafting/pa_sample.json, pa_local_sample.json, pa_local_statutes.json). For each
               observed rule it counts, over the bills the rule applies to, how many match: compile set, holdout
               set, and the compile set by chamber; it picks evidence quotes (under 15 words, verbatim from a compile
               bill's segment). A convention below 80% on the compile set or on the holdout fails the build.
        check  rebuilds in memory and fails if the committed files differ.
Why:    Rules are written in our own words; every observed rule carries its counts and cited evidence, so the review
        (packages/law/tests/drafting.test.ts, the project lead's spot check) can test each one. The holdout bills are
        only counted, never used to choose a rule's wording or pattern.
Method: regular expressions over the fixture segments; the same semantics are re-implemented in the TypeScript test,
        which recomputes every count. No AI at run time; AI agents compiled the rules during development (disclosed in
        docs/AI-USE-LOG.md).
Usage:  uv run python -m pipeline.law.drafting_kb build | check
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FX = ROOT / "packages" / "law" / "fixtures" / "drafting"
OUT = ROOT / "packages" / "law" / "data" / "drafting"
THRESHOLD = 0.8
DASHES = re.compile("[–—]")

# ---------------------------------------------------------------------------------------------- field semantics


def items(seg: dict, field: str) -> list[str] | int:
    """The strings a rule's pattern is tested on (or a number, for count:<k>)."""
    if field.startswith("count:"):
        return int(seg.get("counts", {}).get(field[6:], 0))
    if field.startswith("window:"):
        return list(seg.get("windows", {}).get(field[7:], []))
    one = lambda k: [seg[k]] if seg.get(k) else []
    leads = list(seg.get("leads", []))
    amend = [l for l in leads if re.search(r" (?:is|are) (?:amended|repealed)", l)]
    return {"head": one("head"), "head_end": one("head_end"), "title": one("title"), "ordaining": one("ordaining"),
            "last_section": one("last_section"), "leads": leads, "amend": amend, "amend_first": amend[:1], "amend_rest": amend[1:],
            "sections": list(seg.get("sections", [])), "sections_first": list(seg.get("sections", []))[:1]}[field]


def holds(seg: dict, field: str, mode: str, pattern: str) -> bool:
    v = items(seg, field)
    if isinstance(v, int):
        return v > 0 if mode == "some" else v == 0
    rx = re.compile(pattern)
    if mode == "some":
        return any(rx.search(s) for s in v)
    if mode == "every":
        return bool(v) and all(rx.search(s) for s in v)
    if mode == "none":
        return not any(rx.search(s) for s in v)
    if mode == "every_not":
        return bool(v) and not any(rx.search(s) for s in v)
    raise ValueError(mode)


def applies(rec: dict, rule: dict) -> bool:
    a = rule.get("applies_to", {})
    if "targets" in a and rec.get("target") not in a["targets"]:
        return False
    if "enacted" in a and rec.get("enacted") != a["enacted"]:
        return False
    return all(holds(rec["segments"], r["field"], r["mode"], r["pattern"]) for r in a.get("requires", []))


def tally(recs: list[dict], rule: dict, test) -> dict:
    out = {}
    groups = {"compile": [r for r in recs if r.get("role", "compile") == "compile"], "holdout": [r for r in recs if r.get("role") == "holdout"]}
    if any(r.get("chamber") for r in recs):
        groups["compile_house"] = [r for r in groups["compile"] if r.get("chamber") == "H"]
        groups["compile_senate"] = [r for r in groups["compile"] if r.get("chamber") == "S"]
    for g, rs in groups.items():
        app = [r for r in rs if applies(r, rule)]
        out[g] = [sum(1 for r in app if test(r)), len(app)]
    return out


def quote_from(recs: list[dict], field: str, pattern: str, mode: str) -> dict | None:
    """First compile record whose item matches: up to 12 words from the match start, verbatim. A count field quotes
    from its window; an every_not or none rule quotes only through its own quote_pattern (passed as pattern)."""
    if field.startswith("count:"):
        field, pattern, mode = "window:" + field[6:], pattern or r"\S", "some"
    rx = re.compile(pattern)
    for r in recs:
        if r.get("role", "compile") != "compile":
            continue
        v = items(r["segments"], field)
        if isinstance(v, int) or mode in ("none", "every_not"):
            continue
        for s in v:
            m = rx.search(s)
            if m:
                q = " ".join(s[m.start():].split(" ")[:12]).strip()
                if q and q in s and not DASHES.search(q) and len(q.split()) < 15:
                    return {"source": r["id"], "cite": r.get("cite") or r["id"], "quote": q}
    return None


# ---------------------------------------------------------------------------------------------- rules: statewide

ACT = ["act"]
PACS = ["pacs"]
DEFS = [{"field": "count:definition_period_form", "mode": "some", "pattern": ""}]

RULES = [
    # title and enacting clause
    {"id": "pa_title_amending_act", "area": "title", "kind": "convention", "applies_to": {"targets": ACT},
     "rule": "A bill that amends an unconsolidated act opens its title with 'Amending the act of', the act's date and its Laws of Pennsylvania citation, then 'entitled' and the act's full title in quotation marks.",
     "form": "Amending the act of {act_date} ({pl_citation}), entitled \"{act_full_title},\"",
     "field": "head", "mode": "some", "pattern": r"Amending the act of [A-Z][a-z]+\.? \d{1,2}, \d{4} \(P\.L\.\d+, No\.\d+\), entitled \""},
    {"id": "pa_title_amending_pacs", "area": "title", "kind": "convention", "applies_to": {"targets": PACS},
     "rule": "A bill that amends the Consolidated Statutes opens its title with 'Amending Title', the title number and its name in parentheses, then 'of the Pennsylvania Consolidated Statutes'.",
     "form": "Amending Title {title_number} ({title_name}) of the Pennsylvania Consolidated Statutes,",
     "field": "head", "mode": "some", "pattern": r"Amending Titles? \d+ \(.{1,80}? of the Pennsylvania Consolidated Statutes, "},
    {"id": "pa_title_subject_phrase", "area": "title", "kind": "convention",
     "rule": "After the amended act, the title lists what the bill does, each item introduced by 'further providing for' (an existing subject) or 'providing for' (a new one); 'adopting', 'establishing', 'repealing' and 'making editorial changes' also occur.",
     "form": "{in_article_phrase} further providing for {existing_subject}; and providing for {new_subject}.",
     "field": "head_end", "mode": "some", "pattern": r"(?:further providing for|providing for|adopting|establishing|repealing|making (?:an )?editorial change)",
     "quote_pattern": r"in [a-z][a-z ,]{2,60}, further providing for"},
    {"id": "pa_title_article_phrase", "area": "title", "kind": "variant",
     "rule": "Where the amended act is divided into articles, chapters or parts, the subject list usually names the division first ('in fishing licenses, further providing for ...').",
     "forms": [{"id": "names_division", "field": "head_end", "mode": "some", "pattern": r"(?:,|\") in [a-z][^,;]{2,80}, (?:further )?providing"}]},
    {"id": "pa_caption_an_act", "area": "title", "kind": "convention", "applies_to": {"enacted": True},
     "rule": "The title is printed under the caption 'AN ACT'. (In introduced bills the caption line carries no margin number, so the extracted text starts at the title; the caption is printed there too.)",
     "form": "AN ACT", "field": "head", "mode": "some", "pattern": r"^AN ACT "},
    {"id": "pa_enacting_clause", "area": "enacting_clause", "kind": "convention",
     "rule": "The enacting clause follows the title, word for word the same in House and Senate bills.",
     "form": "The General Assembly of the Commonwealth of Pennsylvania hereby enacts as follows:",
     "field": "head_end", "mode": "some", "pattern": r"The General Assembly of the Commonwealth of Pennsylvania hereby enacts as follows:$"},
    # act sections and amending leads
    {"id": "pa_act_sections_numbered", "area": "section_numbering", "kind": "convention",
     "rule": "The bill's own sections are numbered 'Section 1.', 'Section 2.' and so on in order; each amending section is one instruction.",
     "form": "Section {n}.", "field": "last_section", "mode": "some", "pattern": r"^Section \d+\. "},
    {"id": "pa_lead_first_mention_act", "area": "amending_lead", "kind": "convention",
     "applies_to": {"targets": ACT, "requires": [{"field": "amend", "mode": "some", "pattern": r"\S"}]},
     "rule": "The first amending section names the unconsolidated act in full: its date, its Laws of Pennsylvania citation and 'known as' its short title.",
     "form": "Section {n}. Section {section} of the act of {act_date} ({pl_citation}), known as the {short_title}, is amended to read:",
     "field": "amend_first", "mode": "some", "pattern": r"[Tt]he act of [A-Z][a-z]+\.? \d{1,2}, \d{4} \(P\.L\.\d+, No\.\d+\), known as "},
    {"id": "pa_lead_later_mention_act", "area": "amending_lead", "kind": "convention",
     "applies_to": {"targets": ACT, "requires": [{"field": "amend_rest", "mode": "some", "pattern": r"\S"}]},
     "rule": "Later amending sections call it 'the act' and do not repeat its date or citation.",
     "form": "Section {n}. Section {section} of the act is amended to read:",
     "field": "amend_rest", "mode": "every_not", "pattern": r"the act of [A-Z][a-z]+\.? \d", "quote_pattern": r"Section \d+\. Sections? .{1,60} of the act (?:is|are) amended"},
    {"id": "pa_lead_first_mention_pacs", "area": "amending_lead", "kind": "convention",
     "applies_to": {"targets": PACS, "requires": [{"field": "amend", "mode": "some", "pattern": r"\S"}]},
     "rule": "The first amending section names the title in full: 'Title {n} of the Pennsylvania Consolidated Statutes'.",
     "form": "Section {n}. Section {section} of Title {title_number} of the Pennsylvania Consolidated Statutes is amended to read:",
     "field": "amend_first", "mode": "some", "pattern": r"Titles? \d+ of the Pennsylvania Consolidated Statutes (?:is|are) "},
    {"id": "pa_lead_later_mention_pacs", "area": "amending_lead", "kind": "convention",
     "applies_to": {"targets": PACS, "requires": [{"field": "amend_rest", "mode": "some", "pattern": r"\S"}]},
     "rule": "Later amending sections say only 'Title {n}'.",
     "form": "Section {n}. Section {section} of Title {title_number} is amended to read:",
     "field": "amend_rest", "mode": "every_not", "pattern": r"Pennsylvania Consolidated Statutes", "quote_pattern": r"Section \d+\. .{1,60} of Title \d+ (?:is|are) amended"},
    {"id": "pa_lead_closing_words", "area": "amending_lead", "kind": "convention",
     "applies_to": {"requires": [{"field": "amend", "mode": "some", "pattern": r"\S"}]},
     "rule": "An amending instruction ends with 'to read:' (or, for a repeal, 'is repealed'), and the amended or added text follows it.",
     "form": "... is amended to read:", "field": "amend", "mode": "every", "pattern": r"(?:to read:|repealed(?: in (?:its|their) entirety)?[.:])$"},
    {"id": "pa_lead_forms", "area": "amending_lead", "kind": "variant",
     "rule": "The instruction says what it does to the target: amends existing text, adds a unit (section, subsection, paragraph, definitions, chapter, subchapter), or both in one sentence.",
     "forms": [
         {"id": "amended_to_read", "field": "amend", "mode": "some", "pattern": r"(?:is|are) amended to read:"},
         {"id": "adding_section", "field": "amend", "mode": "some", "pattern": r"amended by adding (?:a section|sections) to read:"},
         {"id": "adding_subsection_or_paragraph", "field": "amend", "mode": "some", "pattern": r"by adding (?:a )?(?:subsections?|paragraphs?|subclauses?|clauses?) to read:"},
         {"id": "adding_definitions", "field": "amend", "mode": "some", "pattern": r"by adding (?:a )?definitions? to read:"},
         {"id": "adding_chapter_or_subchapter", "field": "amend", "mode": "some", "pattern": r"by adding a (?:sub)?chapter"},
         {"id": "amended_and_adding", "field": "amend", "mode": "some", "pattern": r"(?:is|are) amended and the (?:sub)?sections? (?:is|are) amended by adding"}]},
    # section text
    {"id": "pa_pacs_section_heading", "area": "section_heading", "kind": "convention", "applies_to": {"targets": PACS},
     "rule": "Consolidated Statutes text prints each section as '§ {number}. {Heading}.' in sentence case, with no dash after the heading.",
     "form": "§ {section}. {Heading in sentence case}.", "field": "window:pacs_section_head", "mode": "some", "pattern": r"^§ \d+[0-9A-Z.]*\. [A-Z][a-z]"},
    {"id": "pa_act_section_heading", "area": "section_heading", "kind": "variant", "applies_to": {"targets": ACT},
     "rule": "Unconsolidated act text keeps the host act's own heading form: older codes (the MPC, the Public School Code of 1949, The Insurance Company Law of 1921) print 'Section {n}. {Heading in Title Case}' closed by a period and two hyphens and run into the text; newer acts print a sentence-case heading with no dash. A generated section follows the sections around it.",
     "forms": [
         {"id": "title_case_run_in", "field": "window:act_section_head", "mode": "some", "pattern": r"^Section \d+(?:\.\d+)?(?:-[A-Z])?\. [A-Z][^.]{1,100}\.--"},
         {"id": "sentence_case_no_dash", "field": "window:act_section_head", "mode": "some", "pattern": r"^Section \d+(?:\.\d+)?(?:-[A-Z])?\. [A-Z][a-z]+(?: [a-z][^.]{0,90})?\.(?!--)"}]},
    {"id": "pa_subsection_heading_pacs", "area": "subsection_heading", "kind": "convention",
     "applies_to": {"targets": PACS, "requires": [{"field": "window:pacs_section_head", "mode": "some", "pattern": r"\(a\)"}]},
     "rule": "Consolidated Statutes subsections carry a short heading closed by a period and two hyphens and run into the text (see form). This official form is allowed in generated bill text only (project decision D-291).",
     "form": "({letter}) {Heading}.--{text}", "field": "window:subsection_heading", "mode": "some", "pattern": r"^\([a-z]\) [A-Z][^.]{0,60}\.--"},
    # definitions
    {"id": "pa_definitions_lead", "area": "definitions", "kind": "variant", "applies_to": {"requires": DEFS},
     "rule": "A new definitions section usually opens with the standard lead naming the unit it governs. A bill that adds a term to an existing definitions section prints only the new term (the lead is left out as '* * *'), and some sections use their own lead. Built as a convention, the holdout showed 2 of 5 with the lead, so it is recorded as a variant (REVIEW.md).",
     "form": "The following words and phrases when used in this {unit} shall have the meanings given to them in this {section_or_subsection} unless the context clearly indicates otherwise:",
     "forms": [{"id": "standard_lead", "field": "window:definitions_lead", "mode": "some",
                "pattern": r"^The following words and phrases when used in this (?:act|chapter|subchapter|article|part|section|subsection) shall have the meanings given to them in this (?:section|subsection) unless the context clearly indicates otherwise:"}]},
    {"id": "pa_definition_term_form", "area": "definitions", "kind": "variant",
     "rule": "Each term is in quotation marks. The usual form closes the term with a period inside the quotes, then a sentence ('\"Award.\" The ...'). The MPC's § 107 and a few older acts use a comma inside the quotes and run the meaning on in lower case; a generated definition takes the form of the definitions section it joins.",
     "forms": [
         {"id": "period_form", "field": "count:definition_period_form", "mode": "some", "pattern": ""},
         {"id": "comma_form", "field": "count:definition_comma_form", "mode": "some", "pattern": ""}]},
    # marking
    {"id": "pa_omission_marker", "area": "amendment_marking", "kind": "convention",
     "applies_to": {"requires": [{"field": "amend", "mode": "some", "pattern": r"Sections? [0-9A-Z.]+\([a-z0-9.]+\)[^:]* (?:is|are) amended"}]},
     "rule": "When only part of a section is amended, the unchanged parts left out are shown as '* * *'.",
     "form": "* * *", "field": "count:omission_marker", "mode": "some", "pattern": ""},
    {"id": "pa_deletion_brackets", "area": "amendment_marking", "kind": "variant",
     "applies_to": {"requires": [{"field": "amend", "mode": "some", "pattern": r"(?:is|are) amended(?: to read:| and the)"}]},
     "rule": "Words deleted from existing law are printed in [brackets] (most amendments of existing text delete something; a pure addition has none). Added words are underlined in the printed bill; underlining does not survive text extraction, so it is not counted here.",
     "forms": [{"id": "brackets_present", "field": "count:deletion_brackets", "mode": "some", "pattern": ""}]},
    # effective date, severability, repealer
    {"id": "pa_effective_date_last", "area": "effective_date", "kind": "convention",
     "rule": "The last section of the bill is its effective date.",
     "form": "Section {n}. This act shall take effect in 60 days.", "field": "last_section", "mode": "some", "pattern": r"^Section \d+\. This act shall take effect "},
    {"id": "pa_effective_date_forms", "area": "effective_date", "kind": "variant",
     "rule": "Sixty days (also the default under 1 Pa.C.S. § 1701) is the usual period; 'immediately' and longer periods (120 or 180 days, one year) occur where a program needs set-up time.",
     "forms": [
         {"id": "in_60_days", "field": "last_section", "mode": "some", "pattern": r"This act shall take effect in 60 days\."},
         {"id": "immediately", "field": "last_section", "mode": "some", "pattern": r"This act shall take effect immediately\."},
         {"id": "longer_period", "field": "last_section", "mode": "some", "pattern": r"This act shall take effect in (?:\d{3} days|one year|\d+ (?:months|years))\."}]},
    {"id": "pa_no_severability_clause", "area": "severability", "kind": "absence",
     "rule": "No bill in the sample carries a severability clause; every statute is severable by default (1 Pa.C.S. § 1925). Generated bills follow this practice and carry no severability section; the companion sheet notes the statutory default (project decision D-291).",
     "field": "count:severability", "mode": "none", "pattern": "",
     "evidence_statute": {"source": "1 Pa.C.S. § 1925", "quote": "The provisions of every statute shall be severable."}},
    {"id": "pa_no_general_repealer", "area": "repealer", "kind": "absence",
     "rule": "No bill in the sample carries a general repealer ('all acts and parts of acts inconsistent ... are repealed'). Specific repeals, when needed, name the section repealed in their own act section.",
     "field": "count:general_repeal", "mode": "none", "pattern": ""},
    {"id": "pa_findings_section", "area": "standard_clause", "kind": "variant",
     "rule": "A findings section is uncommon; where used it is the first section and opens 'The General Assembly finds and declares as follows:'. Generated findings stay neutral (GENERATORS-SPEC Part 2).",
     "forms": [{"id": "findings_present", "field": "count:findings", "mode": "some", "pattern": ""}]},
    {"id": "pa_construction_clause", "area": "standard_clause", "kind": "variant",
     "rule": "A construction clause ('Nothing in this section shall be construed ...') is carried where the source clause has one; it is not a fixed part of every bill.",
     "forms": [{"id": "construction_present", "field": "count:construction", "mode": "some", "pattern": ""}]},
    # statute, limited, template
    {"id": "pa_effective_date_default", "area": "effective_date", "kind": "statute",
     "rule": "A statute that names no effective date takes effect 60 days after final enactment.",
     "evidence_statute": {"source": "1 Pa.C.S. § 1701", "quote": "Final enactment on or after June 6, 1969.-- 60 days after final enactment."}},
    {"id": "pa_general_definitions", "area": "definitions", "kind": "statute",
     "rule": "Words defined in 1 Pa.C.S. § 1991 carry those meanings in later statutes unless the context indicates otherwise; a bill defines only its own terms.",
     "evidence_statute": {"source": "1 Pa.C.S. § 1991", "quote": "when used in any statute finally enacted on or after September 1, 1937"}},
    {"id": "pa_insertion_marking", "area": "amendment_marking", "kind": "limited",
     "rule": "Inserted words are underlined in printed bills. Text extraction drops underlining, so this is stated, not counted; the generator marks new text in its own export (underlined in the Word file) and says so."},
    {"id": "pa_lrb_manuals", "area": "sources", "kind": "limited",
     "rule": "The Legislative Reference Bureau's manuals (101 Pa. Code Subparts B, C and D) are not read: pacodeandbulletin.gov's robots.txt bars every agent and palrb.gov's robots file is unreadable. The profile rests on observed practice and 1 Pa.C.S. only, with no request to the Bureau (project decision D-291)."},
    {"id": "pa_heading_dash_scope", "area": "style", "kind": "project_template", "decision": "D-291",
     "rule": "The official heading form, a period followed by two hyphens, may appear only in generated bill text (as in the forms of the heading rules). No em dash or en dash appears anywhere in generated text or prose; the style check in packages/law/tests/drafting.test.ts enforces both.",
     "form": ".--"},
    {"id": "pa_floor_clause", "area": "floor_clause", "kind": "project_template", "decision": "D-276",
     "rule": "Every starter bill carries one floor clause as a new lettered subsection, the next letter, of the section the bill adds (MPC § 603.2 or § 603.3), with the 'Minimum standards' heading lead where the sibling subsections carry headings. Template wording, not official text; provenance 'template:floor_clause (D-276)'. Statewide bills only.",
     "form": "({letter}) Minimum standards.--The provisions of this section establish minimum standards. A municipality may adopt or apply an ordinance provision that is more permissive than this section. A provision of a municipal ordinance that is more restrictive than this section is void to the extent of the conflict."},
    {"id": "pa_counsel_caveat", "area": "counsel_caveat", "kind": "project_template", "decision": "D-276",
     "rule": "The counsel caveat is printed in the starter header and footer, the impact appendix limits and the reach check; it says the floor clause is template wording and its effect is a question for legislative counsel.",
     "form": "The floor clause (minimum standards; a more permissive local rule allowed; a conflicting local provision void to the extent of the conflict) is template wording added by project decision D-276, not official text of a library clause: whether it displaces conflicting local rules, and how it applies to home rule charters, is a question for legislative counsel."},
]

# ---------------------------------------------------------------------------------------------- rules: local

LOCAL_RULES = [
    {"id": "pa_local_ordaining_clause", "area": "ordaining_clause", "kind": "convention",
     "rule": "After the title, the ordinance states that the governing body enacts it. Pittsburgh's form names the Council and the City; the wording differs by class and charter, so the generator fills it from the municipality.",
     "form": "The {governing_body} of the {municipality} hereby enacts as follows:",
     "field": "ordaining", "mode": "some", "pattern": r"hereby enacts as follows:$"},
    {"id": "pa_local_sections_numbered", "area": "section_numbering", "kind": "convention",
     "rule": "Ordinance sections are numbered 'Section 1.', 'Section 2.' and so on.",
     "form": "Section {n}.", "field": "sections", "mode": "every", "pattern": r"^Section \d+\."},
    {"id": "pa_local_operative_names_code", "area": "operative", "kind": "convention",
     "rule": "The operative section names the local code by title, article, chapter and section, and says it 'is hereby amended' (or supplemented) as follows.",
     "form": "Section 1. The {code_name}, {title}, {article}, {chapter}, {section}, is hereby amended as follows:",
     "field": "sections_first", "mode": "some", "pattern": r"is hereby (?:[Aa]mended|supplemented)"},
    {"id": "pa_local_repealer", "area": "repealer", "kind": "variant",
     "rule": "Half of the sampled ordinances repeal inconsistent ordinances or resolutions, usually to the extent of the conflict; some head that section 'Repealer.' The generated ordinance always carries a repealer limited to the inconsistency.",
     "forms": [
         {"id": "repealer_present", "field": "sections", "mode": "some", "pattern": r"[Rr]epealed"},
         {"id": "repealer_headed", "field": "sections", "mode": "some", "pattern": r"^Section \d+\. Repealer\."}]},
    {"id": "pa_local_severability", "area": "severability", "kind": "variant",
     "rule": "Some ordinances carry a severability ('Savings Clause') section. The generated ordinance includes one (local practice differs from state acts, which rely on 1 Pa.C.S. § 1925).",
     "forms": [{"id": "savings_clause_present", "field": "sections", "mode": "some", "pattern": r"[Ss]avings [Cc]lause|[Ss]everab|invalid"}]},
    {"id": "pa_local_effective_date", "area": "effective_date", "kind": "variant",
     "rule": "Where stated, the effective date is the last section. Most of the sampled Pittsburgh ordinances state none; the generated ordinance always states one.",
     "forms": [{"id": "effective_date_present", "field": "sections", "mode": "some", "pattern": r"[Ee]ffective [Dd]ate|full force and effect|take effect"}]},
    {"id": "pa_local_hearing", "area": "enactment_procedure", "kind": "statute",
     "rule": "Before voting on a zoning ordinance amendment the governing body holds a public hearing on public notice (MPC § 609(b)).",
     "evidence_statute": {"source": "MPC § 609(b)(1)", "quote": "the governing body shall hold a public hearing thereon, pursuant to public notice,"}},
    {"id": "pa_local_publication", "area": "enactment_procedure", "kind": "statute",
     "rule": "The proposed zoning ordinance or amendment is published once in a newspaper of general circulation, 7 to 60 days before passage, in full or by title and a brief summary prepared by the municipal solicitor (MPC § 610(a)).",
     "evidence_statute": {"source": "MPC § 610(a)", "quote": "not more than 60 days nor less than 7 days prior to passage."}},
    {"id": "pa_local_borough_ordinance", "area": "enactment_procedure", "kind": "statute",
     "rule": "In a borough every legislative act of council is by ordinance, and the proposed ordinance is published before the vote with a summary prepared by the borough solicitor (8 Pa.C.S. §§ 3301.1, 3301.2, as amended by Act 2024-2).",
     "evidence_statute": {"source": "8 Pa.C.S. § 3301.1(b) (Act 2024-2)", "quote": "Every legislative act of council must be by ordinance."}},
    {"id": "pa_local_other_classes", "area": "sources", "kind": "limited",
     "rule": "The ordaining and enactment rules of townships (first and second class), third class cities, counties and home rule charters are not compiled yet; the generator leaves the ordaining clause and the enactment record as slots for the clerk and solicitor."},
    {"id": "pa_local_no_floor_clause", "area": "floor_clause", "kind": "project_template", "decision": "D-291",
     "rule": "A local ordinance carries no floor clause: a local law cannot preempt other local law. The solicitor caveat takes the counsel caveat's place.",
     "form": ""},
    {"id": "pa_local_solicitor_caveat", "area": "counsel_caveat", "kind": "project_template", "decision": "D-291",
     "rule": "Every generated ordinance carries the solicitor caveat in its header and footer.",
     "form": "Starting draft generated by Glassbox for review by the municipal solicitor. Not legal advice. Whether this ordinance is consistent with the Municipalities Planning Code, the municipality's class code or home rule charter, and any state law that applies is a question for the solicitor."},
    {"id": "pa_local_template", "area": "template", "kind": "project_template", "decision": "D-291",
     "rule": "Ordinance skeleton the generator fills. No dashes of any kind in its text.",
     "form": "ORDINANCE NO. {number}\nAN ORDINANCE OF THE {municipality_class} OF {municipality}, {county} COUNTY, PENNSYLVANIA, AMENDING THE {zoning_ordinance_title} TO {purpose_phrase}.\nThe {governing_body} of the {municipality} hereby enacts as follows:\nSection 1. {operative_text}\nSection 2. Repealer. Ordinances or parts of ordinances inconsistent with this ordinance are repealed to the extent of the inconsistency.\nSection 3. Severability. If a provision of this ordinance is held invalid, the remaining provisions remain in effect.\nSection 4. Effective date. This ordinance takes effect {effective_phrase}.\nEnacted {date}. Attest: {clerk}. Advertised: {advertisement_dates}."},
]


def cite_bill(r: dict) -> str:
    return f"{r['bill']} ({r['version']})" if r.get("enacted") else f"{r['bill']} {r['version']}"


def compile_rules(recs: list[dict], rules: list[dict], statutes: dict[str, str]) -> list[dict]:
    out = []
    for rule in rules:
        rr = {k: v for k, v in rule.items() if k not in ("evidence_statute",)}
        kind = rule["kind"]
        if kind in ("convention", "absence"):
            obs = tally(recs, rule, lambda r, x=rule: holds(r["segments"], x["field"], x["mode"], x["pattern"]))
            for g in ("compile", "holdout"):
                m, n = obs[g]
                if n and m / n < THRESHOLD:
                    raise SystemExit(f"{rule['id']}: {g} {m}/{n} below {THRESHOLD:.0%}; make it a variant or fix the pattern")
            rr["observed"] = obs
            if "compile_house" in obs:
                share = lambda x: x[0] / x[1] if x[1] else None
                rr["chamber_specific"] = any(v is not None and v < THRESHOLD for v in (share(obs["compile_house"]), share(obs["compile_senate"])))
            q = quote_from(recs, rule["field"], rule["quote_pattern"], "some") if "quote_pattern" in rule else quote_from(recs, rule["field"], rule["pattern"], rule["mode"])
            rr["evidence"] = [q] if q else []
        elif kind == "variant":
            rr["forms"] = []
            for f in rule["forms"]:
                ff = dict(f)
                ff["observed"] = tally(recs, rule, lambda r, x=f: holds(r["segments"], x["field"], x["mode"], x["pattern"]))
                q = quote_from(recs, f["field"], f["pattern"], f["mode"])
                ff["evidence"] = [q] if q else []
                rr["forms"].append(ff)
        if "evidence_statute" in rule:
            es = rule["evidence_statute"]
            assert es["quote"] in statutes.get(es["source"], es["quote"]), es
            rr.setdefault("evidence", []).append({"source": es["source"], "cite": es["source"], "quote": es["quote"]})
        for e in rr.get("evidence", []) + [e for f in rr.get("forms", []) for e in f["evidence"]]:
            assert len(e["quote"].split()) < 15 and not DASHES.search(e["quote"]), e
        out.append(rr)
    return out


def build() -> dict[str, str]:
    sample = json.loads((FX / "pa_sample.json").read_text())
    local = json.loads((FX / "pa_local_sample.json").read_text())
    stat = json.loads((FX / "pa_local_statutes.json").read_text())
    recs = sample["bills"]
    for r in recs:
        r["cite"] = cite_bill(r)
    lrecs = [{**o, "role": "compile", "cite": f"Pittsburgh ordinance {o['file']} (enactment {o['enactment']}, {o['passed']})"} for o in local["ordinances"]]
    statutes = {"MPC § 609(b)(1)": next(s["opening"] for s in stat["sections"] if s["id"] == "PA:MPC:609"),
                "MPC § 610(a)": next(s["opening"] for s in stat["sections"] if s["id"] == "PA:MPC:610"),
                "8 Pa.C.S. § 3301.1(b) (Act 2024-2)": next(s["opening"] for s in stat["sections"] if s["id"] == "PA:8PaCS:3301.1-3301.2")}
    roles = lambda rs: [{"id": r["id"], "cite": r["cite"], "chamber": r.get("chamber"), "enacted": r.get("enacted"), "target": r.get("target"), "role": r.get("role", "compile")} for r in rs]
    common = {"schema_version": 1, "kind": "glassbox.drafting_conventions", "state": "PA", "compiled": sample["snapshot_date"],
              "compiled_by": "AI agents during development (docs/AI-USE-LOG.md), from official texts only; rules in Glassbox's own words",
              "review": {"status": "compiled; awaiting the project lead's spot check", "note": "packages/law/data/drafting/REVIEW.md", "spot_check": "packages/law/data/drafting/SPOT-CHECK.md"},
              "threshold": THRESHOLD}
    pa = {**common, "profile": "statewide_bill", "coverage_tier": "observed",
          "coverage_note": "Observed tier: 1 Pa.C.S. plus 30 official bills (20 compile, 10 holdout); the LRB manuals are not read (D-291).",
          "sources": [{"id": "palegis", "status": "automated", "public_record": True, "terms_checked": sample["terms_checked"], "terms_unchanged": sample["terms_unchanged"]},
                      {"id": "lrb_drafting_manual", "status": "limited", "public_record": True, "note": "robots.txt bars every agent; not read (D-291: observed practice only, no request to the Bureau)"},
                      {"id": "palrb", "status": "limited", "public_record": True, "note": "www.palrb.gov robots.txt redirects to an HTML 404 page: unreadable, refused by the guard; not used"}],
          "sample": {"fixture": "packages/law/fixtures/drafting/pa_sample.json", "selection": "pipeline/law/drafting_sample.py (rule in its docstring)", "bills": roles(recs)},
          "rules": compile_rules(recs, RULES, {"1 Pa.C.S. § 1925": "The provisions of every statute shall be severable.",
                                               "1 Pa.C.S. § 1701": "Final enactment on or after June 6, 1969.-- 60 days after final enactment.",
                                               "1 Pa.C.S. § 1991": "when used in any statute finally enacted on or after September 1, 1937"})}
    loc = {**common, "profile": "local_ordinance", "coverage_tier": "observed",
           "coverage_note": "Enabling-statute rules (MPC §§ 609, 610; Borough Code) plus 10 adopted Pittsburgh zoning ordinances; other classes not compiled.",
           "sources": [{"id": "palegis", "status": "automated", "public_record": True},
                       {"id": "legistar_webapi", "status": "automated", "public_record": True, "terms_unchanged": local["terms_unchanged"]},
                       {"id": "legistar_webapi:phila", "status": "not_used", "public_record": True, "note": local["not_used"]}],
           "sample": {"fixture": "packages/law/fixtures/drafting/pa_local_sample.json", "statutes": "packages/law/fixtures/drafting/pa_local_statutes.json",
                      "selection": "pipeline/law/drafting_local.py (rule in its docstring)", "ordinances": [{"id": r["id"], "cite": r["cite"], "role": "compile"} for r in lrecs]},
           "rules": compile_rules(lrecs, LOCAL_RULES, statutes)}
    return {"pa.json": json.dumps(pa, indent=1, ensure_ascii=False) + "\n", "pa_local.json": json.dumps(loc, indent=1, ensure_ascii=False) + "\n"}


def main(argv: list[str] | None = None) -> int:
    cmd = (argv or sys.argv[1:] or ["build"])[0]
    files = build()
    if cmd == "check":
        bad = [n for n, body in files.items() if not (OUT / n).exists() or (OUT / n).read_text() != body]
        print("drafting knowledge base: " + ("matches its sources" if not bad else "differs: " + ", ".join(bad)))
        return 1 if bad else 0
    OUT.mkdir(parents=True, exist_ok=True)
    for n, body in files.items():
        (OUT / n).write_text(body)
    print(f"wrote {', '.join(files)} to {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
