# Turbocharger T3 diagnosis (D-240; Paul 2026-10-21)

Paul (2026-10-21): "Developer-choice layer: diagnose, then one more registered attempt. Diagnose on development data only, without rescoring."

## Development data (fixed before any look)

Development data is the data T3b's score does not use:

- for each scoring origin o (2012, 2014-2021), the years up to and including o: the ACS release and permits each origin is fitted on (data/t3_acs/origin_o), and the BPS years before o;
- the four tuning retrocasts (Portland, California ADUs, Minneapolis, Austin) and their committed as-of folders and scores.

Not used here: any T3 back-test error on a scored origin window (o+1 to o+5), and nothing from validation/turbo/t3_results.json beyond the summary already reported (D-240). No masked state, sealed county-year, locked demand county or D-082 row is read.

## Findings (validation/turbo/t3_diagnosis.json; cli/turbo-t3-diag.ts)

**1. Were the county mix anchors applied?** Mostly as coded, but the code did not anchor on each county's own mix.
- The calibration reproduces its targets for most counties: at origin 2019, 80% of counties' origin flows are within 1% of their targets (the mechanism is shown on a synthetic case by the unit test in tests/model/turbo-t3.test.ts, "the county anchor is applied").
- The misses include draws where the remaining 1-unit target is at its floor once owner homes are taken out (8.3% of draws), draws that do not converge (3.8%), and the demand and capacity caps on origin flows; these causes were not separated.
- The targets were mostly not the county's own history. The thin-type rule (fewer than 20 homes in three years) replaced 86% of county 2-unit targets and 88% of 3-4 unit targets with a pooled state-and-density-class share. Of counties that built no 3-4 unit homes in the three years, 92% were given a positive 3-4 target.

**2. The borrowed single-family constant for legalised 2-4 units.** This is what made Minneapolis and Austin far too high.
- Minneapolis: the county's own 2-4 constants give 131 city 2-4 units over the case window, against 266 built; borrowing the 1-unit constant gives 10,819.
- Austin: 380 own, 23,808 borrowed, 507 built. Minneapolis and Austin figures are before the demand and capacity caps.
- Portland's 1-unit constant was below its own 2-4 constants, so nothing was borrowed there; its overstatement (1,328 against 315) comes from the county's own 2-4 history spread over the city's lots.
- The county's existing 2-4 unit stock is 59-92 homes per 1,000 in the three counties.

**3. The 3-4 unit share.** The thin-type pooling raised the 3-4 unit target above the county's own history: in aggregate, 2.7% of 1-4 unit homes against 2.2% built, and a median of +0.44 log points in thin counties. Estimates too high where own history is thin are consistent with the 3-4 unit coverage of 31% that T3 reported.

**4. The rate response.** It is too strong, and the owner channel is not the cause; the choice spread is the remaining lever (not isolated by a run that varies it).
- A +1 point move in the 10-year Treasury at origin 2019 cuts the median county's 1-4 unit flow by 0.24 log points (0.17 in aggregate). The owner channel is 5.5% of flows and moves by 0.02.
- National 1-4 unit permits over 2001-2011 show no negative rate slope (+0.09 per point, bust-dominated), so history before the first origin gives no support for a response this strong.
- T3's nest-scale fit chose the grid's widest spread (s = 0.4) for 209 of 403 state-origins and its narrowest (0.1) for 90: the fit sat on the grid's edges.

## What T3b changes (registered separately)

1. Each county's own 1, 2 and 3-4 unit history is its anchor: no pooled shares. The owner channel is held below the county's 1-unit history.
2. A thin-comps brake: where existing 2-4 unit stock and recent 2-4 permits are thin, legalised 2-4 units borrow little of the single-family constant, and the 2-4 response to rates is damped. Its one parameter is fixed on development data (the retrocasts) before registration.
3. A wider spread grid, so the fit can choose a weaker rate response.
4. Pass-through drawn over the T0 evidence range (0.5-1.0, centre 0.75); no second k test.
