# Episode search registration (D-300)

Registration of one time-limited, outcome-blind search for an eighth held-out reform episode under protocol v2.2. The machine-readable record is `search_registration.json` in this folder; this page says the same in prose.

**Ruling.** Paul (2026-10-25), verbatim: "Run one time-limited, outcome-blind search for an eighth held-out reform episode under protocol 2.2, registered before any outcome is read, and report the count."

**Where it stands before the search.** Protocol v2 needs at least 8 held-out reform episodes in 5 states (D-260). After the D-294 audit there are 7 in 7 states: Hawaii ADU 2015, Buffalo Green Code 2017, Vermont Act 179 2020, Utah HB 82 2021 and Bloomington plexes 2021 (candidate), and Oregon SB 1051 2018 and Connecticut PA 21-29 2021 (qualified candidates).

## Limits and stopping rule

- 4 working hours from the push of this registration, or 40 candidates screened, whichever comes first.
- The search also stops at the third qualifying episode (up to 3 are admitted, so a later failure does not end the count at once).

## Sources

- Allowed: state legislature bill pages and session laws; municipal and county code amendments, zoning orders and ordinances; published policy trackers whose host the source guard clears; legal facts already in the repository (the episode catalog, the E-107 reform list's legal fields, bills/, the law corpus).
- Barred: permit data of any kind, construction or completion outcomes, news or reports on what was built, and any sealed or locked path or its history.
- Every web fetch goes through the source guard. A host it does not clear is not fetched, and the fact stays unconfirmed.
- The frozen candidate list (21 entries, in the JSON) was written from legal records before any candidate was checked. Further candidates, up to 40 in all, come only from the allowed sources and are logged with their source.

## Disclosure before registration

To design the seen check, the helper read the protocol's catalog and sealing block, protocol sections 4, 5, 6 and 11, D-294, and from validation/baseline_backtest.json only its settings and the state and county codes of each origin's rows. No outcome, estimate or error value was read. The finding: the back-test's fitted windows (origins 2010 to 2019, five years each, so calendar years 2011 to 2024) hold county rows for every state except DC, which is skipped at every origin; Montana is absent at origin 2019 only. No candidate-specific record was opened before the push.

## Eligibility screen (non-outcome facts only, in this order; a candidate stops at its first failed check)

1. **S1 sealed:** not a sealed case, county or case geography.
2. **S2 family:** a protocol family (ADU, missing middle, minimum lot, parking) that changes what may be built by right.
3. **S3 independence:** no shared held-out market with any catalog episode, and not inside another episode's years in the same market; a tuning market is development data forever.
4. **S4 post years:** at least 3 post years through 2025 by calendar (effective year 2022 or earlier); a repeal cuts the episode.
5. **S5 seen (back-test):** if any held-out county row of the episode sits in a fitted back-test window that contains one of its post years, the episode is seen, as D-294 ruled for WA and NC. Checked by geography codes and window years only.
6. **S6 seen (records):** the D-294 audit sources (DECISIONS, AI-USE-LOG, experiments.json, registrations, retrocast records other than sealed cases, validation outputs and evidence files, the 2026-10-21 history audit, the private research and diagnosis notes), searched by place names and codes. When in doubt, seen.
7. **S7 legal dates:** adoption and effective dates and scope confirmed from a legal record; unconfirmed means not admitted.
8. **S8 geography:** a geography the protocol scores; any bridge is declared as a qualification.

## Admission and result

- A qualifying episode enters the catalog as a held-out candidate under protocol 2.3. Version 2.2 is archived byte for byte in validation/protocol_archive/ with the same naming, so E-184 and E-185 still verify.
- No outcome is read at any point. The result reports the count against 8 and the states, whichever way it falls, with every screened candidate logged in `search_results.json`.
