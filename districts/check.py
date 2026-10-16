"""All-states check of the district build (districts/build.py).

What:   For every state and DC and each chamber it has, checks that
        - district populations (2020) add up exactly to the state's PL 94-171 total, with no residents in ZZZ
          (unassigned) areas;
        - the number of districts (ZZZ excluded) matches districts/seats.yaml;
        - seats add up to the chamber total in districts/seats.yaml (New Hampshire: base districts plus floterial seats);
        - every 2020 block is assigned to exactly one district per chamber (none missing, none counted twice);
        - crosswalk shares add up to 1 within 1e-9, per district and per target, for counties, places and tracts,
          and crosswalk populations add up to the state total.
        Prints one line per state; exit status 1 if any check fails.
Usage:  uv run python -m districts.check [--dir data/processed/districts]   (`make districts-check`)
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import polars as pl

from districts.build import CHAMBERS, NO_LOWER_CHAMBER, ROOT, STATES, UNASSIGNED, load_seats

TOL = 1e-9


def check(out_dir: Path, seats: dict | None = None) -> tuple[list[str], list[str]]:
    """Returns (summary lines, problems)."""
    seats = seats or load_seats()
    d = pl.read_parquet(out_dir / "sld_districts.parquet")
    a = pl.read_parquet(out_dir / "sld_block_assignment.parquet")
    x = pl.read_parquet(out_dir / "sld_crosswalk.parquet")
    totals = dict(pl.read_parquet(out_dir / "state_totals.parquet").iter_rows())
    lines, problems = [], []

    dup = a.filter(pl.col("block").is_duplicated())
    if dup.height:
        problems.append(f"{dup['block'].n_unique()} blocks appear more than once in the block assignment")

    # Share sums, all states at once.
    by_d = x.group_by("state_fips", "chamber", "target_type", "district").agg(s=pl.col("share_of_district").sum())
    by_t = x.group_by("state_fips", "chamber", "target_type", "target_geoid").agg(s=pl.col("share_of_target").sum())
    dev_d = by_d.group_by("state_fips").agg(m=(pl.col("s") - 1).abs().max())
    dev_t = by_t.group_by("state_fips").agg(m=(pl.col("s") - 1).abs().max())
    dev = {r[0]: r[1] for r in dev_d.iter_rows()}
    for st, m in dev_t.iter_rows():
        dev[st] = max(dev.get(st, 0.0), m)
    xpop = {(r[0], r[1], r[2]): r[3] for r in x.group_by("state_fips", "chamber", "target_type").agg(pl.col("pop").sum()).iter_rows()}

    for st in sorted(totals):
        usps = STATES[st][0]
        total = totals[st]
        sa = a.filter(pl.col("state_fips") == st)
        block_pop = int(sa["pop"].sum())
        parts, bad = [], []
        if block_pop != total:
            bad.append(f"block population {block_pop:,} != state total {total:,}")
        for ch in CHAMBERS:
            ent = seats["states"][st].get(ch)
            if ch == "sldl" and st in NO_LOWER_CHAMBER:
                if ent is not None or sa["sldl_district"].null_count() != sa.height:
                    bad.append("SLDL: expected no lower chamber")
                continue
            col = f"{ch}_district"
            if sa[col].null_count():
                bad.append(f"{ch.upper()}: {sa[col].null_count()} blocks unassigned")
            sd = d.filter((pl.col("state_fips") == st) & (pl.col("chamber") == ch))
            real = sd.filter(~pl.col("is_unassigned"))
            zzz = sd.filter(pl.col("is_unassigned"))
            n, dist_pop = real.height, int(real["pop_2020"].sum())
            zzz_pop = int(zzz["pop_2020"].sum()) if zzz.height else 0
            seat_sum = int(real["seats"].sum()) + int(ent.get("floterial_seats", 0))
            if real["district"].is_duplicated().any():
                bad.append(f"{ch.upper()}: duplicate district codes")
            if n != ent["districts"]:
                bad.append(f"{ch.upper()}: {n} districts, seat table says {ent['districts']}")
            if seat_sum != ent["seats"]:
                bad.append(f"{ch.upper()}: {seat_sum} seats, seat table says {ent['seats']}")
            if dist_pop != total:
                bad.append(f"{ch.upper()}: district population {dist_pop:,} != state total {total:,} (ZZZ {zzz_pop:,})")
            if (real["pop_2020"] == 0).any():
                bad.append(f"{ch.upper()}: districts with no residents: {real.filter(pl.col('pop_2020') == 0)['district'].to_list()[:5]}")
            if int(sd["blocks"].sum()) != sa.height:
                bad.append(f"{ch.upper()}: district block counts {int(sd['blocks'].sum()):,} != {sa.height:,} blocks")
            codes = set(sa[col].drop_nulls().unique().to_list()) - {UNASSIGNED}
            if codes != set(real["district"].to_list()):
                bad.append(f"{ch.upper()}: block codes and TIGER districts differ")
            for t in ("county", "place", "tract"):
                if xpop.get((st, ch, t)) != total:
                    bad.append(f"{ch.upper()} x {t}: crosswalk population {xpop.get((st, ch, t))} != {total:,}")
            flo = f" ({ent['floterial_seats']} floterial)" if ent.get("floterial_seats") else ""
            zz = " +ZZZ" if zzz.height else ""
            parts.append(f"{ch.upper()} {n:>3} dist {seat_sum:>3} seats{flo}{zz}")
        if dev.get(st, 0.0) > TOL:
            bad.append(f"crosswalk shares deviate from 1 by {dev[st]:.2e}")
        status = "OK" if not bad else "FAIL"
        lines.append(f"{usps}  {'  '.join(parts):<52}  pop {total:>11,}  max|share-1| {dev.get(st, 0.0):.0e}  {status}")
        problems += [f"{usps}: {b}" for b in bad]
    return lines, problems


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", type=Path, default=ROOT / "data/processed/districts")
    args = ap.parse_args()
    lines, problems = check(args.dir)
    print("\n".join(lines))
    for p in problems:
        print("PROBLEM", p)
    print(f"{len(lines) - len({p.split(':')[0] for p in problems})}/{len(lines)} states and DC pass")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
