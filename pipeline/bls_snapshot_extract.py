"""D-296: the rows kept from the single frozen BLS CPI and PPI snapshot, and the pre-2015 PPI splice.

What:   Reads the snapshot files fetched once by pipeline/bls_snapshot_fetch.py (data/raw/bls_cpi_ppi_snapshot/,
        each checked against the SHA-256 the release archive recorded) and keeps only the series needed:
          - CUUR0000SA0  CPI-U, U.S. city average, all items, not seasonally adjusted (economic study, D-291);
          - CUUR0000SEHA CPI-U, U.S. city average, rent of primary residence, not seasonally adjusted (R1 item 12);
          - WPUSI012011  PPI special index, construction materials, not seasonally adjusted (R1 item 12).
        Rows are kept as published (monthly M01 to M12 and BLS's own annual average M13; "-" becomes a missing value
        with its footnote code kept). The splice table rebases WPUSI012011 for 1994 to 2014 to the base of WPUIP231100
        (December 2014 = 100, base_date 201412 in wp.series) by the ratio at their December 2014 overlap:
        spliced = WPUSI012011 * 100 / WPUSI012011(December 2014), labelled SPLICE_LABEL. Series choice and splice
        approved by Paul (2026-10-25, D-296).
Output: data/frozen/bls_cpi_ppi/bls_cpi_ppi_series.parquet and bls_ppi_res_inputs_splice.parquet (listed with SHA-256
        in data/frozen/manifest.json).
Run:    uv run --frozen python -m pipeline.bls_snapshot_extract
"""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import polars as pl

from pipeline import release_archive, source_access

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw" / source_access.BLS_SNAPSHOT_SOURCE
OUT = ROOT / "data" / "frozen" / "bls_cpi_ppi"
SERIES = {"CUUR0000SA0": "cu.data.1.AllItems", "CUUR0000SEHA": "cu.data.12.USHousing", "WPUSI012011": "wp.data.18.SpecialIndexes"}
SPLICE_FROM, SPLICE_TO, OVERLAP = "WPUSI012011", "WPUIP231100", (2014, "M12")
SPLICE_YEARS = (1994, 2014)
SPLICE_LABEL = "judgment: all-construction materials index used as the residential input proxy before 2015"


def _archived() -> dict[str, str]:
    return {r["file"]: r["sha256"] for r in release_archive.load()["releases"] if r.get("source_id") == source_access.BLS_SNAPSHOT_SOURCE}


def _rows(path: Path, keep: set[str]) -> list[dict]:
    out = []
    for line in path.read_text().splitlines()[1:]:
        f = [x.strip() for x in line.split("\t")]
        if f[0] in keep:
            out.append({"series_id": f[0], "year": int(f[1]), "period": f[2], "value": None if f[3] in ("-", "") else float(f[3]),
                        "footnote_codes": f[4] if len(f) > 4 else ""})
    return out


def build() -> tuple[pl.DataFrame, pl.DataFrame]:
    sums = _archived()
    for name in set(SERIES.values()) | {"cu.series", "wp.series"}:
        if hashlib.sha256((RAW / name).read_bytes()).hexdigest() != sums.get(name):
            raise SystemExit(f"{name}: does not match its archived SHA-256 (D-296)")
    rows = [r for name in dict.fromkeys(SERIES.values()) for r in _rows(RAW / name, {s for s, n in SERIES.items() if n == name})]
    series = pl.DataFrame(rows).sort("series_id", "year", "period")
    for s in SERIES:
        if series.filter(pl.col("series_id") == s).is_empty():
            raise SystemExit(f"{s}: no rows in {SERIES[s]}")
    meta = {f[0].strip(): f for f in (ln.split("\t") for ln in (RAW / "wp.series").read_text().splitlines()[1:])}
    if meta[SPLICE_TO][4].strip() != "201412":
        raise SystemExit(f"{SPLICE_TO}: base_date is not 201412 in wp.series; the overlap value is not the base 100")
    ppi = series.filter(pl.col("series_id") == SPLICE_FROM)
    at = ppi.filter((pl.col("year") == OVERLAP[0]) & (pl.col("period") == OVERLAP[1]))["value"].item()
    splice = (ppi.filter(pl.col("year").is_between(*SPLICE_YEARS) & (pl.col("period") != "M13"))
              .with_columns(spliced_value=pl.col("value") * 100.0 / at, ratio=pl.lit(100.0 / at),
                            overlap=pl.lit(f"{OVERLAP[0]}-{OVERLAP[1]}: {SPLICE_FROM} {at:g}, {SPLICE_TO} 100 (base)"),
                            label=pl.lit(SPLICE_LABEL))
              .rename({"value": "published_value", "series_id": "from_series"})
              .with_columns(to_series=pl.lit(SPLICE_TO)))
    return series, splice


def main() -> int:
    series, splice = build()
    OUT.mkdir(parents=True, exist_ok=True)
    for name, df in (("bls_cpi_ppi_series.parquet", series), ("bls_ppi_res_inputs_splice.parquet", splice)):
        df.write_parquet(OUT / name, statistics=False)
        print(f"{OUT / name}: {df.height} rows sha256 {hashlib.sha256((OUT / name).read_bytes()).hexdigest()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
