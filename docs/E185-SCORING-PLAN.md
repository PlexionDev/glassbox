# E185-SCORING-PLAN.md: how E-185 (the Part A eligible-lot stack) is scored, once, as registered

**Deferred (D-334, Paul, 2026-11-07).** E-185 stays unscored and phase 2 is not started: the hand checks need one independent human reviewer for about 1,020 lot rows (section 5), and none is available; an agent cannot be shown the lots blind, and under the counts-only rule it cannot fetch parcel records. A3 and A4 are INSUFFICIENT EVIDENCE by construction, so E-185 cannot pass. Nothing is unlocked or drawn. Every Part A figure is labelled "next version, not validated (E-185 deferred: no independent reviewer; cannot pass by construction)" (docs/DISCLOSURES.md; docs/MODEL_AND_ASSUMPTIONS.md limit 70). This plan stays as written for a later version.

**Status (2026-11-07, D-330).** Phase 1 only: this plan. Nothing is unlocked or scored. No scoring commit record (`validation/parta/scoring_commit.json`) exists, E-185's `decision` in `validation/experiments.json` is still `pending`, no test-county measured value or parcel id has been read, and no hand-check lot has been drawn. Phase 2 starts only after the plan is reviewed and Paul's three items in section 7 are answered.

**Ruling (D-330, Paul, 2026-11-07, from the win plan), verbatim:** "Score E-185 (eligible-lot stack): Scored once as registered; result reported either way and reflected in the model if it passes." and "Start W1 (gates) and W2 (score E-185) in parallel, and report gate status and the E-185 result before moving on."

**Binding specification read for this plan:** `docs/ACCURACY-PARTA-REGISTRATION.md`; `validation/registrations/e185_registration.json` (SHA-256 57b8e408...); amendments 1, 2 and 3 (`validation/accuracy/e185_amendment_{1,2,3}.json`); `validation/accuracy/e185_split_check.json`; `pipeline/parta/` (reader, handcheck_draw, funnel, proxies, counts, fetch, terms_check); `validation/parta/` (terms_review.json, proxy_fit.json, measured/ for the 3 development counties, next_version/funnel_pa.json); `validation/protocol_v2.json` v2.3 (`eligible_lot_test`); the E-185 entry of `validation/experiments.json`; `pipeline/protocol_v2.py` `eligible_lot_result`; `validation/accuracy/partC_coverage_audit.json` (layer, fields and terms per county); `pipeline/source_access.py`.

---

## 1. What is already settled, and what it means for the result

- **Split (amendment 2):** test 42001 Adams, 42015 Bradford, 42017 Bucks, 42019 Butler, 42041 Cumberland, 42063 Indiana, 42101 Philadelphia, 42121 Venango; development 42009 Bedford, 42053 Forest, 42091 Montgomery.
- **A3 and A4: INSUFFICIENT EVIDENCE by construction** (8 test counties, below the protocol minimum of 10). Their measured values are still computed and reported beside the result.
- **Steps 4, 5 and 8: not available** (no cleared source; `validation/parta/terms_review.json`), so A1 and A2 for those steps are INSUFFICIENT EVIDENCE (amendment 3). The same holds for any measured step with no removed lot at scoring.
- **Combine rule (protocol v2.3):** FAIL if any gating component fails; otherwise INSUFFICIENT EVIDENCE if any gating component lacks evidence; otherwise PASS.
- **So E-185 can end only as FAIL (A1 or A2 fails on a step that has lots) or INSUFFICIENT EVIDENCE.** PASS is not possible (amendment 2, `pass_possible: false`).

## 2. Which steps can have hand-check lots in the test counties

The registration's counts-only rule (D-297, clarification 2) allows count queries and, under amendment 3, the parcel layer's object ids at the scoring commit. No parcel record, geometry or owner field is downloaded. With the layers the Part C audit chose:

| Step | Lot-level rule in measured mode (fixed now, before unlock) | Test counties where it can be applied | A1/A2 at scoring |
|---|---|---|---|
| 1 zoning | Lots outside single-family-only zones (HB 2185 only; the ADU bills use no zoning share) | None without new zoning polygon downloads (only D-045 derived shares are in the repository) | INSUFFICIENT EVIDENCE under the bill recommended in 7.2 (no removed lot) |
| 1 class and tier | The registered step-1 test "hand-check of 20 municipalities' class and tier" | Any (municipal list) | Reported; 20 is below A1's 30-lot minimum, so INSUFFICIENT EVIDENCE whatever the finding |
| 2 | Proxy only (A3, not A1) | n/a | not in A1/A2 |
| 3 | Removed: residential-clause parcel with known lot area below the room rule, 0.115 acre (5,009.4 sq ft), the central setting the funnel uses; width and open area are not applied (W_t, the garage allowance and the separation term have no registered value; rho_fit = 1 as built) | Adams (DEEDED_ACR), Bradford (ACREAGE), Cumberland (DEEDED_AC), Indiana (DEEDED_ACR), Philadelphia (total_area, sq ft), Venango (TotalDeede). Not Bucks (DEED_AREA is text, units not documented) or Butler (lot size only as polygon area in degrees) | Scored if at least 30 lots are removed |
| 4, 5, 8 | none | none | INSUFFICIENT EVIDENCE |
| 6 | Parcels in the detached universe whose use code is not a candidate. In parcel counties the universe is the D-042 residential clause itself, so nothing inside it has a non-candidate code | none | INSUFFICIENT EVIDENCE (no removed lot) |
| 7 | Lots in L6 (after step 3) without public sewer, by the assessor utility field: counted and kept for ADUs, removed for 2-6 units | Indiana (SEWER), Philadelphia (sewer or utility field), only if the layer's metadata documents which code means no public sewer; the code map is fixed from metadata before unlock, never from values | Scored if at least 30 lots are counted |

Parcels with no usable lot area (null or 0) are in neither pool and are counted and reported. Bucks and Butler enter neither the removed nor the kept pool, which is disclosed.

**Kept pool (A2, shared by every step):** residential-clause parcels in the six step-3 counties with lot area of at least 0.115 acre, that is, L8 at lot level for the bill in 7.2. Under an ADU bill a lot that step 7 counted is still kept (L8); on the step 7 sheet it is scored as counted, not as a miss (rule in section 4).

## 3. Sources: guard and terms clearance for every fetch

Read on 2026-11-07 through `pipeline/source_access.check()` (robots, AI-agent rule, Crawl-delay; project User-Agent, no email in any header). Only robots.txt files were requested; no data request was made.

| Fetch | Host | Guard (2026-11-07) | Terms | Use |
|---|---|---|---|---|
| Counts and object ids, Adams, Bradford, Bucks, Butler, Indiana, Venango | mapservices.pasda.psu.edu | Allowed (robots.txt 404: no rules). Python's own CA store fails to verify this host, so the run sets SSL_CERT_FILE to the Homebrew CA bundle with verification on, the precedent D-319 (G) disclosed; this is disclosed again | Part C audit (D-301): Adams, Bradford, Bucks, Indiana, Venango open; Butler disclaimer only; Part C usable (D-302); PASDA's distribution liability clause applies to all of them, as the audit recorded | Steps 3 and 7, kept pool, A3, A4 |
| Counts and object ids, Cumberland | gis.ccpa.net | Allowed | Disclaimer only; usable (D-301, D-305) | Step 3, kept pool, A3, A4, A5 |
| Counts and object ids, Philadelphia | phl.carto.com | Allowed (access_extra basis: OpenDataPhilly, City of Philadelphia licence); registered on the E-185 basis at query time, as counts.py does, because the recorded basis names aggregate counts and E-185 also reads ids | Open | Steps 3 and 7, kept pool, A3, A4, A5 |
| Public-domain aerial imagery for the hand check | imagery.nationalmap.gov, basemap.nationalmap.gov | **Refused: robots.txt HTTP 403** on both. Recorded; not worked around | USGS public domain | No automated imagery. A person reviewing in a browser is outside the project's fetchers (section 5) |
| TIGER county subdivisions (only if step 1 lot pools are needed) | www2.census.gov | Allowed | Public domain | Not needed under 7.2's recommendation |
| Steps 4, 5, 8 and EPA CWNS / water areas | sciencebase.gov, irma(services).nps.gov, hazards.fema.gov, elevation.nationalmap.gov, github.com, ArcGIS Online, conservationeasement.us, amlis.osmre.gov | Refused or unreachable (terms_review.json, D-319) | stays out | Registered consequence: INSUFFICIENT EVIDENCE for steps 4, 5, 8; step 7 uncalibrated |
| PA DEP sewer and Act 537 layers | PASDA (DEP) | not read | not usable / pending | never used |

Every test-county request goes through `pipeline/parta/reader.may_measure()` first, so it is refused until the unlock in step S1.1.

## 4. The ordered procedure (phase 2)

All commits use the project author address (repo-local user.email), end with the co-author line, add an AI-USE-LOG row, and are pushed to `stageA/e185-score` only after `make test` passes. No force push, no rewrite, no --no-verify. Long runs go to the background.

**S0. Locked preparation (no test-county value read; one commit, pushed). This commit is the one the scoring record names.**
1. Link `data/raw` read-only to the integration checkout's (`<projects folder>/permit-cv/data/raw`, as `data/processed` already is) and rebuild `outputs/parta/` with `make parta`. Check that `validation/parta/next_version/funnel_pa.json` regenerates byte for byte (its A4 proxy-mode L8 values were fixed before any measured value). If it does not, stop and report.
2. Fix the step-7 code maps from the Indiana and Philadelphia layer metadata (field descriptions or domains, read as metadata; no value or statistic). Where metadata does not say which code means no public sewer, step 7 is not measured in that county.
3. Add the scoring code with offline tests (fixtures; no network in tests), each refusing to run unless `scoring_unlocked()` holds:
   - `pipeline/parta/pools.py`: builds `validation/parta/handcheck/pools.json` (`pools` {"3": removed ids, "7": counted ids}, `kept` ids, `density_class` per county from the L0 build) with ArcGIS `returnIdsOnly` and Carto id-only selects under the section 2 rules, plus the count of parcels with no usable lot area. Lot id `<geoid>:<object id>` (Philadelphia: the table's objectid column, fixed from the schema before unlock).
   - `pipeline/parta/measured_mode.py`: test-county counts for A3 (HOA flags where an assessor condominium or planned-community code exists; sewer share in Indiana and Philadelphia; rho_fit is not measurable: no W_t), A4 (measured-mode L8 by the section 2 rules) and A5 (2015 or later 2-4 unit or second-dwelling parcels in Cumberland and Philadelphia, the two test layers with year built, and the share the location steps exclude). Written through `reader.write_measured()`.
   - `pipeline/parta/score.py`: reads `draw.json` and the filled sheets, builds the `eligible_lot_result` inputs, writes `validation/accuracy/e185_result.json`, and refuses if a start marker or the result already exists (score once).
   - Scoring rules fixed here, before unlock: a sheet row is "applies", "does not apply" or "cannot tell" (7.3). A1 for step k: checked = removed (or counted) rows with a finding other than "cannot tell"; correct = those found "applies". A2 for step k: checked = kept rows with such a finding; missed = kept rows found "applies" that step k neither removed nor counted. Steps with no draw are passed as checked 0 (INSUFFICIENT EVIDENCE). A3 and A4 rows are passed as computed; the protocol's minimum makes them INSUFFICIENT EVIDENCE.
4. Record the SHA-256 of `handcheck_draw.py` (must equal amendment 3's 5c9b3b8f...), `pools.py`, `measured_mode.py`, `score.py` and `funnel_pa.json` in this plan's appendix (added in this commit). `make test`, commit, push. Call this commit C0.

**S1. Unlock and draw: the first commit of scoring.**
1. Write `validation/parta/scoring_commit.json`: `{"experiment": "E-185", "decision": "D-330", "commit": "<C0, 40 hex>", "code_sha256": {...}}`. Set E-185's `decision` in `validation/experiments.json` to `"scored"` (the reader's UNLOCK_DECISION). Check `scoring_unlocked()` is true.
2. Run `uv run --frozen python -m pipeline.parta.pools` in the background (id queries through the reader).
3. Run `uv run --frozen python -m pipeline.parta.handcheck_draw`; write the printed SHA-256 to `validation/parta/handcheck/draw.sha256`.
4. Commit 1 (first commit of scoring): `draw.json`, `draw.sha256`, `pools.json`, `scoring_commit.json`, the experiments.json unlock. The sheets (`sheet_step3.csv`, `sheet_step7.csv`) and the step-1 municipality sheet stay out of the repository until the reviewer returns them. `make test`, push. No verdict is shown to anyone before this commit.

**S2. Fetch the test-county measured values.** Run `pipeline/parta/measured_mode` in the background. Commit 2: `validation/parta/measured/<8 test geoids>.json` (counts, URL, UTC time, SHA-256 of each answer). Push.

**S3. Hand checks.** The reviewer named in 7.1 gets only the sheets (lot id, county, sources to check, an empty finding column) and the 20-municipality sheet, never `draw.json`, `pools.json`, the measured files or the funnel. The reviewer records one finding per row and no field values, names or addresses, and signs a one-line statement that they did not see the key. Commit 3: the filled sheets and the statement. Push.

**S4. Compute A1 to A5 and S1, combine, write the result.** Run `pipeline/parta/score.py` once: A1 and A2 per step from the key and the sheets; A3 and A4 from the measured files and the fixed proxy ranges; A5 from the measured counts; S1 is the committed `funnel_pa.json` `s1` block (by SHA-256), unchanged. `eligible_lot_result` applies the protocol thresholds and the combine rule. Commit 4: `validation/accuracy/e185_result.json` (components, per-step counts and Wilson bounds, A3/A4 values beside their INSUFFICIENT EVIDENCE status, A5, S1 reference, combined result, draw SHA-256, code SHA-256s, counties and lots left out and why). Push.

**S5. Reflect the result.** E-185's entry gets `result`, `result_file`, its SHA-256 and the date (decision stays "scored"). The funnel (`pipeline/parta/funnel.py` status and labels, regenerated with every number unchanged), the workspace funnel view labels (D-320), the Part A disclosures (Model and Assumptions limit 70, DISCLOSURES, the registration memo's status line) and a DECISIONS row name the result. Unless E-185 passes, which it cannot, every step stays "not validated (E-185: <result>)", the next-version label stays "not validated" with the result named, and no headline eligible-lot count comes from the stack (decision 9). Commit 5, push. The branch is not merged.

## 5. Who does the hand checks

- **The registration does not name the reviewer.** It says "a reviewer blind to the stack's verdict checks each lot against the primary layer, the parcel record and public-domain aerial imagery" (memo §5, A1), that is one reviewer, neither named as a person nor as an agent. Amendment 3 fixes the draw and the sheet, not the reviewer.
- **What the check needs rules out an agent here:**
  1. *The parcel record.* Part A is counts only (D-297, clarification 2): no parcel record is downloaded. An agent can only reach a record by fetching it, which the rule forbids. A person can look a lot up in the county's own public viewer and record only the finding.
  2. *Aerial imagery.* The public-domain imagery hosts refuse the project (robots HTTP 403); an automated reviewer has no cleared imagery source.
  3. *Blindness.* Any agent working in this repository can read `draw.json` and `pools.json`, so it cannot be shown to be blind to the verdict.
- **So the hand check needs a person**, named by Paul, who has not seen the key or the pools. Per the brief, no agent is substituted. Work involved: up to 500 rows for step 3 and up to 500 for step 7 (the same 400 kept lots appear on both sheets, checked against each step's rule), plus 20 municipalities: about 1,020 checks.

## 6. Expected outcomes

- **INSUFFICIENT EVIDENCE** if steps 3 and 7 both pass A1 and A2, or have too few lots: A3 and A4 lack evidence by construction, and steps 1 zoning, 4, 5, 6 and 8 have no lots.
- **FAIL** if step 3 or step 7 fails A1 (precision below 0.85 or Wilson lower bound below 0.75 on at least 30 lots) or A2 (miss rate above 0.05 or Wilson upper bound above 0.10).
- **Not PASS.** Either way the result is reported, the stack stays "not validated" with the result named, and freeze-3 is unchanged.

## 7. For Paul

1. **Reviewer (blocks S3, and so the score).** Name the person who does the hand checks (one reviewer, as registered), someone who has not seen the key. The rest of phase 2 up to S2 can run before then, but S1 should wait for the name so the sheets are not left waiting after the unlock.
2. **Bill that defines the pools.** The registration and amendment 3 do not say which bill's funnel defines "removed" and "kept", and the pinned draw code takes one set of pools. Recommended: **HB 2186** (ADU). Step 3's and step 7's lot rules are the same for all three bills, amendment 3 names "step 7 counted lots for ADUs", and HB 2186 needs no zoning polygons. Alternative: HB 2185 (duplex), which adds step 1 zoning and tier removals but needs zoning polygons for Adams, Bucks and Philadelphia that are not in the approved download list.
3. **"Cannot tell" rows.** The registration does not say how a row the reviewer cannot decide is scored. Recommended: left out of the denominator and reported. Alternative: counted against the stack (wrong for A1, missed for A2).

## Appendix: SHA-256 of the scoring code and inputs

Filled in at S0, before the unlock.
