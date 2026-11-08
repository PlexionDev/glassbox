# packages/law — Glassbox legal system

Build spec: [docs/LAW-MOTOR-BUILD.md](../../docs/LAW-MOTOR-BUILD.md). Decision: D-186. Version: see `package.json`
and `CHANGELOG.md`.

A separate package that will know each state's housing law and turn policy choices into a starter bill, a durability
(loophole) report and a reach check. It is coupled to the forecasting model through two JSON documents only, and it
runs without the model: impact sections then read "impact not computed".

## Separation rules (spec §1)

| Rule | How it holds |
| ---- | ------------ |
| Own package | Code here (TypeScript, no dependencies); acquisition in `pipeline/law/` (Python, through `pipeline.http`); own tests, rules check, version and changelog |
| Standalone | `tests/standalone.test.ts` runs a copy of this folder with no model beside it |
| One coupling | `law → model`: lever-settings document; `model → law`: run-bundle reference. `tests/contract.test.ts` fails on any import across the boundary, either way |
| Independent freezing | `model-pin.json` records what the package was tested against: the model code hash (model/src), the hash of cli/run.ts and the assumption versions (D-201); `cli.ts status` prints each and whether it matches, a test fails when one changes, and a run from another version still loads and says what differs |
| No effect on model outputs | No model, CLI or assumption file is changed; golden outputs are checked byte-identical in both modes |

## Interfaces

**law → model: lever-settings document** (`schemas/lever-settings.schema.json`). Jurisdiction, provisions (each
mapped to a lever of `levers/` or marked not modeled with its bias direction), and `model_inputs`, which map onto the
model's existing public command line only:

| Field | `cli/run.ts` input |
| ----- | ------------------ |
| `jurisdiction.state_fips` | `--state` |
| `model_inputs.set[]` | `--set id=value` (ids must exist in `assumptions/*.yaml`) |
| `model_inputs.options` | `--exclude-places`, `--middle-parking`, `--approval-clock`, `--adu-headline`, `--economy`, `--lot-size-cap`, `--single-stair`, `--manufactured`, `--commercial-by-right` |

No new model entry point was needed: the document becomes a command (`node packages/law/src/cli.ts levers <doc>`).

**model → law: run-bundle reference** (`schemas/run-bundle-ref.schema.json`). Run ID, model version (code hash and
assumption versions), the reproduce command, the baseline and each scenario's five-year 80% range, built from the run
file the command writes (`node packages/law/src/cli.ts bundle outputs/run_42.json`). For a state on the no-inspection
list (D-157) the results are a hash; the list has been empty since D-284 lifted it for Washington, North Carolina, Michigan and Montana.

## Law corpus (L2: Pennsylvania)

`make law-data` runs `pipeline/law/pa.py acquire`: robots and terms are checked for every source first
(`pipeline/law/sources.json`, `pipeline/law/access.py`), then the official texts are downloaded from palegis.us into
`data/law/pa/<date>/` (PDFs and bill pages, `snapshot.json`, `provenance.json` with every URL, size and SHA-256;
not committed). `node packages/law/src/cli.ts snapshot` checks it and prints its coverage.

| Item | Pennsylvania, 2026-10-18 |
| ---- | ------------------------ |
| Zoning-enabling statutes | Municipalities Planning Code (all sections); 53 Pa.C.S. Chapters 3 and 5, §§ 2961-2962; First Class City Home Rule Act §§ 17-18 |
| Bills (2025-2026 Regular Session) | HB 2186 (PN 2842, 3173, 3373), SB 1346 (PN 1747), HB 2185 (PN 2841), HB 2155 (PN 2789), HB 2109 (PN 2728, 3172, 3488): text of every version, title, prime sponsor, status history |
| Drafting rules | Effective date, severability and definitions from 1 Pa.C.S. §§ 1701, 1925, 1991, plus conventions observed in official enacted acts (title form, amendment marking, section structure, effective-date phrase, severability practice). 101 Pa. Code Subparts B, C and D (LRB manuals) are limited: pacodeandbulletin.gov's robots.txt disallows all agents, AI browsing agents included. Rules Paul writes from his own reading of 101 Pa. Code can be added in `pa_curated.json` (`drafting_rules_entered_by_paul`), tagged as such; no manual text is stored |
| Reach map | By local government class for the MPC, SB 1346 and HB 2186: first- and second-class cities (Philadelphia, Pittsburgh) not reached by the MPC or SB 1346, with the home-rule question for counsel (D-093); reached by HB 2186 (Title 53 reading, D-175) |
| Enacted reforms | The three acts amending the MPC since 2016 (Acts 2021-97, 2024-44, 2026-58), from their official text; none is an ADU, middle-housing, parking or lot-size reform |
| Coverage tier (§3d) | Full, under Paul's ruling of 2026-10-18 (drafting rules from 1 Pa.C.S. plus observed conventions; LRB manuals disclosed as limited) |

## Clause library (L3)

`pipeline/law/clauses.py` splits official texts into clauses (section, then top-level subsection) and tags each with a
reform type, a function (define, grant, limit, preempt, deadline, fee cap, enforcement), the numbers it carries
(square feet, units, days, percent, population, stories, feet, dollars) and a lever of `levers/`, by keyword and
number rules listed in that file (no AI). Clause text is always a verbatim substring of its source record (running page headers removed); the
snapshot check confirms it, with the source's checksum, state, year and enacted flag. A clause whose subsections
the rules cannot separate carries a `split_note` and should be split by hand before reuse. Washington and Montana are D-157
states for model outputs: their law text is collected, but their clauses carry no lever mapping.

| State | Source | Documents |
| ----- | ------ | --------- |
| PA | palegis.us | bill versions (not enacted) and the enacted MPC-amending acts |
| WA | lawfilesext.leg.wa.gov | session laws: HB 1110 (2023, middle housing), HB 1337 (2023, ADUs) |
| OR | olis.oregonlegislature.gov | enrolled: HB 2001 (2019), SB 1051 (2017) |
| MT | mca.legmt.gov | MCA 76-2-304, 76-2-309, 76-2-345 (amended or enacted 2023-2025) |
| ME | legislature.maine.gov | chaptered: LD 997, LD 1829 (2025) |
| NH | gc.nh.gov | its own adapter since L7 (below): RSA ch. 672-677 sections amended 2016 on, and enacted bills' final text |
| TX | limited | capitol.texas.gov robots.txt disallows /TLODOCS/; statutes site's robots.txt is an HTML page |
| CA | limited | leginfo.legislature.ca.gov answers HTTP 403; the bulk host's certificate fails verification |

Hand-written inputs (scope, reach map, drafting rules, each with a quote under 15 words that the citation validator
finds in the snapshot) are in `pipeline/law/pa_curated.json`. Open States bulk files were checked and are not used
(account needed for the session archives; see `pipeline/law/sources.json`).

## Starter bills (L4: Pennsylvania)

`make law-starter` builds two starter bills and their exports in `outputs/law/starter/<kind>/` (git-ignored):

**Floor clause (D-276).** Every starter bill (Pennsylvania ADU and missing middle; New Hampshire ADU and missing middle) carries one express clause in its operative section: its provisions are minimum standards, a more permissive local ordinance is allowed, and a more restrictive local provision is void to the extent of the conflict (amended 2026-10-22, D-276). It is written in each state's form (a new MPC subsection; a new RSA paragraph), is the only operative text that is template wording rather than official text of a library clause (provenance `template:floor_clause (D-276)`), and carries the counsel caveat in the header, the impact appendix, the reach check and the New Hampshire durability report (src/floor.ts).

| Bill | Amends (sections in the snapshot) | Adds | Main source clauses (preference tier) |
| ---- | -------------------------------- | ---- | ------------------------------------- |
| ADU | MPC § 107 (definitions), § 603 (subsection (m)) | MPC § 603.2 | SB 1346 PN 1747 (same state, introduced bill: no enacted Pennsylvania ADU language exists) |
| Missing middle | MPC § 107 (definitions) | MPC § 603.3 | Selected provisions of HB 2185 PN 2841 (same state, introduced bill) |

- **Assembly (§4b):** each provision takes the best clause by preference (same state enacted, same state introduced,
  other states enacted); only listed rule-based adaptations are applied (PDF hyphen joins, margin marks, 'this
  chapter' to 'this section', the MPC's definition form, relettering and list punctuation after an omitted part),
  each shown before and after in the file; settings fill the clause slots (days, square feet, feet, percent,
  housing types). Title, amending lines and the effective-date section follow the conventions observed in enacted
  acts; no severability clause (1 Pa.C.S. § 1925 default). Template fill only: no AI wording.
- **Selected provisions, every omission logged (D-201):** the missing-middle bills carry selected provisions of
  HB 2185. Every part of a source section is carried, turned off by a named setting, or listed as not carried; each
  part not carried is logged in the provenance ("Source parts not carried") with whether it limits or expands the
  permission. By default § 602(b) and (c) (planning-agency review, proof of concurrency: limit) and § 603(b), (c), (d)
  and (f) (permitting parity, reasonable accommodations, administrative approval, prohibited exactions: expand) are
  off, each with its setting; § 603(g), the construction clause that keeps generally applicable sewer and water,
  building-code, storm-water and historic-preservation rules in force, is carried (`include_construction_clause`,
  on by default). A build fails if a part that limits the permission, or a construction clause, is left out with no
  setting.
- **Lever map (D-201, `src/lever_map.ts`):** every template provision has a lever row, carried or turned off by a
  setting (`included: false`, with the setting), and compound provisions are split one row per item (by-right use,
  objective standards and parity; each item of the prohibited-regulations list; deadline, written deficiency list and
  deemed approval; ministerial review, no hearing, review fee, no renewals; the half-the-house cap; the covenant
  carve-out; reasonable regulation; the commercial building code for three or more homes). A not-modeled row on a
  practice the bill leaves open names its loophole category and carries that category's bias (`data/loopholes.json`);
  a deemed approval the model does not run is biased under. §4e fails on any missing row or a bias that differs from
  its category. The impact appendix lists each not-modeled row with its own bias and limit. The model command is
  unchanged.
- **Coverage-gap pair (D-201):** the coverage gap subtracts SB 1346's run (which also carries the deemed-approval
  clock) from HB 2186's. `make law-loopholes` adds SB 1346's run without the clock, and the export fails unless the
  all-types block is the same with and without it, so for that block the pair differs only by `--exclude-places`. The
  range is a difference of percentiles, with no stated coverage level.
- **Owner occupancy and parking (D-201):** not priced. The model's D-052 options are New Hampshire's current-law
  shares only, and setting one to zero changes the baseline rather than pricing a bill that leaves the other rule open,
  so both categories stay not modeled with their bias.
- **Two-sided bias on estimates (D-201):** each homes-at-stake estimate carries a `pending` flag (an input it needs has
  not landed) and a bias list: "low" reasons (limits of the runs, such as the clock applied to detached ADUs only, or
  rowhouse lots not counted) and "high" reasons (each loophole the bill leaves open that the model does not price).
  The status prints the direction ("biased low", "biased high", or "direction uncertain" when they conflict) and
  "pending rerun"; it is never a one-sided label by default. The durability document lists, per bill, the open
  loopholes that push its estimates too high, and the full bill briefs print them among their limits (the one-page
  briefs are at their page limit, R16).
- **Slow review split (D-201):** the loophole library has nine categories: "slow review" is now review type
  (discretionary steps and hearings; a use permitted by right is only partly addressed) and decision deadline (the
  approval clock's category). A deadline that applies only on a condition (SB 1346 § 603.2(b): only with an existing
  house) is partly open, and either category is partly open while the reach check flags a land-development,
  site-plan or subdivision conflict the bill does not address.
- **Reach coverage (D-201):** the coverage finding names every class a bill does not reach (HB 2186: counties and
  municipalities without a zoning ordinance), conditional reach rows (HB 2186 reaches only where a residential
  building is a permitted use) and the optional plan and charter classes. Where a bill reaches Philadelphia and
  Pittsburgh (as modeled), the conflict check says "not checked: these cities zone under statutes not in the
  snapshot" instead of "searched".
- **More §4e checks (D-201):** a subsection the bill adds is free in the amended section (and the one before it is
  there; an extract that lacks it is flagged); every term the bill uses that its source clauses define is defined in
  the bill, in the target act's definitions or by a logged mapping (else flagged); a reverse cross-reference scan
  lists other sections that cite an amended section; for New Hampshire, a bill that changes RSA 674:72 outside the
  range RSA 674:73 applies to detached ADUs (IV through IX) without a conforming amendment is flagged. The goldens
  carry fuller extracts: each provision's verbatim source text (`source_extract`), the parts not carried, and the
  source definition clauses with their terms.
- **Conflict treatment (D-201):** a bill that mandates something of municipalities ("shall allow", "shall adopt")
  with no conflict-treatment clause (non-complying local rules void or superseded) and no adoption default is
  flagged before export. The Pennsylvania ADU template has an optional slot, off by default
  (`include_adoption_default`, `adoption_deadline_year`), filled with the enacted MCA 76-2-345(5) (a town that
  has not adopted rules by the date reviews under the section; non-complying rules are void). No enacted clause in
  the library fits the missing-middle bills or New Hampshire's ADU bill, so they stay flagged.
- **Loophole library additions (D-201):** twelve categories: reclassification (rezoning land out of the districts
  the permission reaches), non-adoption (no ordinance and no default; closed by an adoption default or a 'void' or
  'supersedes' rule; partly by a permission stated directly), and open-ended "reasonable regulation" (open when the
  text leaves the permission subject to it). Parity rules ("no more restrictive than ... single-family") now close
  design rules. Middle-housing scans say which loopholes are not assessed for middle housing. Where
  `assumptions/local_implementation/42.json` is beside the package, the report gives Pennsylvania prevalence per
  category (of the 73 tracked municipalities whose rule is known, how many have the practice).
- **Cross-act transplants (D-201):** a clause written for another act (HB 2185's Title 53 chapter into the MPC or
  RSA 674; Maine's and Montana's statutes into RSA 674) keeps its preference tier and is marked "transplanted from
  ... into ..." in the provenance. A §4e check runs a definition diff: each term the source act defined and the bill
  uses ("Application", "Dwelling unit", "Municipality", ...) is carried over, or mapped to a target-act term with a
  logged note (the check confirms the snapshot defines it), or the check fails. References to another part are
  re-pointed at its new place ("section 602(a)" becomes "section 603.3(a)" or "RSA 674:86, I") and logged; a
  reference left on the source's numbering, or a 'this chapter' left in, fails. Where parts of different source
  sections are merged into one new section, a source 'this section' that now covers more is flagged for counsel.
- **Linked settings (§4c):** the same settings write the lever-settings document; the default ADU bill gives
  SB 1346's model command. Edits are tracked (highlighted) and add the disclaimer.
- **Checks (§4e):** cited sections exist (new ones do not); defined terms once and used; effective date and
  severability convention; every provision mapped to a lever or not modeled with a bias; reach (an MPC amendment: the MPC's § 107 does not name first- or second-class cities, so Philadelphia and Pittsburgh are treated as excluded; whether "home rule municipality" brings them in is a question for counsel: flagged); banned words; appendix numbers
  (R14, at export).
- **Exports (§4d):** Word (`pa_<kind>_starter.docx`) and PDF (`pa_<kind>_starter.pdf`) with the header and footer on
  every page; the PDF ends with the impact appendix from one model run (statewide range; the district table, D-205:
  homes added over five years in each state House and Senate district with its 80% range and the district's balance
  without and with the bill, top ten per chamber, read from the run-bundle reference's `results.districts`; limits;
  run ID; snapshot date), whose numbers the Rules Gate's R14 validator checks against the run file.
- Golden bills (`fixtures/starter/`) are rebuilt by the tests from the fixture snapshot and must match byte for byte.

**Dashboard copy (D-352):** `node packages/law/src/cli.ts starter-variants --out app/public/bundles/pa/bills.json` writes
the starter bills for every setting the dashboard's levers can express (ADU at its defaults; missing middle at 2, 3 and 4
homes per building, with and without the no-parking-minimums provision), from the committed snapshot extract, as data
the dashboard's draft-legislation output lays out (the model side never imports this package).

## Loophole finder (L5: Pennsylvania)

`make law-loopholes` writes the durability report for HB 2186 and SB 1346 to `outputs/law/loopholes/` (git-ignored).

- **Library (§5a, `data/loopholes.json`):** nine categories (fees, design and size, owner occupancy, parking, review
  type, decision deadline, utility hookups, deed restrictions, coverage gaps). The cases are practices other states'
  legislatures have since prohibited, not documented uses by towns: the §5a bar of documented cases is not met
  (D-194, D-201), and reports and briefs show the evidence grade. Each case cites an official record held in the
  snapshots and found verbatim (enacted prohibitions in other states; the MPC's own definition for the coverage gap);
  closing clauses are official enacted text from the clause library. Grade: limited throughout (a legislature acted against the
  practice, frequency of local use not measured; the coverage gap rests on D-093's reading of the MPC). Each case says
  whether it is a ban, a cap or a parity rule. Utility hookups: no
  documented case found in the collected texts (California is limited).
- **Scan (§5b):** each category open, partly open or closed in each bill, citing the bill subsection that closes it.
- **Estimates (§5c):** two runs, each a bill's own model command. Slow review (open in HB 2186): the deemed-approval
  clause's own increment from the SB 1346 run, biased low (the model applies the 14-day clock only where the MPC
  reaches, and to detached ADUs only). Coverage gap (open in SB 1346): HB 2186's all-types increment minus SB 1346's (difference of medians;
  differences of the tenth and ninetieth percentiles as an approximate range); understates in Philadelphia (rowhouse lots are not eligible lots in
  the model). Every other open loophole: not modeled, with the bias direction. Every number is checked by the R14
  validator; estimates reproduce from the two run IDs.
- **Output (§5d):** what each loophole is, the official records, homes at stake or "not modeled", closing clauses
  with provenance; neutral wording, banned-words check on the generated text.

- **Pending rerun:** both estimates are marked "biased low, pending rerun" until the inputs in
  `data/pending_inputs.json` land (all-ADU-types deemed-approval clock; rowhouse and attached lots).
- **In the briefs:** `make law-loopholes` also writes `docs/generated/runs/pa_durability.json`, a document
  (`schemas/durability-comparison.schema.json`) the HB 2186 and SB 1346 briefs read for their side-by-side durability
  section; no code is shared with the briefs.

## Reach and conflict check (L6: Pennsylvania)

`make law-reach` checks HB 2186, SB 1346, HB 2185 (D-274) and the two starter bills from the law snapshot (no model run) and writes
`outputs/law/reach/`:

- **Reach:** the local government classes the amended statute covers, from the reach map. For SB 1346 and the starter
  bills (MPC amendments), the MPC's § 107 does not name first- or second-class cities, so Philadelphia and Pittsburgh
  are treated as excluded; whether "home rule municipality" brings them in is a question for counsel (D-093, D-204).
  HB 2186 reaches both under the Title 53 reading (D-175). Home-rule questions are listed for counsel.
- **Conflicts:** statute sections in the snapshot that keep a rule in force which the bill may contradict, from
  `data/pa_conflicts.json` (each quote found in the snapshot): the MPC's land development definition (a detached ADU
  makes two residential buildings on a lot, unless the ordinance uses the section 503(1.1) accessory-building
  exclusion), its 90-day plat deadline (all low confidence) and its zoning purposes on parking (context). A bill that addresses a rule is shown as such.
- **Preemption language:** HB 2186 has none, while Title 53's preemption sections state it expressly; MPC amendments
  are not expected to carry it by observed practice.
- Every output says it is not legal advice; golden outputs for both bills are in `fixtures/reach/`.

## New Hampshire (L7)

The same contracts as L2-L6, for New Hampshire (D-197).

- **Corpus:** `make law-data` runs `pipeline/law/nh.py acquire`. It checks gc.nh.gov's robots file first; the site
  asks for a Crawl-delay of 11 s and has no terms page (`pipeline/law/sources.json`). It then downloads:
  - RSA ch. 672-677 (the whole planning and zoning title), 49-B (home rule charters), 14:9-a (effective dates) and
    21 (statutory construction), as whole-chapter pages with their source notes;
  - the General Court's bill table (`dynamicdatadump/LSRs.txt`);
  - for 23 housing and zoning bills of the 2025-2026 session: the status page, the docket and every text version the
    docket links, plus the final (chaptered) text of the four enacted bills.

  The result goes to `data/law/nh/<date>/`, not committed. `--resume` reuses files already downloaded on that date,
  after checking their checksums.
- **Drafting rules:** no drafting manual is published on gc.nh.gov, so the rules come from statute (RSA 14:9-a, the
  RSA 674:71 definitions form) and from conventions observed in the enacted bills' final texts: the title, the
  enacting clause, amending lines, the bold-italic and bracket marking, the effective-date section, and no
  severability clause.
- **Reach map:** cities, towns, village districts and counties with unincorporated places (RSA 672:10, 674:16,
  674:18-a). Home rule charters (RSA 49-B) cover the form of government only (RSA 49-B:1): no class is excluded, and
  New Hampshire is not a home-rule state for land use.
- **Coverage:** Full.
- **Clauses:** RSA sections amended since 2016 (enacted), every version of the introduced bills, and the enacted
  bills' final text.
- **Starter bills:** `make law-starter-nh` writes `outputs/law/starter/nh/<kind>/` in New Hampshire's form. Added
  words are in bold italics, removed words are bracketed and struck, all-new matter is regular type.
  - The ADU bill amends RSA 674:72, IV (parking sentences removed; current law kept verbatim) and VI (owner
    occupancy: Maine LD 1829's enacted clause). It inserts XIII, built from items of Montana's enacted ADU section: parking,
    impact fees and covenants.
  - The missing-middle bill adds RSA 674:85-86, taking selected provisions of Pennsylvania HB 2185. It is the lowest tier, because
    no New Hampshire text exists and the enacted texts elsewhere are tied to their own states' city sizes.
  - Both pass every §4e check. Each has one model run (`--state 33`) for the impact appendix. The ADU run reports
    only what removing New Hampshire's current-law owner-occupancy and parking options adds.
- **Durability:** `make law-loopholes-nh` scans both starter bills. The scan also cites the paragraphs of amended
  sections that stay in force, marked as current law. bills/definitions has no New Hampshire ADU bill. One estimate
  run gives homes at stake for the ADU bill's open slow-review loophole: the model's only ADU clock, Pennsylvania SB
  1346's, applied statewide as a what-if. That estimate is "biased low, pending rerun".
- **Reach and conflicts:** `make law-reach` also writes `outputs/law/reach/nh/`. The conflict rules are in
  `data/nh_conflicts.json`: site plan review for three or more units (RSA 674:43), condominium subdivision (672:14),
  the planning board's 65 days (676:4), density and on-site parking (context). No preemption clause is expected:
  New Hampshire's housing sections limit municipalities directly.
- **Reach wording guard** (`src/reach_wording.ts`, Paul 2026-10-18): one test checks every generated reach text
  against each statute's reach records, in Pennsylvania and New Hampshire alike. It covers the reach check, the bill
  briefs, the starter-bill flags and appendix, and the durability report. Wording that contradicts a reach record fails (for example, an MPC amendment said to "extend" to the cities the MPC does not name).
- **Uncertain reach, project readings (D-201):** the six first- and second-class city rows (the MPC's, SB 1346's and
  HB 2186's) are `covered: "uncertain"` with a `modeled_reading` (the reading the model runs) and their decision
  (D-093, D-175). Generated text prints a project decision as "project reading (D-...), not a court decision", never
  as a ruling, and carries no personal names (a test scans the fixtures, goldens and generated reports). The guard
  requires a hedge ("reading", "uncertain", "question for counsel", "whether", "not a court decision" or the
  D-number) in a sentence that states an uncertain row's reach, and still fails a sentence that contradicts the
  modeled reading. The starter-bill reach check lists every caveat. Two SB 1346 brief sentences that come from the
  bill layer are held for Paul and listed in the test; the HB 2186 brief adds the 53 Pa.C.S. § 2962 / FCCHRA § 18
  question for counsel. Stored data snapshots made before D-201 keep their old wording until their next re-pull.

## All 51 jurisdictions (L8)

`pipeline/law/jurisdictions.py` is one adapter framework, and `pipeline/law/jurisdictions.json` holds the
per-jurisdiction config (D-198). The code knows formats (HTML page, PDF, contents page with section links), not
states.

Each jurisdiction has an adapter:
- **pa, nh:** the full L2-L7 adapters.
- **generic:** the official source, which must be reviewed before access is recorded in `sources.json`. The
  zoning-enabling statute documents and a section-heading pattern to split them by. For WA, OR, MT and ME, also the
  L3 enacted-reform documents.
- **limited:** why nothing is downloaded, with the date of the check.

The commands:
- **`review`:** reads every host's robots file, including the lines for `*` and AI agents. It then reads the terms,
  disclaimer and policy pages linked from the home page and quotes their sentences on reuse or automated access.
- **`acquire`:** downloads only after `access.Gate` has checked robots and terms again. Robots and terms quotes go
  into provenance.
- **`make law-health`:** runs offline. For each jurisdiction it reports the adapter, the last snapshot, record
  counts, tier and the reason for any limit.

Generic jurisdictions are **Partial**: only their main zoning-enabling chapter is collected in L8. Drafting rules,
introduced bills and the reach map wait for a later step, and nothing more is claimed.

## Replication (D-201)

From a clean checkout, offline unless stated:

1. `make test-law` rebuilds every golden from the committed fixture snapshots and compares byte for byte
   (starter bills, reach checks, the loophole scan); `uv run python -m pipeline.law.pa fixture` (also `nh`,
   `states`) rebuilds the fixture snapshots from the small committed extracts.
2. `make law-data` (network, through the access gate) acquires the corpus into `data/law/`; `make law-replicate`
   then checks it against the committed text-hash manifests (`packages/law/manifests/`): raw files against their
   recorded checksums, stored texts against the manifests, and the generic adapters' snapshots rebuilt from `raw/`.
   A re-acquisition on another day differs where the publishers changed their texts; the re-pull's diff reports say
   where. Limit: Pennsylvania and New Hampshire have no offline rebuild, so for them the check covers the raw
   checksums and the stored snapshot (text hashes and its whole SHA-256), not text reproduced from `raw/`.
3. `make law-starter`, `make law-loopholes` and `make law-reach` (model runs through the documented command line)
   rebuild the exports; every output names its law inputs (`law_inputs`: each snapshot's date and SHA-256) and the
   model version it was tested against (`model-pin.json`), and the R14 validator checks every number against its run.

## Keeping current (L9)

`make law-repull` runs one pass and exits; the repository runs no daemon. It is configured in
`pipeline/law/repull.json` (D-199). A pass does the following:

- **Selects** every non-limited jurisdiction whose latest snapshot is at least `interval_days` old (30 days; PA and NH
  14).
- **Re-checks, mandatory, before any download:**
  - the robots files against the reviewed hashes in `sources.json` (`robots_reviewed`);
  - the terms excerpt;
  - the AI-agent rule, against every URL the last acquisition fetched.

  - the policy links on each host's home page (terms, policy, privacy, disclaimer, copyright, licence links): the
    first pass records them in `data/law/_review/policy_links.json`, and a link added or removed later demotes (D-201).

  If a robots or terms file changed, the terms cannot be read, a home page's policy links changed, or the AI-agent
  rule blocks, the jurisdiction is **demoted**. Its snapshot for the day has tier `limited` and the reason, nothing
  is downloaded, and `make law-health` lists it as DEMOTED until someone re-reviews the source. Unreadable terms
  (an HTTP error, no text, or the reviewed passage gone) limit the source at an acquisition too (D-201).
- **Re-acquires** what passed under the day's date. The previous snapshots stay in `data/law/<st>/<date>/`, indexed
  in `data/law/<st>/history.json`.
- **Writes a diff report** to `data/law/<st>/diffs/<old>_<new>.json` and `.md`: sections added, removed and
  changed, bills added and removed, versions and status entries added, and the tier.
  `make law-diff` writes the latest diff for every jurisdiction.

**Access and replication (D-201).** Each acquisition archives the robots and terms files as read, byte for byte, in
the snapshot's `raw/_access/`, and records the whole terms page's hash beside the reviewed excerpt's. A download is
also refused under the AI-agent rule when a response reserves the content from AI or text-and-data mining
(`X-Robots-Tag: noai`, a TDMRep `tdm-reservation: 1` header, or a robots meta tag with `noai`), including on a
second-level followed page; a server's `Retry-After` is honoured (capped at five minutes). A dated snapshot is never
overwritten with other content (`--label`, formerly `--date`, names it). Text-hash manifests of every jurisdiction's
latest snapshot are committed in `packages/law/manifests/` (refreshed by a re-pull), and `make law-replicate` checks,
offline, that the raw files match their recorded checksums, the stored texts match the manifests, and the generic
adapters' snapshots rebuilt from `raw/` into a scratch folder match too. Every output (starter bills and their lever
settings, the reach check, the durability reports and comparison) carries `law_inputs`: each loaded snapshot's date
and SHA-256. The law rows of `docs/DATA_PROVENANCE.md` are generated from `pipeline/law/sources.json`
(`python -m pipeline.law.provenance`; a test fails when they differ).

Every request goes through `pipeline.http`, so the schedule window, monthly budget and caps in
`pipeline/bandwidth.yaml` apply. A pass started outside the window does nothing. A pass that hits a limit stops and
records "deferred".

To schedule it, add an entry like this to a machine's own crontab, or a scheduled CI job that runs the same command.
None is installed in the repository.

```
# m h dom mon dow   (inside pipeline/bandwidth.yaml's window)
30 1 * * 1   cd /path/to/repo && make law-repull >> logs/law-repull.log 2>&1
```

## Commands

```sh
make test-law                                             # typecheck, tests, rules (part of make test)
node packages/law/src/cli.ts status                       # version, model pin, model present or not
node packages/law/src/cli.ts levers packages/law/fixtures/lever-settings/pa_sb1346.json
node packages/law/src/cli.ts bundle outputs/run_42.json --levers <doc.json> --out bundle.json
node packages/law/src/cli.ts impact [bundle.json]         # "impact not computed" without a bundle
make law-data                                             # acquire the law corpus, all 51 jurisdictions (network)
make law-health                                           # all 51 jurisdictions: tier, counts, limit reasons (offline)
make law-repull                                           # one re-pull pass: re-check, re-acquire what is due, diffs, history
node packages/law/src/cli.ts snapshot [snapshot.json]     # check a law snapshot; print its coverage
node packages/law/src/cli.ts starter adu [--settings s.json] [--edits e.json] [--run run.json]   # starter bill
make law-starter                                          # both PA starter bills: Word + PDF with impact appendix
make law-starter-nh law-loopholes-nh                      # New Hampshire starter bills; their durability report (L7)
node packages/law/src/cli.ts starter adu --state nh       # --state nh: New Hampshire for starter, loopholes, reach, snapshot
make law-loopholes                                        # durability report for HB 2186 and SB 1346
make law-reach                                            # reach, conflict and preemption check
```

## Files

| Path | What |
| ---- | ---- |
| `schemas/` | JSON Schemas of the two interface documents and of the law snapshot |
| `src/corpus.ts` | Snapshot checks: schema, citations, provenance, coverage tier |
| `src/jsonschema.ts` | Small schema validator (the subset these schemas use; unknown keywords throw) |
| `src/contract.ts` | Checks and converts both documents; impact text |
| `src/cli.ts` | Command line |
| `tools/rules.ts` | The package's rules: banned words, emails, neutrality of data, terms recorded per source |
| `fixtures/` | Lever-settings documents for the Pennsylvania bills; one synthetic run file (made-up numbers); a Pennsylvania snapshot built from tiny extracts (`fixtures/pa/`) |
| `model-pin.json`, `masked-states.json` | Pinned model version; pinned copy of the D-157 state list |
