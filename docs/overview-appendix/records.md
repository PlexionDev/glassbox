# Model & Assumptions Overview: the records behind each section

The Overview ([docs/MODEL_ASSUMPTIONS_OVERVIEW.md](../MODEL_ASSUMPTIONS_OVERVIEW.md)) is written for legislators and their staff, so its text carries no record numbers. This appendix keeps the trail: for each section of the Overview, the decisions and the experiments its statements rest on.

- **Decisions** (D-) are rows of [docs/DECISIONS.md](../DECISIONS.md): what was chosen, by whom, and why.
- **Experiments** (E-) are rows of [docs/EXPERIMENTS.md](../EXPERIMENTS.md) and entries of validation/experiments.json: each tuning change or test, registered with its hypothesis and pass rule before it was run; scored tests keep their registration and result files under validation/.
- **Limits** ("limit N" in the Overview) are the numbered register in [docs/MODEL_AND_ASSUMPTIONS.md](../MODEL_AND_ASSUMPTIONS.md), "Known structural limits".

A range such as D-111 to D-128 means every record in between. The list was made from the Overview's own citations when they were moved here (decision D-426), and records added since are listed by the section they support.

| Overview section | Decisions | Experiments |
| --- | --- | --- |
| Front matter | D-171, D-280, D-302, D-377, D-406, D-424, D-426 | none |
| At a glance | D-150, D-169, D-173, D-287, D-347 | E-043, E-058, E-108b, E-117, E-134, E-135, E-191 |
| 1. Purpose and Scope | D-019, D-021, D-026, D-047, D-050, D-053, D-092, D-093, D-175, D-204, D-269, D-354, D-358, D-391 | E-101, E-181 |
| 2. Core Assumptions and Their Rationale | D-020, D-021, D-025, D-026, D-048, D-050, D-053, D-068, D-103, D-106, D-113, D-136, D-137, D-138, D-176, D-230, D-342 | E-011, E-034, E-072 to E-075, E-073, E-100, E-101, E-136 |
| 3. Data Sources and Cleaning Steps | D-015, D-042, D-062, D-136, D-153, D-186, D-193 | E-119, E-136 |
| 4.1 Seven mechanisms | D-103 | none |
| 4.2 The baseline (current law) | D-068, D-071, D-150 | E-036, E-044, E-058 |
| 4.3 The added homes from a reform | D-042, D-048, D-176 | E-136 |
| 4.4 Each benchmark scenario | D-020, D-021, D-025, D-026, D-053, D-137, D-138 | E-100, E-101 |
| 4.5 Pennsylvania bills | D-175, D-287, D-288, D-367, D-405 | none |
| 4.7 What each run reports besides permits | D-061, D-117, D-124, D-130 | E-081, E-088, E-094 |
| 4.8 Policy levers | D-111 to D-128, D-122, D-126, D-383, D-387, D-388, D-396, D-400 | none |
| 4.9 Context and a companion package (not part of any estimate) | D-186, D-193 | E-146 to E-150 |
| 4.10 From homes allowed to homes likely built: the funnel (Pennsylvania) | D-391, D-392, D-395, D-398, D-401 | none |
| 4.11 The Five Lenses for every area | D-397 | E-194 |
| 4.12 New Hampshire by area | D-403 | none |
| 5. Limitations and Known Edge Cases | D-050, D-053, D-089, D-104, D-113, D-147, D-150, D-162, D-165, D-207, D-266, D-269, D-273, D-342, D-367, D-368, D-383, D-387, D-388, D-391, D-396, D-397, D-398, D-399, D-401, D-402, D-404 | E-058, E-060, E-065, E-074, E-090, E-107, E-108b, E-117, E-181, E-192, E-193, E-194 |
| 6. Sensitivity Notes | D-025, D-027, D-053, D-068, D-086, D-095, D-226, D-230 | E-048, E-061, E-166 |
| 7. Validation: How Well Has It Done? | D-078, D-245, D-281 | none |
| 7.1 Baseline back-test | D-085, D-146, D-168, D-207, D-220, D-245, D-332 | E-058, E-108b, E-117, E-188 |
| 7.3 Retrocasts of past reforms | D-083, D-245, D-252 | none |
| 7.4 Literature benchmarks | none | E-093, E-095, E-099 |
| 7.5 Humming criteria | D-146, D-188, D-191, D-211 | none |
| 7.6 Calibration card | D-282, D-285 | E-065 |
| 7.7 Every test scored once, with its verdict | D-269, D-281, D-282, D-332, D-336, D-345, D-389, D-398, D-399, D-418, D-419, D-420, D-423 | E-181, E-188, E-189, E-192, E-193, E-194, E-196 |
