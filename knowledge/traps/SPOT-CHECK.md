# Trap catalog: spot-check sheet for Paul

About 30 minutes. Six entries in depth, then a pass over all 21 names. Mark each line OK, or write the change. When done, set `review.paul_spot_check` to true for the checked entries (or ask the agent to), and record the sign-off in REVIEW.md.

**How to read an entry:** knowledge/traps/catalog.json, find the id. Sources: knowledge/traps/sources.json (summary, access, basis); each source's DOI or landing page is in its entry. Fixtures: knowledge/traps/fixtures.json, filter by trap.

## Part A: six entries in depth
For each, four questions:
1. Does the definition match how you would explain the trap to a legislator's staff?
2. Does each source summary say no more than its abstract or landing page does? (Open the DOI or URL beside it.)
3. Does the positive claim fixture deserve the flag, and the negative not?
4. Is Glassbox's own exposure stated plainly and fairly?

| Trap | Why it is in the sample | 1 Definition | 2 Summaries | 3 Fixtures | 4 Exposure |
| --- | --- | --- | --- | --- | --- |
| T01 Capacity mistaken for construction | starting list; most used in critique mode | | | | |
| T07 Single numbers without uncertainty | starting list; fires most often | | | | |
| T11 Double counting across policies | starting list; one external source only | | | | |
| T13 Borrowed rate from a reference place | addition; cites limits 64 and 65 | | | | |
| T21 Overstated legal reach | addition; cites the blind-test diagnosis (limit 63) | | | | |
| T15 Circular validation | addition; rests mostly on internal evidence (D-285) | | | | |

## Part B: items that need your eye
| Item | Question | OK / change |
| --- | --- | --- |
| Chapple et al. (2020) summary | Rests on the landing page and title only (the brief itself was not read). Keep, or drop until read? | |
| T18 internal-only | Labelled internal-only per D-291; its exposure text cites P2-CONTRACTS mismatch 7. Wording fine? | |
| Glaeser and Gyourko (2018), Manski (2019) | Free to read, but labelled abstract-only because their sites refuse AI agents. Accept the label? | |
| Dropped sources | 13 candidates dropped (REVIEW.md lists each reason). Any you want back by hand? | |
| Critique wording | Claim mode says "the claim does not state ..." and never "the claim is wrong". Tone right? | |

## Part C: all 21 names and definitions
Strike or rename any.

| Id | Name | OK / change |
| --- | --- | --- |
| T01 | Capacity mistaken for construction | |
| T02 | Ignoring substitution | |
| T03 | Selection bias in reform places | |
| T04 | Crediting policy for what the economy did | |
| T05 | Ignoring lags between law and building | |
| T06 | Extrapolating beyond the evidence | |
| T07 | Single numbers without uncertainty | |
| T08 | Ignoring private restrictions | |
| T09 | Ignoring financing and code cliffs | |
| T10 | Announced versus implemented policy | |
| T11 | Double counting across policies | |
| T12 | Measure and classification mismatch | |
| T13 | Borrowed rate from a reference place | |
| T14 | Look-ahead data in back-tests | |
| T15 | Circular validation | |
| T16 | Tuning cases presented as tests | |
| T17 | Pro forma on a mismatched basis | |
| T18 | Allocation by proxy (internal-only) | |
| T19 | Gross counted as net | |
| T20 | Homes taken as affordability | |
| T21 | Overstated legal reach | |

**Sign-off:** reviewer, date, entries checked, changes requested.
