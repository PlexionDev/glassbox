# P2-1-INVENTORY-DESIGN.md: shared site inventory (MODEL-V2-SPEC §P2 item 1)

**Status (2026-10-25, D-288): applied as Phase B, a disclosed post-freeze accounting fix; approved as is, including J5, with published briefs, bundles, lenses and bill results regenerated (D-292; validation/phaseB/before_after.md).** Paul kept J1-J5 at the defaults in §6. The ledger is model/src/siteInventory.ts; it runs for the all-ADU-types headline (the only published result that combines levers on the same lots), and the city retrocasts report the J5 package rule as a labelled diagnostic only. Single-lever results are unchanged. The original design checkpoint (2026-10-21) follows; §7's registration note still holds for any validated adoption.

**Why.** Today each lever draws its own eligible sites. Its effect is computed alone, and combined results are summed. Two examples:
- The ADU and missing-middle benchmarks both start from `lotsWithRoom` (model/src/benchmarks.ts:209, 505, 691).
- The Minneapolis and Portland retrocasts add missing middle and parking standalone results draw by draw (cli/run.ts, `--place-components`). Austin and the 1-unit runs add lot size the same way.

So a package can count one lot twice, and a package effect is a sum of standalone effects (P1 audit fix 12; P2-CONTRACTS mismatch 3).

## 1. Inventory unit

The inventory is kept per county and per draw (paired with the baseline draw, as every scenario is). It has two parts.

**A. Sites (consumed by projects).**

| Cohort | Size, in production's own units | Source (existing) |
|---|---|---|
| Single-family lots | `eligibleLotsDraws` (else ACS detached homes) × reform reach | model/src/eligibility.ts; exclusions.ts |
| ...with room | × room share ÷ reference room share (`lotsWithRoom`) | parcel room share, as production |
| ...single-family-only zoned | × `sfOnlyShareDraws` | eligibility.ts zoning share |
| ...large enough to split under a lot-size variant | × split share (size bin × coverage × binding) | lotSizeCap.ts |
| Station-area stock | `stationAreaHomes` | tod.ts |

Each lever's base keeps exactly the size production gives it. The cells come from crossing these attributes (§6, J1). Where a county's room share is above the reference's, the room base exceeds the lot count; the excess carries the room attribute only, so the no-yard ADU base stays at the lot count.

**B. Baseline project flow (not consumed; transformed).** Baseline homes per year by type, as the cost levers read them today:
- 1-unit homes × greenfield share (lot-size channel 2);
- 2+ unit homes (parking);
- 2+ unit homes × small apartment share × story reach (single-stair cost channel).

## 2. State per year

For each lot cell, the ledger counts lots by status:
- **U**: house, untouched.
- **A**: house plus a detached ADU.
- **S**: split, so the parent house stays and new small lots are built.
- **SA**: split, and then a no-yard ADU.
- **M**: redeveloped as a 2-4 unit building.

It also tracks:
- the station-area stock not yet used;
- for each flow type, the summed log-yield shift of the cost levers acting on it.

Lots are conserved, so U + A + S + SA + M equals the starting count in every year and draw.

## 3. How each lever reads and writes

| Lever | Reads | Writes |
|---|---|---|
| ADU (detached, needs room) | U lots with room | U → A |
| ADU types without yard room | U lots, and S lots (J2) | U → A, S → SA (split plus a no-yard ADU) |
| Missing middle | U lots with room, single-family-only | U → M |
| Lot size, channel 1 (splits) | U lots that can split | U → S |
| Lot size, channel 2 (subdivisions) | 1-unit flow | adds a log-yield shift |
| Single-stair, cost channel | small-apartment flow | adds a log-yield shift |
| Single-stair, small lots | small-apartment flow (judgment channel, not in the headline, D-126) | unchanged; reported beside |
| TOD | station-area stock | uses stock (J4) |
| Parking | 2+ flow; and missing-middle projects in the same package | adds a log-yield shift. With missing middle in the package, middle projects price market parking, which is production's existing `marketParking` path (HB 2185) |

## 4. Rules

- **One project per lot per year (competing risks).** Each active lever k has production's own yearly hazard on its cohort:

  h_k(t) = P_pencil × uptake × ramp(t) × absorption × capacity.

  In year t, U lots in a cell leave by k at remaining × h_k(t). If the hazards in a cell sum to more than 1, they are scaled down in proportion (J3).
- **Exact null recovery.** With one lever active, the ledger reproduces `adoptionIncrement` (model/src/scenario.ts) to floating-point rounding (about 1e-12 relative), including a lever's start delay (`ls_delay_years`). When it is wired in, standalone runs keep calling `adoptionIncrement` itself, so standalone results and goldens do not move; the ledger runs only for packages.
- **Repeat.** A package is a set of lever ids. Listing a lever twice is the same set.
- **Order.** Hazards combine symmetrically. Cost shifts add in log yield: `pencilAfterCostRatio` with the product of the cost ratios. So the order of compatible levers cannot matter.
- **Incompatible projects.** A lot leaves U at most once. One lever may carry several transitions (the no-yard ADU: U → A and S → SA), so its uptake is never counted under two ids. A, SA and M are terminal: one detached ADU per lot under the benchmark, and middle housing replaces the house.
- **Lawful sequences.** S lots stay eligible for later moves the transition table allows, for example a no-yard ADU after a split (J2).
- **Package effects** are the combined run minus current law. They are never a sum of standalone runs.

## 5. Data sources

No new data or source. Every input above is already read by production: eligibility.ts, exclusions.ts, the parcel room share, lotSizeCap.ts split shares, tod.ts station areas, the baseline draws, and assumptions/*.yaml.

## 6. Judgment calls for Paul (STOP before wiring)

| # | Choice | Default proposed | Alternative |
|---|---|---|---|
| J1 | How lever bases overlap | Nested by lot size: split-eligible lots sit inside lots with room, capped at the room cohort. Zoning is independent of size, as production already assumes for missing middle (room × single-family-only) | Independent everywhere |
| J2 | What a lot can do after a move | A, SA and M are terminal. An S parent can take only a no-yard ADU type, and new split lots take no detached ADU | S parents keep detached-ADU eligibility |
| J3 | Hazards on a shared lot | Production's standalone hazards add, scaled down in proportion only above 1 | 1 − Π(1 − h_k); or one package-level uptake |
| J4 | TOD and single-family lots | Station-area stock is its own cohort, with no overlap, as today | Station-area share of lots = station-area homes ÷ county homes |
| J5 | Cost levers on the same flow | On nested flows (single-stair inside 2+), log-yield shifts add, each computed on its own production cost basis | Rebuild one shared cost basis first |

## 7. Validation and registration

- **Tests.** Automated: repeat adds nothing; order does not matter; incompatible projects cannot share a site; lawful sequences stay possible; package effects come from the combined run; exact null recovery; lots conserved.
- **Adequacy check (protocol v2, counts only).** For a reform-episode comparison, PASS is impossible:
  - 7 eligible held-out episodes against a minimum of 8 (0 of 8 under protocol 2.3, D-303: all seven are `seen`);
  - 7 states;
  - 2 five-year blocks;
  - 2 independent periods.
- Only 2 of the 7 episodes are multi-lever packages, Buffalo 2017 and Bloomington 2021. The other 5 are ADU-only, where exact null recovery leaves forecasts unchanged.
- A no-harm test on all-years totals would pass trivially, because the baseline does not change. It would not test the change.
- **Not registered.** Paul is asked first.
