# P5-EPISODE-REGISTER.md: the frozen reform-episode register for P5 and P6

**Status (2026-10-21, D-263): frozen before any P5 fit or score** (commit 6ca7d62b, pushed 2026-10-22T02:12:18Z; validation/p5/register_freeze.json). Built outcome-blind from legal facts and official sources only. No permit count, forecast, score or effect estimate was read at any point.

**Files.**
- `validation/p5/episode_register_rule.json`: the inclusion rule. Version 1.0 was committed and pushed before any episode was classified; version 1.1 (amendments listed in the file) was committed before the register was frozen.
- `validation/p5/reform_episode_register.json`: every episode considered, with its family, jurisdiction, dates, affected and held-out area, legal change, archived sources and status.
- `validation/p5/episode_sources.json`: the official hosts, with terms and robots as reviewed. `validation/p5/episode_sources_provenance.json`: each archived file (URL, SHA-256, bytes, time) and the gate's terms and robots checks.
- `pipeline/law/p5_episodes.py (python -m pipeline.law.p5_episodes)`: review, fetch (through `pipeline.law.access.Gate` and `pipeline.http`, archived by the release archive) and text commands.
- `tests/python/test_p5_episode_register.py` (in `make test`): the register follows its rule.
- `validation/p5/adequacy_draft.json`: the P7 adequacy result for the held-out episode component.

## Result

| Episode | Family | State | Reform year | Post years |
|---|---|---|---|---|
| dc_zr16_adu_2016 | ADU | DC | 2016 | 2017-2021 |
| vt_act179_2020 | ADU | VT | 2020 | 2021-2025 |
| ut_hb82_2021 | ADU | UT | 2021 | 2022-2025 |
| bloomington_plexes_2021 | missing middle | IN | 2021 | 2022-2025 |
| saint_paul_parking_2021 | parking | MN | 2021 | 2022-2025 |
| tucson_casitas_2022 | ADU | AZ | 2022 | 2023-2025 |

**6 eligible episodes in 6 states, against a minimum of 8 episodes in 5 states. P7's adequacy check: `pass_possible` false** (states 6 of 5, five-year blocks 2 of 2 and macro episodes 3 of 2 are met; the episode count is not). The minimum counts were not changed (D-263).

By family: ADU 4, missing middle 1, parking 1; minimum lot, TOD and fees 0.

## Why other episodes are not eligible

- **Tuning (6):** the six tuning retrocasts. **Sealed (8):** Raleigh, Grand Rapids, Spokane, the two Montana cases and the three masked-state catalog entries. Nothing about them was read.
- **No archivable or permissive official source (rule 10):**
  - Hawaii 2015 and Buffalo 2017 (catalog candidates): robots files unreadable or disallowing;
  - Connecticut 2021: TLS failure on cga.ct.gov;
  - Somerville, Cambridge and Montgomery County: terms limit use to non-commercial;
  - Kansas City: terms unreadable;
  - Hartford: no official text with the dates;
  - Evanston: no official text found.
- **Locked set (rule 5):** Oregon 2018 (Oregon statewide is a locked sibling-zoning unit).
- **Not an episode (rule 7):** Chicago 2021 (pilot areas only).
- **Too recent (rule 8):** Anchorage 2023 and the nine catalog episodes from 2022 on (Gainesville repealed after one year).
- **Overlap (rule 9):** Salt Lake City 2018 (inside Utah's statewide episode).

## Limits

- **Not a complete census.** Candidates come from the protocol catalog, the E-107 list, the law corpus, and a search for legal text. Other enacted reforms surely exist. A register version 2 could add them, under a new decision, before any P5 score.
- **Web search summaries.** They were used only to locate official URLs. Three of them carried outcome statements (Honolulu, Hartford, Boston); the register lists these under `contamination`. None of those places is eligible, and no status changed because of them.
- **Locked-set overlaps.** Each eligible episode's held-out counties that are locked units of the eligible-lots, lot-room or demand families are listed in `locked_overlap`; rule 5 does not exclude them.

## Version 2 (D-264): one expansion search

**What was done.** One time-limited, outcome-blind search (scope: `validation/p5/episode_register_v2_scope.json`, committed before the search; rule 1.1, approved by Paul). The register is `validation/p5/reform_episode_register_v2.json`; it keeps every version 1 record. The adequacy result is in `validation/p5/adequacy_draft_v2.json`.

**Result: 7 eligible episodes in 7 states, against a minimum of 8. `pass_possible` is false.** So the reform comparison ends INSUFFICIENT EVIDENCE (D-264), and the Nov 13 rule applies.

- **Added:** `fl_impact_fee_caps_2021`, Florida's chapter 2021-63, which caps impact-fee increases (fees family). It counts as "caps" only as a judgment, flagged for Paul: the law caps increases, not fee levels.
- **By family:** ADU 4, missing middle 1, parking 1, fees 1.
- **Dropped episodes retried, none recovered:**
  - Hawaii: no other official host carries the ordinance.
  - Buffalo: the council portal allows access, but the city's terms cannot be read.
  - Connecticut: the only official host still fails TLS.
  - Hartford: its regulations sit only with a private code publisher.
  - Evanston: no ordinance found.
- **Considered and excluded:**
  - Saint Paul ADUs 2018: dates not settled; it would replace Saint Paul parking anyway.
  - Wisconsin Act 67 (2017): grandfathers existing lots rather than lowering the minimum lot size.
  - Arlington detached ADUs 2019: terms are non-commercial only.
  - Boulder 2018: a revision of existing ADU rules.
  - Vermont 2004: carried forward an earlier ADU provision.
  - Arizona SB 1525: narrows what fees may fund rather than capping them.

**Post-reform windows.** These are read from coverage metadata only: the years present per held-out county or state in the permit table, with no count or value read. The table ends in 2025.

| Episode | Post years observed | Five complete? |
|---|---|---|
| dc_zr16_adu_2016 | 2017-2021 | yes |
| vt_act179_2020 | 2021-2025 | yes |
| ut_hb82_2021 | 2022-2025 (4) | no |
| bloomington_plexes_2021 | 2022-2025 (4) | no |
| saint_paul_parking_2021 | 2022-2025 (4) | no |
| fl_impact_fee_caps_2021 | 2022-2025 (4) | no |
| tucson_casitas_2022 | 2023-2025 (3) | no |

**How partial windows are treated.**
- Protocol v2 requires at least 3 observed post years, not five. These episodes therefore stay eligible as the protocol is written.
- The protocol does not say how a five-year-total row with missing years is scored. A P5 registration must declare it. The reading consistent with the protocol's time-series rule is: observed horizon years only, and no five-year-total row.
- If five complete years were required, only DC and Vermont would remain.
- The protocol is not changed.
