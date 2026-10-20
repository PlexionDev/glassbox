# Literature benchmarks — landmark studies, and blind tests of Glassbox against them
Purpose: compare Glassbox with the most cited, best-funded research on the questions it answers. For each study: what it asked, data, method, findings, limits, and what test Glassbox can run. Then a protocol for running those tests **blind** so the results mean something.

**Honest framing:** these are *literature benchmarks*, not truly sealed tests. We (and the model's designers) already know most of these papers' conclusions, and some cases (Minneapolis, Austin, Houston) are already tuning cases. The protocol below limits that bias as far as possible; the calibration card must label these results accordingly.

---

## Part 1 — Study dossiers

### S1. Greenaway-McGrevy & Phillips (2023), "The Impact of Upzoning on Housing Construction in Auckland," *Journal of Urban Economics* 136
- **Question:** did Auckland's 2016 upzoning (about three-quarters of residential land) increase construction?
- **Data / method:** council building permits 2010–2021 by zone, attached vs detached; quasi-experimental comparison of upzoned vs non-upzoned areas, explicitly allowing for construction shifting from control to treated areas ("displacement").
- **Finding:** strong evidence upzoning stimulated construction; effects stay significant even under implausibly large displacement. Construction later reached a record 12 consented dwellings per 1,000 residents (2022).
- **Limits:** short-run; one city; New Zealand market and institutions.
- **Glassbox test:** **not runnable** (no NZ data). Use as an evidence-base input (W1) for large-scale upzoning response and for the displacement adjustment, and as a qualitative check: does Glassbox's upzoning logic produce a clear positive effect in strong-demand US metros?

### S2. Freemark (2020), "Upzoning Chicago," *Urban Affairs Review*
- **Question:** did Chicago's transit-oriented upzoning increase construction and change land values?
- **Finding (as cited by S1):** transit-oriented upzoning in Chicago **failed to encourage construction** in the short run (it raised land/property values instead).
- **Limits:** short window; specific parcels near stations.
- **Glassbox test (runnable, T2):** run the TOD scenario for Chicago as of the ordinance date, for the same parcels/area and window, and compare with the null short-run construction result. **This is the most valuable test here: it checks whether Glassbox can anticipate a reform that *didn't* work.** Verify the exact ordinance, dates and study window from the paper before pre-registering.

### S3. Asquith, Mast & Reed (2023), "Local Effects of Large New Apartment Buildings in Low-Income Areas," *Review of Economics and Statistics* 105(2)
- **Question:** do new market-rate apartment buildings raise or lower nearby rents?
- **Data / method:** 1,483 buildings with 50+ units completed in the 2010s across 11 cities; address-level rents and migration histories; comparing units slightly nearer vs farther, or near sites developed later.
- **Finding:** new buildings **lower nearby rents by about 5–7%** relative to trend and increase in-migration from low-income areas; the supply effect outweighs any amenity effect.
- **Limits:** large buildings in strong-market cities; may not generalize to other housing types or weak markets.
- **Glassbox test:** **depends on W6** (no rent module yet). Becomes the main calibration target for the price/rent module: Glassbox's implied local rent effect of large new buildings should fall within this range.

### S4. Mast (2023), moving-chains research, *Journal of Urban Economics* (Insight)
- **Question:** when a new high-end home is filled, who moves into the homes vacated down the chain?
- **Finding:** chains reach lower-income neighborhoods in a few steps (new supply frees up cheaper housing city-wide).
- **Glassbox test:** not modeled (filtering). Disclose as a limit; candidate post-freeze module. Use in the limits text to answer "who benefits?".

### S5. Pew Charitable Trusts (2026), "Austin's Surge of New Housing Construction Drove Down Rents" (Clifford, Rodnyansky, Su)
- **Question:** what happened to Austin's supply and rents after a decade of reforms (2015 onward)?
- **Findings:** 120,000 units added 2015–2024 (+30% vs 9% nationally); median rent fell from $1,546 (Dec 2021) to $1,296 (Jan 2026) while population grew; 2,850 ADUs permitted 2015–2024, nearly four times the 2010–2014 rate; reforms paired with a $250M housing bond.
- **Limits:** descriptive, not a causal design; multiple reforms bundled; demand shifts (tech cycle, rates) overlap.
- **Glassbox test (runnable, T3, already a Stage C tuning case):** Austin HOME retrocast plus a comparison of Glassbox's ADU forecast with the 2,850-ADU / ~4× outcome; rents once W6 exists. Label as tuning.

### S6. Minneapolis 2040 evaluations (Pew and others)
- **Glassbox status:** already scored (D-075ff): inside range, median 1.4× high; components matched synthetic control and difference-in-differences closely. Add published evaluations here as external comparisons (W3).

### S7. Houston minimum-lot-size reforms (1998, 2013) — published studies (academic follow-ups; sources on the restricted list are not used)
- **Finding (broadly):** the reforms enabled a large wave of small-lot townhouse construction.
- **Glassbox test (runnable, T5, planned tuning case):** the 2013 expansion with the new lot-size lever. Cite published findings from permitted sources; use City of Houston permit data as the primary outcome.

### S8. California ADU reforms — UC San Diego (Arnold Ventures–funded, in progress) and Terner Center work
- **Question:** did easing ADU permit requirements increase construction?
- **Glassbox status:** California 2017 retrocast scored (inside range; Los Angeles miss explained mostly by garage conversions).
- **Glassbox test:** when the UC San Diego study publishes, compare its causal estimate with Glassbox's increment for the same counties and years. Register the comparison now so it's pre-committed.

### S9. Saiz (2010), "The Geographic Determinants of Housing Supply," *Quarterly Journal of Economics*
- **Finding:** supply elasticities by metro, driven by geography (water, slopes) and regulation.
- **Glassbox test (runnable, consistency, T9):** compute Glassbox's implied supply responsiveness by metro and check its rank correlation with Saiz's elasticities. A low correlation would flag a structural problem.

### S10. Glaeser & Gyourko (2018), "The Economic Implications of Housing Supply," *Journal of Economic Perspectives* (and earlier price-to-cost work)
- **Finding:** where prices sit far above construction cost, regulation is binding; where prices sit near or below cost, it isn't.
- **Glassbox test (runnable, consistency, T10):** compare Glassbox's binding-constraint labels and value gaps by metro with published price-to-cost ratios. Zoning-bound places should line up with high price-to-cost ratios; value-gap places with ratios near or below 1.

---

## Part 2 — Blind benchmark protocol (to limit our own bias)
1. **Separate the roles.** A *literature agent* reads each paper and writes a sealed "comparison spec": place, reform, dates, outcome measure, study window, and the paper's estimate. The estimate goes into a sealed file the *model agent* can't read.
2. **The model agent sees only the spec without the answer:** place, reform, dates, outcome, window. It builds the matching Glassbox scenario (as-of the reform date, real-time vintages), runs it, and **commits and timestamps the forecast** (OpenTimestamps + email, as with retrocasts).
3. **Only then unseal** the paper's estimate and score: same direction? Within the paper's confidence interval? Ratio of Glassbox's central estimate to the paper's?
4. **Label every result honestly:** "literature benchmark; designers knew the published conclusion" on the calibration card. Mark which cases were also tuning cases.
5. **Record mismatches in method** (e.g., the paper measures completions, Glassbox permits; the paper's area is parcels near stations, Glassbox's is a city). Don't force a match; explain the gap.
6. **No re-tuning on these results** until all benchmarks are scored; then any fix goes through the normal experiment process, and the case becomes a tuning case. *(Hold lifted on 2026-10-17 for T2, T3, T5 and T9, Paul's ruling, D-115 amendment; S8 stays pre-registered and is scored on publication, with no re-tuning before.)*

## Part 3 — Runnable now vs later
| Test | Study | Runnable now? |
|---|---|---|
| T2 | Freemark, Chicago TOD (null result) | **Yes — top priority** |
| T9 | Saiz elasticities (consistency) | **Yes** |
| T10 | Glaeser–Gyourko price-to-cost (consistency) | **Yes** (if published ratios can be cited) |
| T3 | Pew Austin | Yes (tuning case; supply now, rents after W6) |
| T5 | Houston lot size | Yes (with lot-size lever) |
| S3 | Asquith–Mast–Reed rents | After W6 |
| S8 | UC San Diego ADU study | When published (pre-register comparison now) |
| S1, S4 | Auckland, moving chains | Evidence base / limits only |

## Part 4 — Results (scored 2026-10-17)
Every result here is a **literature benchmark; designers knew the published conclusion**. T3 and T5 are also tuning cases. No re-tuning on any benchmark until all of them are scored (Part 2.6). The forecasts were committed, tagged and Bitcoin-timestamped before unsealing; Paul's pre-unsealing decisions were committed and pushed first (D-115 amendment, commit 0a35360). Details are in `validation/litbench/<test>/score.json`; the calibration card lists them under `literature_benchmarks`.

| Test | Paper | Glassbox (median, 80% range) | Result |
|---|---|---|---|
| T2 Chicago TOD — the transit-upzoning scenario's first test | 0.33 units per district-quarter, 95% interval −13.0 to 13.7 (no detectable effect) | 0.102 (0.015–0.246) per district-quarter, /16 districts; sensitivity /32: 0.051 (0.008–0.123) | Consistent with the null; weak test |
| T5 Houston lot size — tuning case (informed E-093) | 182 townhouse units beyond the Inner Loop, 2007–2020 completions; no interval | 2,905 (1,087–6,620) homes on split lots, 2014–2020 permits | Miss: about 16× too high (scored); in-sample after E-093: 661 (260–1,398), 3.6×; after E-095 (consistent basis): 1,647 (912–2,727), 9.0×; after E-099 (partial pooling, calibrated through local evidence): 98 (53–166), 0.54× (0.84× like-for-like) |
| T3 Austin ADUs (tuning) | 2,850 ADU permits 2015–2024; rate nearly 4× the 2010–2014 rate; no interval | 3,438 (1,102–9,541); rate ratio 5.64 (1.81–15.64) | Consistent: inside the range, 1.2× |
| T9 Saiz elasticities — uninformative by construction | per-metro elasticities, 0.60–5.45 | R_m 0.046–0.055 across 93 metros | Spearman 0.12, 90% interval −0.05 to 0.28: FLAG under the rule, but uninformative: the model's supply response is nearly the same in every metro, so the flag says little about the published elasticities |

**T2.** The paper finds no detectable change in new homes permitted on land upzoned in 2013, compared with land upzoned in 2015. Glassbox's increment is small and positive. Its median and its whole 80% range sit inside the paper's 95% interval, on both the /16 and the /32 count, so it matches the "no detectable effect" rule; no ratio is scored because the paper's interval contains zero. This is a weak test: the paper's interval is about 130 times Glassbox's median, so it cannot tell a small positive effect from zero. Gaps in method: the paper compares with parcels treated two years later, Glassbox with its own no-reform baseline; parcels by zoning district against tract disks; city permit notes against a county model; Glassbox's increment falls entirely in 2015. The spec's Q of 8.46 was a slip; 8.137 (743 days) was kept before unsealing.

**T5 (tuning).** The paper counts 182 townhouse units built beyond the Inner Loop from 2007 to 2020 on lots split from homes. Glassbox's lot-size scenario gives 2,905 homes on split lots for 2014–2020, about 16 times as many; its lowest reported variant (net of demolitions and of homes built anyway) is still about 8 times as many, and every p10 is above the paper's count. The longer paper window makes the gap larger, not smaller. The paper counts completions and misses subdivisions before 2005, and it leaves out small-lot homes on vacant land; these may explain part of the gap but not a factor of 16 on their own. The same run fitted Houston's total single-family permits (D-098), so this is a miss on the mechanism, not on the total. Reported as a miss; any change waits until every benchmark is scored and then goes through the normal experiment process.

**T5 note (2026-10-17, after the hold was lifted; E-093, D-129).** T5 is now a **tuning case (informed E-093)**: its paper set the lot-split mechanism's general split rate (1.35 homes per 1,000 unprotected single-family parcels a year citywide, 2007–2020; minimum the beyond-Loop rate, maximum the 2015 peak) and homes per split (3.85). The diagnosis, written before the change, put the whole gap in the split rate: the old rate had been set from total 1-unit permits and so counted small-lot homes on vacant and commercial land as splits; eligible lots matched, and the counting differences widened the gap. In-sample, the scenario now gives 661 (80% range 260–1,398) gross homes on split lots, 3.6 times the paper's count (net of demolitions and of homes built anyway: 378, 147–808, which contains 182). The rest of the gap is measured but not closed: Houston's periphery split at about a seventh of the citywide figure, which a land-value factor (deferred) would capture. The fix passed a pre-registered out-of-sample check on California SB 9's first-year lot splits. The scored forecast and score.json are unchanged; T5 can no longer count as an out-of-sample test of this mechanism.

**T5 follow-up (E-095, D-131).** E-093's rate divided by every unprotected parcel over all 14 years. Restated on the lots the model actually applies it to (deed-restricted parcels removed, each area counted only while eligible), the rate is 3.11 (range 1.75–3.85, from citywide years only; T5's count is no longer used). In-sample, T5 rises to 1,647 (80% range 912–2,727), about 9 times the paper's count. That is the expected cost of a consistent unit and is not offset; the miss is Houston's land-value gradient (its periphery split at about a fifteenth to a twentieth of the citywide mean), which the model does not yet carry. The SB 9 out-of-sample check still passes.

**T5 and partial pooling (E-099, D-135).** T5 is now a **tuning case, calibrated E-099**: its like-for-like count is the local evidence of the Houston beyond-Loop place in a partially pooled estimate of split rates (Houston's two areas and 13 SB 9 cities, by home-value band). With that weight the scenario gives 98 (80% range 53–166) against the like-for-like 116, so T5 no longer tests the mechanism. The SB 9 first-year gate (each city held out of its own estimate) passes its no-overshoot rule with a median 2.5 times the observed applications; it tests only the higher-value prior and is close to in-sample in aggregate, so it does not support the lower-value rates Pennsylvania and New Hampshire borrow (D-135).

**T9.** The rank correlation between Glassbox's response to a demand shock and Saiz's supply elasticities is 0.12, with a 90% interval from −0.05 to 0.28. Under the spec's rule that is a FLAG. It says nothing about structure, though: in the current model the shock works through one multiplier shared by every county, so metro responses barely differ (0.046–0.055). A better check for later would use an outcome Glassbox does not take as an input, such as observed permit growth after price shocks by metro.

**T3 (tuning).** Pew counts 2,850 ADU permits in Austin from 2015 to 2024, nearly four times the 2010–2014 rate. Glassbox's forecast of 3,438 (80% range 1,102–9,541) is 1.2 times that, and Pew's count falls inside the range. Its rate ratio, 5.64 (1.81–15.64), is above 1 like Pew's and contains it; the 9-year version (6.26) is a note only, as fixed before unsealing. This is a tuning case with full exposure and a wide range, so the check is easy to pass. Gaps in method: Glassbox has no ADUs in 2015 and leaves out the 2023–2024 HOME phases (both bias it low against Pew), while it counts a reform increment and Pew counts every ADU permit.

**Still to score:** S8 (UC San Diego ADU study) waits for publication; its comparison stays pre-registered, with no re-tuning on it before it is scored. Every benchmark that can be scored now is scored.
