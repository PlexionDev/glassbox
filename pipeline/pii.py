"""Personal-data guard applied to every table the pipeline writes.

What:   Drops columns that hold owner names or mailing addresses.
Why:    No PII may enter the tool (Rules Gate R5). Some parcel layers (e.g.
        Connecticut CAMA) publish owner fields; we never keep them.
Inputs: a polars DataFrame. Output: the same frame without PII columns.
The column list is shared with the Rules Gate (tools/rules/config.yaml).
"""

from __future__ import annotations

from pathlib import Path

import polars as pl
import yaml

_CONFIG = Path(__file__).resolve().parent.parent / "tools/rules/config.yaml"
PII_COLUMNS = {c.lower() for c in yaml.safe_load(_CONFIG.read_text())["pii_column_names"]}


def is_pii_column(name: str) -> bool:
    n = name.strip().lower()
    return n in PII_COLUMNS or n.replace(" ", "_") in PII_COLUMNS or n.startswith("owner")


def drop_pii_columns(df: pl.DataFrame) -> pl.DataFrame:
    return df.drop([c for c in df.columns if is_pii_column(c)])
