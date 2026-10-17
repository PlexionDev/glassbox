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
6. **No re-tuning on these results** until all benchmarks are scored; then any fix goes through the normal experiment process, and the case becomes a tuning case.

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
