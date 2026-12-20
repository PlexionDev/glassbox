# Evidence Lab

Open `/methods/#lab`. Each policy figure counts additional homes permitted over 2027 to 2031 relative to current law. A permit does not establish that construction finished. The lab reads existing results and computes comparisons in the browser. It neither reruns the policy model nor changes its assumptions, registered tests or verdicts.

## Sources and calculations

Paths below are relative to [the published bundles](../app/public/bundles/). The [lab reader](../app/lib/evidenceLab.ts) checks release identity, geography, forecast years, range order and agreement between the typical Pennsylvania estimates and the national record.

### Policy stress test · `/methods/#lab`

Select a Pennsylvania policy and economy. The median and middle 80% of simulations come from `pa/answers.json` under the choice’s `conditions`. The displayed economic change compares the selected median with the typical median for the same policy. Each economy changes several conditions together. A difference between medians cannot isolate the effect of interest rates or a specific law.

Data coverage comes from the choice’s `confidence_inputs.data`. Study grades and outside comparisons come from `evidence.json`. These describe the evidence behind an assumption, not the probability that a bill will work.

For the two accessory home bills, `economic_evidence.json` supplies recorded all-type runs that change one assumption at a time. Other comparisons use low and high settings only when the sensitivity measure matches the headline. The lab orders these comparisons by absolute change in medians within the selected policy. These changes cannot be added together. Unavailable results remain unknown.

### Project feasibility · `/methods/#lab-project`

The [rental worksheet](../app/lib/labProject.ts) uses hypothetical inputs. It applies the selected loan share to the adjusted build cost. Simple interest during a delay accrues on that amount and enters principal once. Equal monthly payments then amortize the balance at the fixed rate. At zero interest, divide principal by the number of payments. Break-even rent covers the monthly payment and expenses. It excludes land, lost rent and return on invested cash.

The participation worksheet divides the selected median by additional homes per permit, rounds up, then divides by the assumed permit rate and rounds up again. Each site applies once. For accessory homes, the initial site count comes from `pa/funnel_geo/state/42.json` at `bills[id].settings.official.fits.lots.p50`. Physical fit does not establish viability. Dividing two medians does not recover a simulated participation rate.

### Permit history · `/methods/#lab-history`

The [history comparison](../app/lib/labHistory.ts) uses `current_checks.json` and the same retained counties for all four methods. It divides total absolute error by total observed permits before rounding. The version 6 trend excludes calibration and law adjustments. Adjacent five-year periods share four years. See [study coverage and limitations](../tools/baseline_replay/NATIONAL.md). This retrospective check cannot establish what a reform caused.

### Reform comparisons · `/methods/#lab-reforms`

Recorded cases in `economic_evidence.json` concern an earlier model. Each interval score equals its width plus ten times the distance the observation falls outside it. Lower scores are better. Cases can measure different housing types.

The separate [difference-in-differences worksheet](../app/lib/labReforms.ts) uses an illustrative example or your own inputs. It subtracts the comparison area’s change from the reform area’s change over equal periods. It assumes both would otherwise have changed by the same absolute amount. Check earlier trends, comparable area sizes, other policy changes and spillovers. The arithmetic alone provides no new causal evidence or validation.

## Check the lab

After `make setup`, run these commands from the repository root.

```sh
make check-current
node --import ./tests/model/no-network.ts --test tests/app/*lab*.test.ts
npm --prefix app run typecheck
npm --prefix app run dev
```

Open each route at the local address printed by the development server. Switch economies, test zero interest, clear a required field and reset the worksheet. Confirm the published estimate stays fixed when worksheet inputs change. Compare complete and partial coverage, then select the first and last periods only. Check that changing the illustrative counts leaves the recorded case and its scores unchanged. See [replication instructions](REPLICATION.md) for the full model check.
