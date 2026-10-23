# Figure changes from regenerating the published Pennsylvania and New Hampshire outputs (D-280)

This compares the last published state before the regeneration (1c5e1b21) with the freeze-3 candidate (stageF/refits, merged as f0e815ca). It covers every user-facing figure in the Pennsylvania (PA) and New Hampshire (NH) briefs (docs/generated/*), the Model and Assumptions Overview, the Policy Scenario Comparison and the app bundles (app/public/bundles/pa, nh). No masked state is included. The comparison was made field by field on R14 anchors and bundle fields. Run IDs, checksums and reproduce commands are left out. So are the source tables' row positions, which shifted because one row was inserted.

The causes were the rebuilt frequent-bus-stop table (f1d43d25, D-278/D-279; pinned in validation/freeze3/freeze_manifest.json) and the law corpus re-acquired on 2026-10-23, which carries HB 2185's reach rows (D-274). The model code is unchanged (d986c6a7b92e24af).

## Figures that changed

| Document | Figure | Before | After |
|---|---|---|---|
| Model and Assumptions Overview, results table | NH transit-oriented benchmark, added homes, 80% range (central) | 21–142 (72) | 19–115 (60) |
| Policy Scenario Comparison, ranking table | NH transit-oriented benchmark, 80% range (central) | 21–140 (72) | 19–120 (60) |
| NH current-law brief and full brief | Transit-oriented benchmark, 80% range (central) | 21–140 (72) | 19–120 (60) |
| NH current-law brief and full brief | Transit-oriented central as a share of current law | 0.3% | 0.2% |
| App, NH, transit-oriented choice: typical and expansion economies | Five-year 80% range (median) | 21–142 (72) | 19–115 (60) |
| App, NH, transit-oriented choice: downturn economy | Five-year 80% range (median) | 11–107 (48) | 10–87 (41) |
| App, NH, transit-oriented choice: deciles P05–P95 | P05, P25, P75, P95 (every decile moved down) | 14, 40, 109, 160 | 13, 36, 90, 128 |
| App, NH, transit-oriented choice: by year, median (80% range) | 2028 / 2029 / 2030 / 2031 | 6 (2–12) / 17 (5–33) / 22 (7–43) / 27 (8–54) | 5 (2–10) / 14 (4–27) / 18 (6–35) / 23 (7–43) |
| App, NH, transit-oriented choice: top counties (central) | Third to fifth | Grafton (11), Belknap (0), Carroll (0) | Belknap (0), Carroll (0), Cheshire (0); Grafton leaves the top five (Strafford 49 and Rockingham 12 unchanged) |
| App, NH, transit-oriented choice: decisive assumption | Input listed first | spread of project returns (σ) | station-area upzoning's added homes as a share of the stock |
| App, NH, transit-oriented choice: literature rent and value range | Value change P10 / P90; rent change P10 / P50 | −0.006 / −0.001; −0.005 / −0.002 | −0.005 / 0; −0.004 / −0.001 |

No Pennsylvania figure changed in any brief, the Overview, the comparison or the PA app bundle.

## Assessments that changed (labels, not figures)

| Document | Item | Before | After |
|---|---|---|---|
| HB 2185 full brief, Five Lenses | Rules lens; checks "By right or discretionary review", "Decision deadline", "Places the rule reaches", "Open loopholes and homes at stake" | no input | yellow |
| HB 2185 full brief, Five Lenses | "Parking requirements left in place by the bill" | no input | green |
| HB 2185 full brief, Five Lenses | Site lens; "Water, sewer and utility constraints" | yellow; no input | red; red |
| HB 2185 brief, full brief, app (PA HB 2185 choice) | Bottleneck | not assessed (interim lenses) | Site: not limited (water, sewer and utility) |
| HB 2186 and SB 1346 full briefs, durability section | Law reading as of | 2026-10-19 | 2026-10-23 |

## Content added (no figure changed)

- **HB 2185 full brief:** the Five Lenses table and the "What would change it" lever table for the Site bottleneck (8 levers, with the central figures and ranges of their own existing lever runs).
- **Every PA and NH full brief, sources table:** a row for the frequent-bus-stop source (gtfs_frequent_stops, fetched 2026-10-23).

## Removed or moved (text only, R16)

- **Policy Scenario Comparison, "What the tool cannot say":** the literature-benchmark caveat and the ADU county-detail limit now point to the transit-oriented and ADU full briefs, which carry them. No figure was removed.
- **Full briefs:** the two district bottleneck lines are merged into one, and the editable-assumptions line is shortened. The figures are the same and the type size is unchanged.
