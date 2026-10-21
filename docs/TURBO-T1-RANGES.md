# TURBO-T1-RANGES.md: proposed ranges for P2 (code-step costs) and P4 (required return over the Treasury)

**Status (2026-10-20): Paul approved these ranges as proposed, as a reviewer's sign-off on judgment ranges, not as expert confirmation of the figures.** They remain proposed ranges with the evidence grades below; items graded judgment stay judgment. **Disclosure:** the 2–4 and 5–19 unit required returns are derived from the 20+ unit study (Duca and Ling), not from any study of small multifamily returns.

Originally: **these are proposed ranges for Paul's review, not Paul's numbers.** Paul asked (2026-10-20) that P2 and P4 be researched from published sources, that ranges be proposed, and that anything unsourced be labeled judgment, so that he reviews ranges rather than supplying them from experience. Nothing here is adopted until Paul approves it.

- Every source was read on 2026-10-20 through the project's source guard (terms basis plus robots.txt). The sources record is `validation/turbo/t1_ranges_sources.json`.
- A web search was used only to find addresses. No figure or quote comes from search-result text.
- Restricted sources (NAHB, CoStar, S&P, Moody's, ICE, CoreLogic, Zonda, John Burns, Mercatus-hosted files, FRED, Freddie Mac PMMS) were not fetched. Brokerage cap-rate figures seen in search results (CBRE, Northmarq, First American, Arbor) were not read and are not used, in line with the K9 rule that brokerage research is context only.
- **Evidence grades:** *sourced* means the figure is in the source. *Derived* means our arithmetic on sourced figures, shown in the Notes. *Judgment* means no source gives the figure.
- **Dollar basis:** older figures are moved to 2025 dollars with a factor taken from two sources. The Census constant-quality index of new single-family houses under construction gives 2005 = 100.0, 2008 = 103.3 and 2013 = 104.8. The repository's 2013→2025 factor is 1.49 (BLS materials and wages; `assumptions/value_gap.yaml:vg_rehab_cost_per_home`). That gives 2008→2025 = 1.015 × 1.49 = 1.51 and 2005→2025 = 1.048 × 1.49 = 1.56. These factors are *derived*. The splice of two different indices is a weakness.
- **Per-home conversions of percentages** use the repository's small-multifamily hard cost of $231,000 per home (Portland 2024, `assumptions/scenarios.yaml:mm_hard_cost_per_unit_portland`). This is an illustration only. In the model each step applies to the county's own hard cost.

---

## P2. Code-step costs

Each step is a hard-cost add per dwelling unit, or a share of hard cost, as stated. To avoid counting anything twice, the IRC→IBC step **excludes** the sprinkler, accessibility, elevator and stair steps, which are listed separately.

| Parameter | Proposed range (min – centre – max, units) | Evidence grade | Sources (short cite) | Notes |
|---|---|---|---|---|
| **P2.1 IRC → IBC step at 3+ units (non-townhouse), not counting sprinklers, accessibility, elevator or stairs** | 2% – 5% – 10% of hard cost per unit (about $4,600 – $11,600 – $23,100 per unit at $231,000) | **judgment** (direction sourced) | WA SBCC 2026 (direction only); Oklahoma UBCC 2024 (listed cost items only) | No public study putting a number on the IRC-to-IBC step was found and read. Washington's Building Code Council says moving a multiplex from the IBC to the IRC "reduces the overall cost-per-square-foot", but it gives no figure. The residual covers fire-rated separations, the commercial energy code, architect and structural design fees, and commercial-grade utility service. Townhouses of up to three stories stay under the IRC (T0 §3). |
| **P2.2a NFPA 13D sprinklers (one- and two-family), only where locally required** | $1,300 – $4,500 – $11,000 per home (2025 $) | **derived** | FPRF 2008 (Newport Partners), City of Lawrence KS copy; NIST IR 7451 (2007); Census price index | FPRF 2008: mean $1.61 per sprinklered sq ft (range $0.38–$3.66), or $2,386–$16,061 per house. That is $2.43 per sq ft in 2025 $ (×1.51). NIST: $829 (ranch) to $2,075 (colonial) in 2005 $, or $1,300–$3,240 in 2025 $ (×1.56). Centre: about 1,850 sq ft × $2.43 ≈ $4,500. Max: 2,000 sq ft × $5.53 ≈ $11,000. Pew testimony says 48 states have fully or partially removed sprinkler mandates for one- and two-family homes. **Default: zero for single-family and duplex**, and this step is used only where a local mandate applies. |
| **P2.2b NFPA 13R sprinklers (low-rise multifamily, 3+ units)** | $3,000 – $6,000 – $12,000 per unit (2025 $), falling per unit as the building gets larger | **judgment** (anchored on the derived 13D figure) | Pew testimony to the Maine Legislature 2025 (rule applies at 3 units); Oklahoma UBCC 2024 (cost items); FPRF 2008 (13D anchor) | No 13R cost study was found and read. Floor: a 1,000 sq ft unit at the 13D rate is about $2,430. 13R adds fixed building-level items: a fire service tap, backflow protection, a riser, and "the continuous remote monitoring and annual inspections" (Oklahoma). The centre is about 2.5× the 13D floor. Yearly monitoring and inspection cost is a separate judgment input to operating cost, not part of this hard-cost step. The Oklahoma committee packet with a fourplex 13R life-cycle figure could not be retrieved (HTTP 404). |
| **P2.3 Fair Housing Act accessibility, covered multifamily (4+ units: ground-floor units without an elevator, all units with one)** | 0.25% – 0.5% – 1.5% of hard cost per covered unit (about $600 – $1,150 – $3,500 per covered unit at $231,000) | **sourced** centre; **judgment** ends | HUD news release 01-104 (2001), citing a HUD-commissioned study | HUD: costs "rise by only about one-half of one percent" when builders comply during construction. The ends are judgment. HUD's 1993 *Cost of Accessible Housing* report (Steven Winter Associates), which reports higher costs on steeply sloping sites, could not be read: the guard refused docs.huduser.gov because its robots.txt was unreadable (HTTP 403). The coverage rule itself is from 24 CFR 100.201 (T0). |
| **P2.4 Elevator, small (4–6 story) building** | $3,750 – $7,500 – $15,000 per unit installed, plus about $190 – $375 per unit per year to run (20–40 units per elevator) | **derived** minimum ($150,000 ÷ 40 units); centre and maximum **judgment**; operating cost sourced | CBNA *Elevators* (2024; report text on centerforbuilding.org) | CBNA: North American mid-rise installations "start at around $150,000 in even low-cost areas", at least three times the cost in Western Europe. Arithmetic: $150,000 ÷ 40 units = $3,750 (min). About $200,000 ÷ 27 ≈ $7,500 (centre, judgment). $300,000 ÷ 20 = $15,000 (max, judgment). Operating cost: NYC affordable-housing underwriting of "$7,500 per device" a year, ÷ 20–40 units. The shaft's space cost ($69,000 in the CBNA example at $150 per buildable sq ft of land) depends on land price and enters through the land term, not here. |
| **P2.5 Second stair (two exits) where single-stair is not allowed, 4–6 story building on a small lot** | 6% – 9.5% – 13% of hard cost (about $7,500 – $16,250 per unit in Pew's 24-unit example) | **sourced** range; **derived** per-unit figures | Pew/CBNA single-stair report summary (2025); Pew presentation at Harvard JCHS (Oct 2025); CBNA homepage (Pew report summary item); CBNA on the 2027 IBC | Pew: single-stair 4–6 story buildings "cost 6% to 13% less to construct". Pew's example is a 6-story building with 4 units per story at $250 per sq ft, saving $180,000–$390,000. Divided by 24 units, that is $7,500–$16,250 per unit (derived). CBNA: a second stair costs "roughly $200,000". The repository's single-stair lever already uses 0.06–0.13 (`assumptions/levers/single_stair.yaml:ss_cost_saving_share`), so T1 must reuse that parameter, not add a second one. **Rule change:** CBNA reports that the 2027 IBC raises the single-exit height limit to four stories. Under each state's adopted code edition, the step applies above 3 stories (current IBC) or above 4 stories (2027 IBC), unless state law allows more. |

**Applicability by product (for T1 wiring, judgment on the mapping):**
- Single-family and duplex: P2.2a only where locally mandated.
- 3 units: P2.1 and P2.2b.
- 4 units: P2.1, P2.2b, and P2.3 on ground-floor units.
- 5–19 and 20+: P2.1 and P2.2b, plus P2.3 (all units if there is an elevator), and P2.4 and P2.5 only for 4+ story forms.
- Taller and larger buildings (NFPA 13, Type I/IV construction) are outside these ranges.

---

## P4. Required return over the 10-year Treasury, by product

**What the premium must contain (T0 §4 and §6).** p_j covers market and construction risk, exit liquidity (thin comparable sales, appraisal gaps, a small buyer pool), and builder effort and management burden. It **excludes** approval risk (time and denial, priced as cost) and financing (loan rate and terms, priced as cost). It is compared with:
- for rentals, R = stabilised NOI ÷ total development cost (yield on cost);
- for sale, the annualised profit on total cost (T0 §0).

**How each cited figure maps onto that definition:**
- **Duca and Ling (Dallas Fed WP 1504):** the required *unlevered IRR* on stabilised institutional apartments minus the 10-year Treasury, 5.0 points (1996–2014 mean).
  - It is unlevered, so it excludes financing, as p does.
  - It is for stabilised assets, so it excludes construction, lease-up and approval risk.
  - It includes the exit liquidity of institutional-grade assets only.
  - It is an IRR, so it includes expected rent growth. The model's rental R (yield on cost) does not. On a yield basis, the matching hurdle is roughly (IRR premium − expected NOI growth) + a development spread.
- **Glaeser and Gyourko (NBER w23833):** a portfolio of homebuilders earns 9–11% a year gross profit on land and construction cost, across the cycle.
  - This is a realised, per-year return on cost: the same basis as the model's for-sale R.
  - It is gross of the builders' operating costs ("roughly 35-40 percent" of gross margin).
  - The source does not say whether it is before or after interest, and it includes realised approval outcomes.
  - Subtracting the Treasury gives a premium.
- **Jordà et al. (K9):** a realised long-run housing return over bonds, 3.24 points. It is realised, not required, and it covers all housing risks. Reference only.
- **Federal Reserve Board, Financial Stability Reports (Oct 2023, Nov 2024):** cap rates "have not increased as much as real Treasury yields" (2023). The cap-rate measure "remained below its historical average" (2024). This is direction only, with no numeric spread in the text. It means spreads at a 2026 calibration date T_0 are likely narrower than long-run averages, so the lower half of each range is relevant at T_0.

**10-year Treasury levels used in the arithmetic.** These are annual means from the repository's Treasury par-yield files (`data/sample/treasury_daily_yields`, U.S. Treasury, public domain): 2000–2016 mean 3.6%; 1996–2014 is not fully covered (files start in 2000); 2025 mean 4.3%.

| Parameter | Proposed range (min – centre – max, points over the 10-year Treasury) | Evidence grade | Sources (short cite) | Notes |
|---|---|---|---|---|
| **p, single-family for sale** | 2.0 – 4.5 – 7.0 | **judgment**, bracketed by derived bounds (1.8 net and 7.4 gross, rounded outward to 2.0 and 7.0); centre judgment | Glaeser & Gyourko 2017 (NBER w23833); Treasury files | Gross basis: 9–11% − 3.6% = 5.4–7.4. Net of operations (0.60–0.65 × 9–11% = 5.4–7.2%, minus 3.6%): 1.8–3.6. Which basis fits depends on whether the model's total cost already includes builder overhead (soft costs). If it does, use the lower half. The centre is near the midpoint of 1.8–7.4. Exit is easiest for this product (deepest buyer pool), but market-price risk during the build is borne in full. |
| **p, 2–4 units** | 3.0 – 4.75 – 7.0 | **judgment** (anchored on the 20+ figure) | Duca & Ling (anchor); Brookings (small-property market, direction) | The 20+ centre plus about 0.75 point for a thin investor buyer pool, appraisal gaps and owner-manager effort. Residential (1–4) financing is a cost, not part of this figure. Owner-occupant and small-investor buyers keep exit easier than for 5–19. |
| **p, 5–19 units** | 3.0 – 5.25 – 7.5 | **judgment** (anchored on the 20+ figure) | Duca & Ling (anchor); Brookings 2001 (direction) | The 20+ centre plus about 1.25 points. Brookings describes 5–20-unit properties as 77% individually owned and financed mostly with short, adjustable, recourse loans: too large for home buyers, too small for institutions. That points to the thinnest exit market (the financing terms themselves are a cost). No public cap-rate series by property size was read. |
| **p, 20+ units** | 2.5 – 4.0 – 5.5 | **judgment, anchored on a sourced figure** (Duca & Ling's 5.0; the growth and spread adjustments and the lowered minimum are judgment) | Duca & Ling 2015/2020 (Dallas Fed WP 1504); Fed FSR 2023, 2024 (direction); DC BZA case 21451 exhibit (context only) | 5.0 (IRR premium) − 2.0 to 3.0 (expected nominal NOI growth, judgment) = 2.0–3.0 cap-rate spread. Add 1.0–2.0 development spread (judgment; a 2026 consultant filing in a DC zoning case says "typically 100–200 basis points", context only because it relies on brokerage data). Result: 3.0–5.0. The min is lowered to 2.5 because the Fed reports spreads below historical norms near T_0. |

**Comparison with existing references.**
- K9 holds 3.24–5.0 with all risks included. The repository's current small-builder premium is 3.0–4.0.
- The proposed centres (4.0–5.25) sit at or above the K9 midpoint (4.12) even though they exclude approval and financing.
- The reason is that p here also carries construction risk, exit liquidity for small products, and builder effort, which neither K9 figure covers.
- If Paul judges that the model's costs already carry part of this (for example builder overhead in soft costs), the lower halves apply.

**Pass-through k** (decided, T0 §4) is not reopened here.

---

## Sources and quotes

All read 2026-10-20 through the guard. Quotes are under 15 words.

1. **Duca, J.V. and Ling, D.C.**, Dallas Fed Working Paper 1504 (2015), https://www.dallasfed.org/-/media/documents/research/papers/2015/wp1504.pdf. "average 5.0 percent for apartments and 5.4 percent for regional malls". *Sourced.*
2. **Glaeser, E. and Gyourko, J.**, NBER Working Paper 23833 (2017), https://www.nber.org/papers/w23833.pdf. "range from 9-11 percent per annum across the cycle". *Sourced* (the premium is derived).
3. **Board of Governors of the Federal Reserve System**, Financial Stability Report, October 2023, https://www.federalreserve.gov/publications/files/financial-stability-report-20231020.pdf. "have not increased as much as real Treasury yields". *Sourced* (direction only).
4. **Board of Governors of the Federal Reserve System**, Financial Stability Report, November 2024, https://www.federalreserve.gov/publications/files/financial-stability-report-20241122.pdf. "remained below its historical average". *Sourced* (direction only).
5. **Federal Reserve Bank of Boston**, speech figures (Aug 2016), https://www.bostonfed.org/-/media/Documents/Speeches/PDF/083116figuresandcomments.pdf. "cap rates are hitting historic lows". Chart only (its data are from Real Capital Analytics); no numbers taken. *Context.*
6. **Brookings Institution**, "Why do small multifamily properties bedevil us?", https://www.brookings.edu/articles/why-do-small-multifamily-properties-bedevil-us. "financed predominantly with adjustable rate mortgages". *Sourced* (direction only).
7. **D.C. Office of Zoning**, BZA case 21451, Exhibit 33 (consultant feasibility study, May 2026), https://app.dcoz.dc.gov/Exhibits/2010/BZA/21451/Exhibit33.pdf. "a healthy spread is typically 100–200 basis points". *Context only* (relies on brokerage data).
8. **U.S. Department of the Treasury**, daily par yield curve files 2000–2026 (repository copy, `data/sample/treasury_daily_yields`; pipeline/sources.yaml:treasury_daily_yields). Data, no quote. *Sourced* (the means are derived).
9. **The Pew Charitable Trusts with CBNA**, single-stair report summary (2025), https://www.pewtrusts.org/-/media/assets/2025/05/single-stair_report_summary.pdf. "cost 6% to 13% less to construct than similar dual-stairway buildings". *Sourced.*
10. **The Pew Charitable Trusts (S. Rodnyansky)**, presentation at Harvard JCHS, Oct 3 2025, https://www.jchs.harvard.edu/sites/default/files/media-files/2025-10/Rodnyansky%20-%20Fire%20Safety%20By%20Building%20Type%20and%20Single%20Stair%20-%20Oct%203%202025.pdf. "Cost savings: $180,000 - $390,000". *Sourced* (per-unit figures derived).
11. **Center for Building in North America**, homepage with the *Elevators* report text and the Pew report summary item, https://www.centerforbuilding.org/. "these installations start at around $150,000 in even low-cost areas". Also: "operating and maintenance expenses of $7,500 per device"; and a second stair "costs roughly $200,000 to construct". *Sourced.*
12. **Center for Building in North America**, "2027 IBC single-exit height limit to be raised to four stories" (June 19, 2026), https://www.centerforbuilding.org/article/2027-ibc-single-exit-height-limit-to-be-raised-to-four-stories. Quote: the title. *Sourced* (a secondary report of an ICC vote; the ICC text was not read).
13. **Fire Protection Research Foundation / Newport Partners**, *Home Fire Sprinkler Cost Assessment* (2008), City of Lawrence KS agenda copy, https://assets.lawrenceks.org/agendas/cc/2008/10-28-08h/cm_report_home_fire_sprinkler_cost_report.pdf. "the average cost being $1.61 per sprinklered SF". *Sourced.*
14. **NIST (Butry, Brown, Fuller)**, NIST IR 7451 (2007), https://nvlpubs.nist.gov/nistpubs/Legacy/IR/nistir7451.pdf. "$2075 for the colonial, $1895 for the townhouse, and $829 for the ranch". *Sourced.*
15. **The Pew Charitable Trusts (L. Liang)**, testimony to the Maine Legislature (2025), https://legislature.maine.gov/testimony/resources/HED20250425Liang133900029507464063.pdf. "sprinklers even in small new multifamily developments with as few as three units". Also: "48 states have fully or partially removed sprinkler requirements". *Sourced.*
16. **Oklahoma Uniform Building Code Commission**, code committee presentation (2024), https://oklahoma.gov/content/dam/ok/en/oubcc/documents/afcdtc2024/AHCDTC%20Presentation%20final.pdf. "the continuous remote monitoring and annual inspections". A submitter's testimony as recorded; no dollar figures. *Sourced* (cost items only).
17. **Washington State Building Code Council**, preliminary cost-benefit analysis, multiplex appendix (2026), https://sbcc.wa.gov/sites/default/files/2026-04/pCBA_MultiplexBuildings.pdf. "shifting from IBC to IRC reduces the overall cost-per-square-foot". *Sourced* (direction only; it states figures depend on location).
18. **U.S. Department of Housing and Urban Development**, news release 01-104 (2001), https://archives.hud.gov/news/2001/pr01-104.cfm. "rise by only about one-half of one percent". *Sourced.*
19. **U.S. Census Bureau**, price indexes of new single-family houses under construction (PDF, through 2014), https://www.census.gov/construction/cpi/pdf/price_uc.pdf. "Constant Quality (Laspeyres) Price Index of New Single-Family Houses Under Construction". Values used: 2005 100.0, 2008 103.3, 2013 104.8. *Sourced* (the escalation is derived).
20. **Repository references (not re-read):** K9 (docs/EVIDENCE-BASE.md: Jordà et al. 3.24; Duca and Ling 5.0); `assumptions/value_gap.yaml` (2013→2025 factor 1.49); `assumptions/scenarios.yaml:mm_hard_cost_per_unit_portland` ($231,000).

---

## Refused or not found

**Refused by the guard:**
- HUD PD&R, *Cost of Accessible Housing* (1993), https://docs.huduser.gov/portal/sites/default/files/pdf/Cost-of-Accessible-Housing.pdf: robots.txt unreadable (HTTP 403). Refusal accepted. This is the main HUD-commissioned accessibility cost study, so the P2.3 ends stay judgment.
- NFPA / FPRF, *Home Fire Sprinkler Cost Assessment 2013*, https://www.nfpa.org/-/media/Files/News-and-Research/Fire-statistics-and-reports/Suppression/HomeFireSprinklerCostAssessment2013.ashx: disallowed by nfpa.org robots.txt. Refusal accepted. The 2008 edition was read from a City of Lawrence copy.
- Harvard JCHS: the first attempt was refused because the site redirects to www.jchs.harvard.edu, which had no terms basis. That host was added with an honest basis, and robots then allowed the read.

**Fetched but unusable:**
- https://www.huduser.gov/PORTAL/node/11679 (HUD USER catalog page for the 1993 study) returned an empty page.

**Not found (HTTP 404 at the addresses tried):**
- HUD 1991 Fair Housing Accessibility Guidelines PDF on hud.gov.
- HUD MAP Guide (Handbook 4430.G; its builder's and sponsor's profit and risk allowance of 10%), at two hud.gov addresses. Only third-party mirrors were found, and they were not read.
- Oklahoma UBCC committee packet "AHCDTC 2.pdf" (said to give a fourplex 13R life-cycle cost), at two addresses.
- Fannie Mae note on small vs large multifamily cap rates (fanniemae.com/media/21536).

**Not found at all (no public source located):**
- A quantified IRC-vs-IBC cost study for 3–6-unit buildings (P2.1 stays judgment).
- A 13R cost study (P2.2b stays judgment).
- The HUD *Cityscape* single-stair article (Smith and Mendoza, 2024) on huduser.gov.
- A Federal Reserve FEDS Note giving a numeric apartment cap-rate spread.
- FHFA or HUD publications with cap rates or required returns by product or property size.
- Any public series of required returns for 2–4 or 5–19 unit properties (those rows stay judgment).

**Not fetched by rule:** the restricted sources listed in the introduction, and the brokerage cap-rate research seen only in search results.

## Corrections after code review (2026-10-20)

- Grades restated for the single-family and 20+ premiums and for the elevator cost (judgment where the ends or centre are not themselves derived); the elevator minimum is the derived $3,750.
- An unrecorded Duca and Ling cap-rate figure was removed; the Glaeser and Gyourko "roughly 35-40 percent" quote is now recorded in validation/turbo/t1_ranges_sources.json.
- The hosts registered with the source guard for these reads, and their terms bases, are listed in validation/turbo/guard_hosts_t0_t1.json.
- Open question for Paul: the single-family centre should sit in the lower half if T1's cost lines already include builder overhead (its soft cost is about 20% of hard cost); the centre is used until he decides.
