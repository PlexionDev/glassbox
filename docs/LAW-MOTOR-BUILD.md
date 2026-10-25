# LAW-MOTOR-BUILD.md — Glassbox legal system
Build spec for Claude Code. Functional only; no visual design.

**What it is:** a separate subsystem that knows each state's housing law and turns policy choices into a state-specific **starter bill**, a **loophole (durability) report**, and a **legal-reach check**, with impact numbers supplied by the forecasting model.

**Vehicle architecture:** V12 (rear) = forecasting model. Electric motor #1 (front) = this legal system. Electric motor #2 (front) = TBD by Paul. One chassis (one public repo, separate packages), three independent drivetrains.

---

## 1. Separation rules (non-negotiable)
1. **Own package:** `packages/law/` (code), `pipeline/law/` (acquisition), its own tests, rules checks, version number and changelog.
2. **Runs standalone:** browse a state's laws, generate a starter bill, run a loophole check, all without the model. Impact sections then read "impact not computed".
3. **One coupling only:** the law system calls the model through a documented interface:
   - `law → model`: a **lever-settings document** (JSON, schema-validated) produced from a bill's provisions.
   - `model → law`: a **run bundle reference** (run ID, model version, results) used for the impact appendix.
   - Neither package imports the other's internals. A contract test fails if they do.
4. **Independent freezing:** the model can be frozen (blind tests) while the law system keeps changing. The law system pins the model version it was tested against. The pin travels with `packages/law/model-limits.json` (D-222): the model limits the impact appendix states, by starter-bill kind, kept in step with the model's limits text by a repository test; the law package reads no model internals.
5. **No effect on model outputs:** golden outputs must be byte-identical with the law package added, removed or changed.

## 2. Contest-rule compliance (applies to everything here)
- **No large data in the repo.** The corpus is acquired by the pipeline at run time, with checksums and provenance. Only small fixtures (synthetic or tiny public extracts) are committed.
- **Automated acquisition only.** If a state's source blocks automated access or its terms forbid it, the state is marked **limited** for that item. No manual copying.
- **Terms checked per source before any download,** recorded in provenance.
- **Official legal text only:** bills and statutes from legislature or official state sources. Under *Georgia v. Public.Resource.Org* (2020), official legislative text isn't copyrightable, but **privately written annotations, headnotes and advocacy "model bills" are**: never store or reuse them (study only, cite if referenced).
- **No PII.** No sponsor contact data beyond official public records already allowed elsewhere.
- **Neutral.** Effects and tradeoffs only. No vote strategy, no political tactics, no targeting of legislators.
- **AI-use disclosure** for any AI-assisted step (see §7).
- All existing rules: Rules Gate, licenses, no-inspection rule for masked states until the blind tests are scored (lifted for WA, NC, MI and MT by D-284 once they were scored; the Spokane and Montana reserve seals are kept).

## 3. The 51-jurisdiction law database
### 3a. What's collected per jurisdiction (50 states + DC)
| Item | Content |
|---|---|
| **Zoning-enabling law** | The statutes reforms amend (e.g., PA Municipalities Planning Code and relevant Title 53 parts; NH RSA ch. 672–677), current text, section by section |
| **Enacted housing reforms** | ~2016 onward, tagged by type: ADU, missing middle, lot size, parking, permit deadlines / deemed approval, third-party review, commercial-to-residential, single-stair, manufactured/modular, occupancy limits, institutional land, fees, others |
| **Introduced bills** | Including failed ones, same tags, with status history |
| **Drafting rules** | The state's bill-drafting manual / style rules: format, definitions, amendment marking, effective-date and severability conventions |
| **Reach map** | Which local governments the zoning law covers; home-rule status; city classes excluded (e.g., PA first- and second-class cities and the MPC) |
| **Loophole library** | Documented local workarounds to past reforms and the clauses used to close them (see §5) |

### 3b. Sources (in priority order)
1. Official legislature and state code websites (source of truth).
2. Open States (bill metadata) and LegiScan (bill text/metadata, openly licensed with attribution) to locate bills and versions.
3. State drafting manuals from legislative service agencies.
Each source gets an adapter; terms recorded; robots and rate limits respected.

### 3c. Data model (one schema for all states)
- `statute_section`: jurisdiction, code, title/chapter/section, current text, effective date, source URL, retrieved-at, checksum.
- `bill`: jurisdiction, session, number, title, status history, sponsors (official record), versions (text per version), source, tags.
- `clause`: text, source bill/statute + section, jurisdiction, year, enacted (y/n), reform type, function (grant, limit, preempt, define, deadline, fee cap, enforcement…), parameters it carries (e.g., size limit, unit count), lever mapping.
- `drafting_rule`: jurisdiction, rule type, value, source.
- `reach`: jurisdiction, local government class, covered by which statute (y/n/uncertain), source.
- `loophole`: tactic, evidence (state, year, source), affected lever(s), estimated mechanism, closing clause(s) with provenance.
- Every record: snapshot date, source, terms reference, confidence label.

### 3d. Coverage tiers (shown per state, like data tiers)
- **Full:** current zoning-enabling statutes + enacted reforms + drafting rules + reach map.
- **Partial:** some of the above.
- **Bills only:** bills found, statutes or drafting rules unavailable.
- **Limited:** blocked by terms or access.

### 3e. Keeping current
Scheduled re-pull (configurable), diff report of changed sections/bills, snapshot history kept by date. Every generated document states its snapshot date.

## 4. Starter-bill generator
### 4a. Inputs
A jurisdiction + a set of provisions (from the bill builder, "Generate" packages, or manual choice), each with structured settings (e.g., ADU size cap, units per lot, parking, fee cap, deadline days, tiers by objective criteria).

### 4b. Assembly
1. Select clauses from the clause library matching each provision, preferring: (i) enacted language from the same state, (ii) the state's introduced bills, (iii) enacted language from other states.
2. Adapt to the state's drafting rules and to the **exact current statute sections** being amended (cite section numbers that exist in the current snapshot).
3. Fill structured parameters into the clause slots.
4. Add standard parts per the state's conventions (title, definitions, effective date, severability).
5. Attach a **provenance table:** every clause → source bill/statute, state, year, enacted or not.

### 4c. Settings and text stay linked
- Structured settings drive both the text and the lever-settings document sent to the model; changing a setting regenerates both.
- Free-form text edits are allowed. Once edited, the document carries: "Impact figures reflect the provisions as generated; edited language has not been re-analyzed." Edited spans are tracked.

### 4d. Output
- **Editable Word (.docx)** for legal teams (tracked-changes friendly), user-named.
- **PDF** for sharing, with the **impact appendix** (from one model run): statewide range and confidence, district table, chamber summary, limits, run ID, snapshot date.
- **Header/footer on every page:** "Starter draft generated by Glassbox. Not legal advice. Requires review by legislative counsel / the state's bill-drafting office before introduction."
- Optional: the loophole report and reach check bundled in.

### 4e. Pre-export checks (fail or flag)
- Every cited section exists in the current snapshot.
- Defined terms are defined once and used consistently.
- Effective date present; severability per state convention.
- Each provision maps to a lever (or is marked "not modeled" with bias direction).
- Reach check run (see §6) and its result shown.
- Number validator: every number in the appendix matches the run bundle.

## 5. Loophole finder (durability report)
### 5a. Library
Built from documented cases: tactics local governments used to blunt state reforms and the clauses that closed them. Initial categories:
- fees set high enough to stop projects;
- design, size, setback or lot-coverage rules that negate the permission;
- owner-occupancy requirements;
- parking requirements left in place;
- discretionary or slow review (no deadline);
- utility hookup charges or infrastructure moratoria;
- short-term-rental or deed-restriction workarounds;
- partial-coverage gaps (classes of municipalities not reached).
Each entry: evidence (state, year, cited source), closing clause(s) with provenance, affected model lever(s).

### 5b. Scan
For a draft bill (generated or uploaded from a supported state), check each provision for open loopholes: e.g., "no fee cap", "no deemed-approval deadline", "owner occupancy not prohibited", "parking not addressed".

### 5c. Estimate (via the model coupling)
For each open loophole, run the lever setting that represents its use (e.g., fee at a documented high level; approval delay) and report the **homes lost** range versus the bill with the loophole closed. Label evidence grade.

### 5d. Output
Per loophole: what it is, where towns used it before, estimated homes at stake (range), suggested closing clause with provenance. Neutral wording: describes how a provision can be evaded and how others closed it; never political strategy.

## 6. Reach and conflict check
- **Reach:** which local governments the amended statute actually covers; flag excluded classes (e.g., PA MPC and first/second-class cities) and home-rule questions for counsel.
- **Conflicts:** other statutes that keep a contradicting rule in force (e.g., separate parking or subdivision provisions), using the statute snapshot.
- **Preemption language present / absent** where the state's practice requires it.
- Output flags with confidence; nothing is presented as legal advice.

## 7. AI assistance (bounded)
- AI may **adapt wording of library clauses** to the target state's format and parameters, and may **summarize** statutes for internal tagging.
- AI may **not** invent new legal provisions, citations or section numbers. Every AI-adapted span is diffed against its source clause and shown; citations are validated against the snapshot.
- Logged in `docs/AI-USE-LOG.md` and disclosed.

## 8. App and brief hooks (functional)
- **Full brief, bill section:** clause table now links each clause to its source and shows reach/conflict flags and loophole flags.
- **Export:** "Starter bill (Word)", "Starter bill + impact (PDF)", "Durability report", "District report".
- **"Generate" integration (when built):** choosing a package from the goal finder pre-fills the provisions.
- **Coverage badge per state:** Full / Partial / Bills only / Limited.

## 9. Build order and "done when"
| Step | Done when |
|---|---|
| **L1 Skeleton + contracts** | Package created; lever-settings and run-bundle interfaces documented with schemas; contract test proves no cross-imports; golden outputs unchanged |
| **L2 Pennsylvania corpus** | MPC and relevant Title 53 sections, HB 2186 / SB 1346 / HB 2185 / HB 2155 / HB 2109 versions, PA drafting rules, PA reach map (incl. first/second-class cities), terms recorded, coverage = Full |
| **L3 Clause library (PA + reference states)** | Clauses extracted and tagged from PA bills and from enacted reforms in reference states (e.g., CA, WA, OR, MT, ME, NH, TX), each with provenance |
| **L4 Starter bill (PA)** | Generates a PA ADU and a missing-middle starter bill in PA format amending the correct current sections; passes all §4e checks; Word + PDF with impact appendix from one model run |
| **L5 Loophole finder (PA)** | Library seeded with documented cases; scan + homes-at-stake estimates for HB 2186 and SB 1346; closing clauses with provenance |
| **L6 Reach/conflict check (PA)** | Correctly flags SB 1346's MPC reach (Philadelphia/Pittsburgh) with the home-rule caveat; conflict scan runs |
| **L7 New Hampshire** | Same as L2–L6 for NH |
| **L8 All 51 jurisdictions** | Adapters for every jurisdiction; coverage tier assigned to each; all-jurisdictions health check passes; limited states explained |
| **L9 Keeping current** | Scheduled re-pull, diff reports, snapshot history |

Every step through the usual review; nothing here touches model tuning or the blind-test sealing.

## 10. Tests
- Contract tests (no cross-imports; schema validation both directions).
- Citation validator (every section cited exists in snapshot).
- Provenance completeness (every clause has a source).
- Golden starter bills for PA (byte-stable given the same inputs and snapshot).
- Loophole estimates reproduce with the same model run ID.
- Terms/robots compliance check per adapter.
- Neutrality/banned-words check on all generated text.
- Masked-state guard respected until lifted.

## 11. Out of scope (for now)
Vote counting, legislator persuasion, automated emailing of legislators, filing-ready legislation, annotated codes, privately owned model-bill text.
