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
    """Exact names from the shared list, with spaces/underscores/hyphens treated alike.

    Deliberately not a prefix match: statistical columns such as
    `owner_occupied_units` are aggregates, not personal data, and must survive.
    """
    n = name.strip().lower()
    variants = {n, n.replace(" ", "_"), n.replace("_", " "), n.replace("-", ""), n.replace(" ", "_").replace("-", "_")}
    return bool(variants & PII_COLUMNS)


def drop_pii_columns(df: pl.DataFrame) -> pl.DataFrame:
    return df.drop([c for c in df.columns if is_pii_column(c)])
