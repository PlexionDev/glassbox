# CLAUDE.md — Glassbox
**Glassbox** (fuller form: Glassbox Housing). Tagline: *An open, glass-box model of housing legislation. Every number traceable.* Independent and open source. Developed by Plexion. (Renamed from its earlier working name on 2026-10-15, D-058; the old name must not reappear in copy — R19.)
Read this file at the start of every session. **This file will become public when the repository is published — it contains technical guidance only.** Strategy, outreach and business notes live in a private folder outside the repo (`<projects folder>/permit-private/`) and must never be copied into this repository.

Challenge: Housing Data and Technology Innovation Challenge (sponsor Arnold Ventures; administrator The Turnout). Team "Plexion" (solo; Paul Martinez, Team Leader).
Coding period: **Oct 14, 2026 9:01 AM ET → Dec 16, 2026 11:59 PM ET.** Target submit: **Dec 15.**

## 0. Mission
Estimate what state housing legislation will likely produce over five years — as **ranges and odds, never a lone number** — explain why, state the limits, **prove the method on reforms that already happened**, and show **what a bill does for every legislative district**, including where it falls short and which provisions would broaden its effect. Showcase **Pennsylvania** on real pending bills; run for **any state**.
**Principle above all:** trustworthy numbers first, legislative experience on top. Finished and honest beats ambitious and half-built. **Neutral:** describe effects and tradeoffs; never advocate for or against a bill.

## 00. PRIVACY RULES (until Paul says the project is public)
1. GitHub repo **private** (PlexionDev). Do not change visibility. Do not create public forks, gists, or public issues.
2. **No public deployments.** Run locally. If a hosted preview is needed, only a Vercel deployment with **Deployment Protection** covering every URL, in a **separate project** from EaseScore; never attach a domain; never create an unprotected production URL. Ask Paul before any deploy.
3. **No external posting:** no package publishing, no public datasets, no blog/social posts, no README badges that link publicly.
4. **No telemetry or analytics** in the app until launch.
5. **Never touch EaseScore** (its repo, Vercel project, Supabase, domains). Never copy EaseScore or Plexion proprietary code.
6. **No secrets in the repo**; gitleaks pre-commit; `.env` git-ignored; no API keys required by design.
7. **No strategy documents in the repo** (competitors, outreach, funding, business plans). If asked to write one, save it to `<projects folder>/permit-private/`.
8. The repo goes public only on Paul's explicit instruction (planned Dec 8–10). Before that, run the **pre-publication checklist** (§17).

## 1. NON-NEGOTIABLES (Official Rules + Handbook)
### 1a. Gates — must stay green from the Foundation phase on (fail = disqualified)
| # | Gate | How we satisfy it |
|---|---|---|
| G1 | Reproducible setup, no undocumented manual steps | `make setup && make data && make test && make app` (or `make all`); CI runs it on a clean runner |
| G2 | Automated tests of core logic, pass on clean checkout, documented command | `make test`: unit, golden, invariant, sensitivity, retrocast regression |
| G3 | No committed secrets; secret scanning on; zero unresolved alerts | No keys needed by design; gitleaks pre-commit + CI; push protection when public |
| G4 | Dependabot + CodeQL; no unaddressed critical/high (or justified) | Template workflows; Dependabot weekly |
| G5 | License: **Apache-2.0** (MIT/BSD-3/BSD-2 also allowed) | `LICENSE` + README rationale |
| G6 | Public GitHub repo at submission | Build private → **go public Dec 8–10** (confirm with organizers) |
| G7 | SBOM | GitHub export (SPDX) + CI CycloneDX |

### 1b. Deliverables (all required; use the official templates)
Interactive tool (functional) · slide deck ≤30 slides PDF · demo video ≤5 min, no-login link · **Model & Assumptions Overview** ≤25 pp (purpose/scope, assumptions+rationale, data+cleaning, methods/equations/scenarios, limitations, sensitivity, intended users) · source code runnable by a third party · **Policy Scenario Comparison** ≤4 pp non-technical · SBOM · template **Data Provenance** and **Disclosures**.

### 1c. Scope
Baseline + **all 5** benchmark scenarios, state level, five-year horizon, outcome measure chosen and justified; per scenario: change vs baseline, drivers, sensitivity, what the model can't tell policymakers.
1. **ADU:** one per single-family parcel; detached/semi-detached; **≥600 sq ft**; no added parking.
2. **Missing middle:** 2–6 units on SF-restricted parcels; ≤3 stories; setbacks/coverage non-binding.
3. **TOD:** higher height/FAR near major stops; **we define stops + distance and justify**; parking may drop.
4. **Parking:** reduce/eliminate minimums; **state what developers build anyway**.
5. **Fees:** cut 50% assuming **$50,000/unit**.
State-specific scenarios encouraged → **real PA bills** (§5).

### 1d. Licensing, data, disclosure
- Code Apache-2.0. **Banned:** GPL, AGPL, **LGPL**, MPL, EUPL, CC0, Unlicense. **Every dependency** permissive and compatible with **closed-source downstream** use; SBOM is the source of truth.
- Traps: GEOS (LGPL) via Shapely/GeoPandas/DuckDB-spatial in shipped runtime; Mapbox GL ≥v2 (use **MapLibre**); Google tiles/imagery; PolicyEngine (AGPL); Llama/Gemma licenses.
- Data: terms must not impair downstream users (non-commercial may be inappropriate); paid/proprietary only with free continued end-user access; **no large data in repo** — automated acquisition from authoritative source; **no PII**; document source, version, access date, license, cleaning, limitations.
- **Transparency explicitly scores** "what data was available in that state, what data was used" → **State Data Availability Ledger**.
- Disclose AI tools (Claude Code; GitHub Copilot if used), models/weights, APIs/services, third-party code/data.
- **Original work only.** No EaseScore or Plexion proprietary code. Only Paul builds; Paul must be able to explain every module.

### 1e. Conduct
- **Never speak to media about or on behalf of Arnold Ventures / The Turnout**; no use of their names/logos without permission (survives the contest).
- Professional conduct toward all participants. 
- Demo round Jan 20, 2027 (15 min showing the tool + 5 min Q&A). Finalists may be asked to sign a non-exclusive, non-commercial Sponsor License.

### 1f. Scoring — design against this
| Criterion | Weight | Wins it |
|---|---|---|
| Transparency & Explainability | **30%** | Visible, sourced assumptions; data available vs used; sensitivity; plain language + technical companion; annotated code |
| Replicability & Scalability | **25%** | Apache-2.0; modular; **swappable data adapters**; assumptions separate from mechanics; tests; one-command setup; pinned deps |
| Usability | **20%** | Clear UI; easy comparison; plain language; stable |
| Methodological Soundness | **15%** | Sound economic/land-use logic; valid parameters; ranges; consistency; tests prove the method |
| Policy Insight | **10%** | What drives differences; which assumptions matter; limits; **thin-data states** |
Tie-break: Transparency. Avoid: parcel precision as the point, opaque models, paywalls, point forecasts, unverified AI code.

---


## 2. LOCKED DECISIONS
- **Demo states:** **Pennsylvania** (county patchwork, T3) + **New Hampshire** (D-047): Census permit counts match the state's own municipal survey within about 5% statewide (0.86–1.03, 2020–2024; usable at state/county level with a stated ±15% outcome band, not town level). **Rhode Island** was replaced because Census permits undercount it by a third to a half, unevenly by town (D-037); it stays runnable as a data-quality caution example. **Connecticut** (CC0, ~1.32M parcels with zoning) is a one-slide rich-data comparison. **Tennessee out** (no automated downloads; largest counties missing). Tool runs for **all 50**.
- **One interface:** plain language front and center; full industry detail layered underneath (hover definitions, "Details" drawers, glossary). No modes, no seats.
- **Probability everywhere:** P10/P50/P90, odds of hitting a goal, confidence labels with reasons.
- **Receipts:** simple on screen, bottomless in the printable report; every number traces to an assumption + dataset + version in one click.
- **AI never computes.** Bill reading is rule-based; optional AI assist off by default, permissive model (Phi-4 MIT / IBM Granite / Mistral Apache-2.0), in-browser or local, human-confirmed, number-validated.
- **Prototype pro formas** by county/market tier, not parcel-by-parcel.
- **National Zoning Atlas = restricted** (terms require written permission; Mercatus files have no stated license). Not in core. Optional adapter only with broad written permission (reuse, redistribution of derived results, downstream commercial use). Look for **government-run** zoning atlases instead (e.g., Washington State).
- **Restricted means data files, not research:** Mercatus-hosted data files stay out. Published research (Mercatus or anyone else) may be cited with attribution as an outcome benchmark or cross-check; primary retrocast outcomes come from official city/state permit data (D-063).
- **"Bring your own data" adapters** are a formal, documented part of the design (any licensed dataset, including a state's own data).
- **Legislator data:** official public sources only (PA General Assembly site, Open States). Members, districts, committees, sponsorships, **official office contacts**. Staff only where officially published, via official channels. No scraped personal data, no profiles. **Benefit to the district, never predicted votes or party targeting.** Allowed fields only: name, **initials avatar** (no portraits — neither embedded nor hotlinked — unless the General Assembly grants written permission compatible with our license rules; D-056) with a "View official page" link, party, committees, housing bills sponsored/co-sponsored (linked to official bill pages), a link to the member's own stated priorities on their official site, official office contact — each with an **"as of" date**. Never: vote predictions, persuasion or influence profiling, news/social/donor data, or model-written characterizations of a person (synopses describe the **district** from data, never the member).
- **Neutral:** any legislator can load any bill, including ones they oppose. Reports show costs and risks next to benefits.

---


## 3. ARCHITECTURE
```
/assumptions   YAML: value, distribution, units, source, citation, rationale, last_reviewed
/adapters      per-state + per-provider: fetch() → raw, clean() → canonical tables (PA, RI, CT, any-state national)
/pipeline      Python: make data → authoritative downloads, checksums, provenance.json, Parquet
/model         TypeScript: pure, typed, tested functions; shared by browser app + Node CLI; no I/O
/districts     PA House (203) + Senate (50) boundaries; tract/county→district population-weighted crosswalks
/bills         rule-based bill reader + bill definitions (HB 2186, SB 1346, HB 2185, parking bill, MPC update)
/app           Vite + React static build + MapLibre (D-094); deck.gl optional; DuckDB-WASM reads Parquet; no server, no DB
/docs          templates: Model & Assumptions Overview, Policy Scenario Comparison, Data Provenance, Disclosures; DECISIONS.md; AI-USE-LOG.md
/tests         unit · golden · economic invariants · sensitivity · retrocast regression · pipeline smoke (offline fixtures)
```
CI: license checks fail on copyleft/unknown (`pip-licenses`; npm licenses read from `package-lock.json`, docs/DECISIONS.md D-006); lockfiles pinned; Dependabot weekly; gitleaks.

---


## 4. THE MODEL
### 4.1 Outcome measure
**Units authorized by building permits (Census BPS)**, county → district → state, annual, five years. Justify: consistent nationally, monthly, long history (retrocast + siblings), closest observable signal to policy. Optional completions via documented lag.

### 4.2 Baseline
Per county: trend fitted to 10–20 years of BPS, conditioned on rates/costs; uncertainty from residual bootstrap + macro draws.

### 4.3 Scenario increment
```
ΔU(c,s,t) = Σ_k  Eligible(c,k,s) × P_pencil(c,k,s,t) × Uptake(k,s,t) × UnitsPerProject(k)
            × DemandAbsorption(c,t) × CapacityLimiter(c,t) − Substitution(c,s,t)
```
- **k = prototype** from the user-facing **prototype library**: detached ADU 600 sq ft, duplex, triplex, fourplex/6-plex ≤3 stories, TOD mid-rise, parking-light infill. Editable, sourced.
- **Eligible:** tiered — T1 parcels+zoning where licensed (e.g., CT) → T2 parcels/land use → T3 county patchwork (PA via PASDA/county portals) → T4 national (footprints + NLCD + ACS structure counts + sibling imputation). Tier shown on every output.
- **P_pencil (investor logic — our edge):** probability that **yield on cost ≥ required return**, where **required return = 10-yr Treasury + risk premium** (premium estimated from history of starts vs spreads) and financing cost follows the rate path, scaled by **lending conditions** (Fed Senior Loan Officer Survey). Value from FHFA HPI / ACS values / HUD FMR rents (cap-rate); cost = hard cost (BLS PPI-indexed) × size + soft + **fees** + **parking** + financing + land. Two investor types: **small local builders** (bank-credit sensitive; ADUs, missing middle) and **institutional** (yield/capital-flow sensitive; larger multifamily).
- **Uptake:** distribution from **sibling evidence** of real reforms (CA ADUs, Portland RIP, Houston, Austin HOME, Minneapolis, Spokane…), with ramp.
- **DemandAbsorption (jobs layer):** jobs and wages (QCEW), job creation/destruction and establishment births/deaths (Census BDS, QWI), commuting sheds (LODES), migration (IRS), income (BEA), household formation (ACS). Announced plant openings/closures (state announcements, WARN notices) as optional shocks.
- **CapacityLimiter:** builder capacity (County Business Patterns); infrastructure flags (PA DEP Act 537 sewer limits).
- **Substitution:** units that would have been built anyway.

### 4.4 Scenario mechanics
| Scenario | Change in the equation |
|---|---|
| ADU | Eligible = SF lots with room; ADU prototype; parking cost 0; owner-uptake ramp from siblings |
| Missing middle | SF-restricted lots; 2–6 units ≤3 stories |
| TOD | Major stops = rail/BRT + high-frequency bus (define headway); radius 0.5 mi (sensitivity 0.25/0.75); FAR/height uplift; parking reduced |
| Parking | Parking cost removed; developer-provided parking from density/transit access (cited) |
| Fees | $50K → $25K/unit benchmark **plus "PA reality" companion** (sampled real PA fees; no school impact fees; Act 209 limited) |
| PA bills | §5 |

### 4.5 Uncertainty and sensitivity
Seeded Monte Carlo (~5,000 draws) over all YAML distributions + macro paths; **paired draws** for baseline vs scenario; P10/P50/P90, odds of meeting a goal (e.g., PA's **450,000 homes by 2035** target), confidence labels; tornado + variance shares ("which assumptions matter most").

### 4.6 Economic invariants (tests)
Fee cut never reduces output · removing parking cost never lowers P_pencil · higher Treasury yield never raises P_pencil (all else equal) · units built ≤ units allowed · ΔU = 0 with no new eligible lots · Σ counties = state · Σ districts = state · same seed ⇒ identical results · P10 ≤ P50 ≤ P90.

---


## 5. REAL PENNSYLVANIA BILLS (state-specific scenarios)
| Bill | What | Status (as researched) | Model |
|---|---|---|---|
| **HB 2186** (Rep. John Inglis, D-Allegheny) | One ADU per residential lot **by right**, statewide; municipalities may set reasonable standards | died at the end of the 2025 to 2026 session; analyzed as a proposal (official record read 2026-12-01; it passed the House 139 to 62 on June 1, 2026) | ADU scenario, all municipalities |
| **SB 1346** (Sen. Greg Rothman, R-34; PN 1747) | Senate ADU version; amends the MPC (Act 247); MPC § 107 does not name first- or second-class cities, so **Philadelphia and Pittsburgh are treated as excluded** (the reading the tool uses; whether "home rule municipality" brings them in is a question for counsel; Paul, D-204) | died at the end of the 2025 to 2026 session; analyzed as a proposal (official record read 2026-12-01) | ADU scenario with exclusions; **House vs Senate comparison** |
| **HB 2185** (Inglis) | Duplex/triplex/quadplex in single-family zones | died at the end of the 2025 to 2026 session; analyzed as a proposal (official record read 2026-12-01) | Missing middle |
| **HB 2155** (Scott; parking minimums) | Prohibits municipal minimum parking | died at the end of the 2025 to 2026 session; analyzed as a proposal (official record read 2026-12-01) | Parking scenario |
| **MPC modernization** (Sen. Schwank) | Updates Municipalities Planning Code | Passed Senate June 2026 | Optional state-specific scenario |
Goal reference: Shapiro housing plan — **450,000 new units by 2035**; ~**185,000 short** at current build rate. Verify every bill's text/status from the official legislature site before modeling; encode each bill in `/bills` with clause-to-parameter mappings and receipts.

---


## 6. VALIDATION — "Observatory-lite"
- **Retrocasts** on several real reforms using **pre-reform data only**: CA ADU laws (HCD APR; ~1,336 permits 2016 → ~26,924 in 2023), Houston lot size, Portland RIP, Austin HOME, Minneapolis 2040 (construction effect contested), Spokane; New Hampshire's 2017 ADU requirement (and HB 577, 2025; outcome data thin — no statewide ADU counts, town surveys only); Auckland as a contested case.
- **Calibration card:** "our 80% ranges contained the actual outcome X% of the time."
- **Sibling-blend counterfactuals** (synthetic-control style) with pre-trend checks and placebo tests.
- **Live flagship:** **Pittsburgh's 2025 minimum lot-size reform** — tracked with real permit data since passage vs similar cities ("working / too early / underperforming"), shown honestly.
- Mentor review of the method during the Evidence phase.

---


## 7. THE PRODUCT (one interface, plain language first)
1. **Landing:** two-sentence purpose, 60-second explainer, "Start".
2. **Guided answer (three clicks, no training):** state → bill or reform → economic conditions → one sentence with range, odds, confidence, and a "why" line. **Economic conditions step (E-134, D-169):** the user chooses **typical** (default: today's baseline), **expansion** or **downturn** (`node cli/run.ts --economy …`); the answer shows the reform comparison under each and says on screen: "Glassbox compares policies under a chosen economy (typical, expansion or downturn, built from historical periods); it does not forecast the housing cycle." Next to it, the plain cycle-bias disclosure: the baseline ran high in the 2005–2009 bust and low in the 2010s expansion; see D-168. Every result is labelled "under a <condition> economy". Downturn results for ADU, missing middle and TOD carry the label "Downturn includes the recession stress path (E-043), a stress assumption, not a fitted relationship" (E-135, D-173); expansion has no stress path.
3. **Chamber view (signature):** hemicycle of all **203 House / 50 Senate** seats colored by benefit (strong / moderate / minimal), majority line (102 / 26), toggles for **House vs Senate version** and **gap-finder amendments**; tap a seat → district report. **Benefit, not votes; no party coloring.**
4. **District report (×253):** likely homes with range and where; who benefits; local tax revenue by taxing body; jobs/workforce context; concerns (sewer, parking, schools) addressed honestly; peer evidence; legislator, committees, co-sponsorships, **official office contact**; print/export.
5. **Gap finder:** for low-benefit districts, the binding constraint + simulated fixes (e.g., septic/rural rehab provisions, infrastructure funding, LERTA abatement) and the effect on the benefit map.
6. **Co-sponsor builder:** export co-sponsorship memo draft + all district appendices.
7. **Scenario comparison:** all five benchmarks + PA bills side by side (fan charts), "what drives the difference"; scenario versioning with side-by-side compare.
8. **3D statewide time-lapse** (deck.gl): 2026–2031, uncertainty as glow.
9. **Show the math:** any county/district → full equation chain with receipts. **Every result** (headline, chart, district report, export) carries three controls: one-click **Show the math**, **editable assumptions**, and **Reproduce** (run ID, model version, data versions with checksums, and the exact command to rerun it). See §18.
10. **Assumptions + prototype library:** every parameter sourced, ranged, challengeable.
11. **Proof:** retrocasts, calibration card, Pittsburgh live tracker.
12. **Data ledger** (state availability vs used) + Disclosures.
13. **District map:** state House / Senate boundaries (chamber toggle; Census TIGER state legislative districts, public domain; MapLibre GL — no Mapbox GL ≥ v2, no Google Maps), colored by **binding constraint** (zoning, value gap, demand, infrastructure) with a toggle to color by **benefit under the loaded bill**. Click a district → right-side panel: (a) data-generated plain-language synopsis of the district (housing stock, prices vs incomes, value gap, vacancy, jobs trend — template text filled from model outputs, every number linked to Show the math); (b) **what it needs**: provisions matched to its binding constraint (from the gap finder); (c) **bill impact** with ranges; (d) **legislator** from official public records only (allowed fields and "as of" date per §2); (e) **one-page district report download** (PDF, numbers validated against the run per R14).
Usability musts: WCAG AA, keyboard/screen reader, mobile-friendly, fast, shareable links.

---


## 8. PLAN — phases, gated by "done when"
No calendar weeks. Work moves to the next phase as soon as **both** hold: (1) every "done when" criterion of the current phase is met, with evidence (tests, CI, outputs), and (2) Paul has reviewed a plain-English summary of the phase and said go. Phases are sequential; within a phase, work follows the priority order below.
**Fixed dates (external only):** repo goes public ~Dec 8–10 (Paul's call) · submission **Dec 15** (deadline Dec 16, 11:59 PM ET). If time runs short, later phases shrink — never the gates, never Documents or Release.
**Priority when trimming:** core model (4.1–4.6) → investor logic + demand → validation (retrocasts in order: California ADUs → one city case (Minneapolis or Portland) → Houston with the lot-size scenario (reused for Pittsburgh) → Austin → the remaining city → New Hampshire; calibration card) → chamber view + district reports for HB 2186/SB 1346 → gap finder → co-sponsor export → remaining bills → time-lapse → Pittsburgh live tracker → polish.

| # | Phase | Build | Done when |
|---|---|---|---|
| **1** | **Foundation** | Repo from official template; gates on (Rules Gate, CI, CodeQL, Dependabot); Apache-2.0; skeleton; `make` targets; pipeline v0 (BPS, ACS, FHFA HPI, NTD, Fed H.15); baseline v0; assumptions YAML v0; DECISIONS + AI-USE-LOG | Clean-checkout CI green end to end on fixtures, with an empty environment; Rules Gate green; PA baseline with P10/P50/P90; independent review findings resolved |
| **2** | **Core model** | Baseline v1 (rate/cost conditioning, mean reversion, fit-window sensitivity); prototype library + pro formas; investor-logic P_pencil; eligibility tiers (T1–T4); all five benchmark scenarios + PA-reality fees; Monte Carlo with paired draws; sensitivity (tornado, variance shares); demand/jobs layer v1; New Hampshire run | All five scenarios give statewide P10/P50/P90 relative to baseline for PA and NH; economic invariants (§4.6) and napkin checks pass; sensitivity names the top drivers per scenario |
| **3** | **Evidence** | Retrocast harness (pre-reform data only); sibling-evidence method with receipts; multiple counterfactuals + placebo tests; calibration card; mentor review of the method; **named evaluation methods** (synthetic control, Callaway–Sant'Anna DiD, placebo tests; D-060); **cross-validation standard for every imputed estimate** (eligible lots, sibling zoning, fees, demand, uptake): locked ~20% final test set across states (stratified urban/suburban/rural), hide-one-county/group tests on the rest, map of misses, logged before/after errors; **value gap + binding constraint + rehab lens** (cost floor incl. hazard add-ons and approval time vs value ceiling at current rates; per-home gap; binding constraint label: zoning, value gap, demand, infrastructure; net homes = new + vacant returned to use + homes released by older owners); **demographics layer**: (1) population pyramids (state/county/district) from current estimates to 2040 — Census projections and state data center projections where terms allow; (2) homes released by older owners per county per year (ACS householder age × tenure, CDC life tables, observed mover rates), with ranges and a share-that-reaches-market assumption, cross-validated against historical periods where checkable; (3) county balance: household formation vs releases vs new construction (shortage/surplus); (4) mismatch: bedrooms vs household size by owner age; **market-signals layer** (leading indicators for demand): Census ZIP/County Business Patterns establishment counts by detailed industry (coffee/snack bars, limited-service restaurants, grocery, home improvement and building supply, childcare, healthcare; dollar stores as a negative signal), Census business dynamics (openings/closings), USPS active-address counts via HUD if access allows, school enrollment trends; Overture Maps places only if its license is permissive (monthly release diffs for brand openings/closings); chains' SEC filings optional; no scraping of store locators, no paid location data. Backtest with the cross-validation framework and locked test set: keep only signals that add out-of-sample accuracy beyond the baseline for later permits and population growth; licenses and method in DECISIONS | **End-to-end retrocasts** of the full model (pipeline → baseline → scenario → ranges), each run as of the reform date with **pre-reform data only** (input vintages, fitted parameters and tuning rows all dated before the reform), on six reforms: California ADU laws, New Hampshire's 2017 ADU law, Houston lot size, Portland RIP, Austin HOME, Minneapolis 2040 — each with multiple counterfactuals and placebo tests (fake reform dates, untreated places); calibration card published from them; locked test set scored once and published as the accuracy figure, with observed errors by county type setting ranges and confidence labels; every county shows its cost floor, value ceiling, gap and binding constraint; calibration card states how often the 80% ranges contained the actual outcome; method review feedback logged in DECISIONS |
| **3F** | **Model freeze** (milestone) | Reached after Phase 3 closes **and** the market-signals tuning pass is done: model code, parameters and fitted values are tagged and frozen | After the freeze, model changes are bug fixes only (each logged in DECISIONS with before/after outputs); every later phase (4–8) uses outputs from the frozen model; the frozen run IDs are listed in the README |
| **4** | **Legislative layer** | PA House (203) + Senate (50) boundaries and population-weighted crosswalks; bill reader; HB 2186 + SB 1346 encoded clause → parameter with receipts (then HB 2185, parking bill); legislator data from official sources; State Data Availability Ledger; **tiered, place-targeted provisions** keyed to objective published criteria (growth, value-gap, infrastructure-limited, statewide) and joint simulation of packages | District totals sum to the state in every draw; House vs Senate ADU numbers side by side; every bill parameter cites the official text; ledger covers all 50 states + DC |
| **5** | **Experience** | App: landing, guided answer, scenario comparison, show-the-math, assumptions + prototype library; chamber view; district reports; gap finder (with each district's benefit by tier); district map view (§7.13); FRED-style metadata on every series and OWID-style Chart / Table / Sources / Download views with permalinks; R/Stata-clean CSV and Parquet downloads with codebooks (D-060); animated population pyramids, county balance (shortage/surplus) map and bedroom-mismatch view; market-signals panel (signal weights and each signal's effect on each forecast); co-sponsor export; accessibility + performance | A first-time user gets an answer in three clicks with no training; chamber view and all 253 district reports live; district map with constraint/benefit toggles and side panel for every district, legislator fields dated and official-source only; gap finder changes the map; WCAG AA pass; stable on mobile; every on-screen number reaches its source in one click |
| **6** | **Extensions** | In priority order, as time allows: remaining PA bills; scenario stacking + economic events; Connecticut rich-data comparison (county→region crosswalk); 3D time-lapse; Pittsburgh live tracker | Each shipped extension has tests and receipts; anything unfinished is cut cleanly and listed as roadmap |
| **7** | **Documents** | Model & Assumptions Overview (≤ 25 pp); Policy Scenario Comparison (≤ 4 pp); Data Provenance; Disclosures; README; brief generator + number validator (R14); external replication of one result | All deliverable docs complete and within limits (R16); number validator green; every figure tied to one run ID; organizers' templates used |
| **8** | **Release** | Pre-publication checklist (§17); repo public on Paul's go-ahead; security gates verified on the public repo; SBOM export; deck (≤ 30 slides, incl. roadmap); demo video (≤ 5 min, no login); SUBMISSION_CHECKLIST walk-through; submit | All gates green on the public repo; every checklist item ✅ with evidence; submitted by Dec 15 with confirmation saved |

---


## 10. WORKING AGREEMENTS
- Every module has a header comment (what, why, inputs, outputs, method source); Paul can explain it in two sentences.
- `AI-USE-LOG.md` (tool, what it generated, how verified) → Disclosures. `DECISIONS.md` (choice, rationale, alternatives) → Model Overview.
- Parameters only in YAML. No network calls from `/model` or tests. Small commits; CI green before merge. No data, keys, or `.env` committed. License check before every new dependency.
- Receipts rule: any number on screen reaches its source in one click.
- No EaseScore code.

---


## 13. OPEN ITEMS TO VERIFY
Bill texts, sponsors, and status (official site) · PA county data coverage (67 counties) · PA municipal fee sample · uptake rates from siblings · reform-tracker licenses · Open States + PA General Assembly data terms · sentiment/index data terms · TOD frequency threshold for PRT/SEPTA · completion lags · New Hampshire ADU current law (RSA 674:71–73) vs the ADU benchmark — set the substitution share from NH evidence.

## 14. ADDITIONS FROM PLANNING
### 14a. Scenario stacking
Users can combine **multiple bills** and **economic events** in one run. Bills are simulated jointly (not summed) so interactions are captured (e.g., parking repeal makes more ADUs pencil); output includes a decomposition: each bill, each event, and the interaction term. **Economic events** (user-entered or from public announcements/WARN notices): location, jobs, wages, timing → local multiplier (industry-specific ranges, cited) → commuting-shed demand (LODES) → share that becomes new homes vs higher rents, conditional on each place's ability to build. Extension of the jobs layer; build after core scenarios and the chamber view are solid.

### 14b. Product refinements
- **Prototype library** (user-facing, editable, sourced).
- **Scenario versioning** with side-by-side compare (each saved scenario records its exact assumptions + model version).
- **Secondary indicators panel:** fiscal, affordability, transit access — homes stay the headline.
- **Usability acceptance test:** a first-time user gets an answer in three clicks with no training.

### 14c. Brief standard (see private reference BRIEF-STYLE-GUIDE.md)
Documents generated by the tool follow a fixed anatomy (Housing Impact Note in fiscal-note style; Policy Scenario Comparison; Model & Assumptions Overview; one-page District Report), institutional neutral voice, ranges first with the baseline in the same sentence, consistent rounding and units, chart titles that state the takeaway, specific caveats near the number, a "what skeptics argue" section, and a **banned-words check**. Text is assembled from templates + reviewed sentence patterns; **every number comes from one model run ID**; optional AI polish may rephrase but never change a number.

## 15. SAFEGUARDS (lessons from criticized analyses)
- **Number validator:** any number in generated text that doesn't match the run fails the build.
- **Napkin check (CI):** every headline compared with simple arithmetic bounds and the range observed after past reforms; out-of-range results fail until reviewed.
- **Invariance tests:** results must not change with units, aggregation order, or seed.
- **Decisive-assumption panel** in every brief (results across that assumption's plausible range).
- **Version-locked definitions** + public changelog; any change shows old vs new.
- **Multiple counterfactuals + placebo tests** for every retrocast.
- **Feasibility is never presented as production**; headline sentences always carry the range and "relative to current law."
- **External replication** of one result before submission.

## 16. DATA AND LICENSE STATUS
Use the private reference SOURCES-AND-LICENSES.md and DATA-RECON-MISSION.md. Summary: federal data ✅ (public domain); Connecticut CAMA+parcels ✅ CC0 (drop owner fields); Open States ✅ (public domain/CC0); ODbL sources (Microsoft footprints, OSM, Overture) ⚠️ runtime download, aggregate outputs, attribution; state/county portals, GTFS feeds, palegis.us, sentiment and mortgage-rate series ⚠️ read terms; ❌ S&P 500 via FRED, Moody's/ICE spreads, NAHB HMI, National Zoning Atlas and Mercatus atlas files (no permission/license), Tennessee parcels for core, Mapbox, Google tiles, PolicyEngine. GEOS-based tools only in the pipeline, never shipped. CI license checks fail on copyleft/unknown.

## 17. PRE-PUBLICATION CHECKLIST (before the repo goes public)
- [ ] No strategy/business/outreach documents anywhere in history (`git log -p` search for: competitor, funding, outreach, Arnold strategy, pricing)
- [ ] No secrets in history (gitleaks full-history scan)
- [ ] Commit emails: `git log --all --format='%ae%n%ce' | sort -u` shows only the project author address (repo-local `user.email`) plus organizer/bot addresses; ask GitHub Support to purge unreferenced commits left by the Oct 14 email rewrite of PR #1 (old SHAs stay reachable by URL and in the PR timeline)
- [ ] No data files or samples that violate a license; no PII
- [ ] README, LICENSE (Apache-2.0), Disclosures, Data Provenance complete
- [ ] All gates pass on a clean clone
- [ ] CodeQL re-enabled (restore its triggers, `gh workflow enable CodeQL`) and a run passes; decide whether CI goes back to hosted runners and remove the self-hosted runner if so (D-120)
- [ ] Paul's explicit go-ahead

## 18. COPY AND MESSAGING GUIDE (applies to UI text, docs, briefs, CLI output, slides, video)
**Name and positioning:** Glassbox (Glassbox Housing where helpful) — *An open, glass-box model of housing legislation. Every number traceable.* Every number can be opened, checked, changed and rerun.
**Use:** estimate · range · calculation · assumptions you can see and change · sources · traceable · reproducible · tested against real reforms.
**Never use** in user-facing copy (Rules Gate R19 fails the build): "AI-powered", "algorithm", "engine", "black box", "proprietary", "predicts", "guarantees", "magic", "smart" (all word forms). Say *estimate* or *calculation*, not *predict*; *method*, not *algorithm/engine*; *commercial, closed-license*, not *proprietary* (when describing others' data). Third-party names quoted verbatim (a dataset's own title, an agency's name) are listed in `tools/rules/config.yaml` (`copy_allow_phrases`). In technical text only (methods docs, assumptions, data catalog), the standard statistical term "prediction interval" is allowed (`copy_allow_technical_patterns`); UI, CLI output, generated briefs and the Policy Scenario Comparison stay strict.
**Every result ships with:**
1. **Show the math** — one click from the number to the full calculation chain: equation, each input's value, its source and vintage.
2. **Editable assumptions** — every parameter shown with its range and evidence label (sourced / derived / judgment / rule / setting); changing one reruns the estimate.
3. **Reproduce** — run ID, model version (code hash), assumption versions, data versions (source vintages + SHA-256 checksums from provenance), and the exact command, e.g. `make setup && make data && node cli/run.ts --state 42`.
**Tone:** neutral, plain language first, ranges before medians, the baseline in the same sentence ("relative to current law"), limits stated next to the number. Never "will build"; say "likely to be permitted, 80% range …".

## 18a. DESIGN PRINCIPLE (D-136)
One mechanism everywhere, with place-specific inputs; never city- or state-specific code paths (statute scope, sealed filters, hold-outs and documented data gaps excepted). Where local evidence exists, use partial pooling: start from pooled evidence and shift toward local data in proportion to its strength; sparse places borrow from similar places, defined before use.

## 19. WHERE TO RESUME (keep current; technical state only)
- Integration branch `phase3/cross-validation`; push with an explicit refspec (`git push origin <b>:refs/heads/<b>`). Work branches `stageD/<name>` in worktrees `<projects folder>/permit-d-<name>`.
- Freeze-3 is cut: tag `model-freeze-3` (D-280), against the freeze criteria in `docs/TUNING-PROGRAM.md` (items 1 to 11). Decisions D-080..D-303 in `docs/DECISIONS.md`; experiments in `validation/experiments.json`. Changes after the freeze are disclosed fixes or labelled next-version items shown beside freeze-3, never edits to freeze-3 records (D-288, D-292, D-299, D-302).
- Merged: lever 3 and the retune (2026-10-17), and `stageD/litmodel`, `stageD/lever3b` and `stageD/sealrev`.
- Freeze-3 scoring is done: the blind tests were scored once and both failed, running high (Raleigh E-182, Grand Rapids E-183; D-281); the locked test set and the locked ADU set were scored once at model-freeze-3 (D-282); the calibration card is approved (D-285). The known limits are in `docs/MODEL_AND_ASSUMPTIONS.md` (limits 1-70).
- Validation protocol v2 is at version 2.3 (`validation/protocol_v2.json`; D-294 for 2.1, D-297 for 2.2, D-303 for 2.3; earlier versions archived in `validation/protocol_archive/`).
- CI runs on a self-hosted macOS runner (D-120): pull requests, pushes to the integration branch and manual runs only; CodeQL disabled until public. Green on that runner since 2026-10-17 (about 21 minutes per full run; jobs run one after another).
- **No-inspection rule (D-157) lifted for Washington, North Carolina, Michigan and Montana on 2026-10-24 (D-284), after the fresh cases were scored:** `validation/no_inspection.json` lists no masked state and records the lift, and protocol 2.1 emptied `masked_state_fips` (D-294). **Still closed (binding on every session, helper and reviewer):** the Spokane sealed note, the Montana reserve cases, the Raleigh (Wake, Durham) and Grand Rapids (Kent) seals, and the locked set. Do not open these sealed or locked paths or their history; the seal guard is `validation/sealed_county_years.json` (`pipeline/sealed.py`). `tools/no_inspection_scan.py` (in `make test`) still runs and reports the rule lifted while no state is masked.
- Private working notes (not part of the repo): `<projects folder>/permit-private/STATUS.md`.
