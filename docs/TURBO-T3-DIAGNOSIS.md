# Turbocharger T3 diagnosis (D-240; Paul 2026-10-21)

Paul (2026-10-21): "Developer-choice layer: diagnose, then one more registered attempt. Diagnose on development data only, without rescoring."

## Development data (fixed before any look)

Development data is the data T3b's score does not use:

- for each scoring origin o (2012, 2014-2021), the years up to and including o: the ACS release and permits each origin is fitted on (data/t3_acs/origin_o), and the BPS years before o;
- the four tuning retrocasts (Portland, California ADUs, Minneapolis, Austin) and their committed as-of folders and scores.

Not used here: any T3 back-test error on a scored origin window (o+1 to o+5), and nothing from validation/turbo/t3_results.json beyond the summary already reported (D-240). No masked state, sealed county-year, locked demand county or D-082 row is read.
