"""E-192 closed records (D-394): the Minnesota and North Carolina Part C parcel records stay unread until E-192 and its
fail path are closed.

What:   D-306 downloaded the Part C parcel records of Minnesota (FIPS 27) and North Carolina (FIPS 37), lot-area fields
        included, into data/partc_parcels/<geoid>/ with their page bytes in the release archive (sources
        partc_parcels_mn and partc_parcels_nc under data/archive/). E-192 measures lot room in those states by live
        count queries only, so those local copies must not be read, parsed or hashed by any pipeline code until a
        recorded decision releases them. Every reader of those files calls refuse_geoid() or refuse_path() first.
Release: validation/experiments.json, entry E-192, field "partc_records_released" naming the D-nnn that closes E-192
        and its fail path. Without it, every call refuses (PermissionError) before any file is opened.
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CLOSED_STATE_FIPS = ("27", "37")
CLOSED_STATES = ("MN", "NC")
CLOSED_ARCHIVE_SOURCES = ("partc_parcels_mn", "partc_parcels_nc")


class RecordsClosed(PermissionError):
    """Reading a closed Part C record (D-394)."""


def released(root: Path = ROOT) -> bool:
    try:
        log = json.loads((root / "validation/experiments.json").read_text())
    except (OSError, ValueError):
        return False
    e = next((x for x in log.get("experiments", []) if x.get("id") == "E-192"), {})
    return bool(e.get("partc_records_released"))


def is_closed_path(path: Path | str) -> bool:
    """True for data/partc_parcels/27*/ and 37*/ (and their gated year-built files) and the two archived sources."""
    parts = Path(path).as_posix().split("/")
    for i, p in enumerate(parts[:-1]):
        if p == "partc_parcels" and i + 1 < len(parts):
            nxt = parts[i + 1]
            if nxt == "gated" and i + 2 < len(parts):
                nxt = parts[i + 2]
            if nxt[:2] in CLOSED_STATE_FIPS:
                return True
    return any(p in CLOSED_ARCHIVE_SOURCES for p in parts)


def refuse_geoid(geoid: str, what: str = "read", root: Path = ROOT) -> None:
    if str(geoid)[:2] in CLOSED_STATE_FIPS and not released(root):
        raise RecordsClosed(f"{what} refused: Part C records of county {geoid} stay unread until E-192 and its fail path are closed (D-394)")


def refuse_state(state: str, what: str = "read", root: Path = ROOT) -> None:
    if state in CLOSED_STATES and not released(root):
        raise RecordsClosed(f"{what} refused: Part C records of {state} stay unread until E-192 and its fail path are closed (D-394)")


def refuse_path(path: Path | str, what: str = "read", root: Path = ROOT) -> None:
    if is_closed_path(path) and not released(root):
        raise RecordsClosed(f"{what} refused: {path} stays unread until E-192 and its fail path are closed (D-394)")
