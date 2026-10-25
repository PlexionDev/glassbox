# Spot-check sheet: drafting conventions (Pennsylvania)

For the project lead. Ten items. Mark each **accept**, **fix** (say what) or **drop**. Items 1 to 8 are drawn by a fixed
rule: every rule with counts or statutory evidence is sorted by the SHA-256 of its id, and the first eight are taken.
Item 9 is the floor clause and item 10 compares a generated bill with an enacted act. The full rule, its pattern and
all its counts are in `pa.json` or `pa_local.json` under the id shown. Counts read "matches of bills the rule applies
to", with compile and holdout sets shown separately.

| # | Rule id | Our wording (short) | Counts | Evidence (cited, under 15 words) | Mark |
| - | ------- | ------------------- | ------ | -------------------------------- | ---- |
| 1 | `pa_definition_term_form` (variant) | Terms in quotes. The usual form ends the term with a period, then a sentence; the MPC's § 107 uses a comma and runs on in lower case. A new definition follows the section it joins | period form 9 of 20 compile, 5 of 10 holdout; comma form 1 of 20 (SB 1346) | SB 753 (Act 2024-2): "Municipal authority." A body politic and corporate created under 53 Pa.C.S. Ch. | |
| 2 | `pa_local_operative_names_code` | The ordinance's operative section names the local code by title, article, chapter and section and says it "is hereby amended" | 10 of 10 Pittsburgh ordinances | Pittsburgh 2025-2224: is hereby amended to rezone three properties located on or about Winchester | |
| 3 | `pa_local_effective_date` (variant) | Where stated, the effective date is the last section; most sampled ordinances state none; the generated ordinance always states one | 3 of 10 state one | Pittsburgh 2026-0513: Effective Date. This ordinance shall be in full force and effect from | |
| 4 | `pa_lead_first_mention_pacs` | The first amending section names "Title N of the Pennsylvania Consolidated Statutes" in full | 9 of 9 compile, 7 of 7 holdout | SB 753 (Act 2024-2): Title 8 of the Pennsylvania Consolidated Statutes are amended to read: | |
| 5 | `pa_title_amending_act` | The title of a bill amending an unconsolidated act opens "Amending the act of", then the date, the P.L. citation, "entitled" and the full title | 11 of 11 compile, 3 of 3 holdout | SB 208 (Act 2021-97): Amending the act of July 31, 1968 (P.L.805, No.247), entitled "An act | |
| 6 | `pa_act_sections_numbered` | The bill's own sections are "Section 1.", "Section 2." in order | 20 of 20 compile, 10 of 10 holdout | SB 208 (Act 2021-97): Section 2. This act shall take effect in 60 days. | |
| 7 | `pa_title_amending_pacs` | The title of a Consolidated Statutes bill opens "Amending Title N (name) of the Pennsylvania Consolidated Statutes," | 9 of 9 compile, 7 of 7 holdout | SB 753 (Act 2024-2): Amending Title 8 (Boroughs and Incorporated Towns) of the Pennsylvania Consolidated Statutes, | |
| 8 | `pa_no_severability_clause` (absence) | No severability clause; every statute is severable by default; generated bills carry none, and the companion sheet notes the default (D-291) | none in 20 of 20 compile and 10 of 10 holdout | 1 Pa.C.S. § 1925: The provisions of every statute shall be severable. | |
| 9 | `pa_floor_clause` (project template, D-276) | One floor clause as the next lettered subsection of the section the bill adds; template wording, flagged for counsel; statewide bills only (none in ordinances, D-291) | not counted; the test asserts it is byte equal to `src/floor.ts` in every starter | Its form is in `pa.json`; the missing middle starter carries it as subsection (e), the ADU starter as subsection (p) | |
| 10 | Side by side | The generated PA ADU starter (`fixtures/starter/pa_adu_golden.json`) against Act 2024-44 (HB 1477), which also amends the MPC by adding a section | see the table below | | |

Item 10, structure only:

| Part | Act 2024-44 (HB 1477) | Generated ADU starter | Same? |
| ---- | --------------------- | --------------------- | ----- |
| Caption | AN ACT | AN ACT | yes |
| Title opening | Amending the act of July 31, 1968 (P.L.805, No.247), entitled | An Act amending the act of July 31, 1968 (P.L.805, No.247), entitled | **no**: the starter repeats "An Act" after the caption (a known gap, to be fixed in G4) |
| Enacting clause | The General Assembly of the Commonwealth of Pennsylvania hereby enacts as follows: | the same | yes |
| Section 1 lead | names the act in full, "known as the Pennsylvania Municipalities Planning Code" | the same form, "Section 107(a) of the act of July 31, 1968 ..." | yes |
| Later leads | (one amending section only) | "Section 603 of the act is amended ...", "The act is amended by adding a section to read:" | yes, by `pa_lead_later_mention_act` |
| Severability | none | none | yes |
| Last section | Section 3. This act shall take effect in 60 days. | Section 4. This act shall take effect in 60 days. | yes |

Decision asked of the reviewer on item 10: fix the title form in G4 (recommended), or keep it.
