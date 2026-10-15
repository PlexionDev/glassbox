"""Pennsylvania county parcel policy — which counties' parcel data the pipeline may use.

What:   Loads adapters/pa/county_policy.yaml and answers "may we fetch this
        county's parcels?". Every Pennsylvania parcel adapter must call
        `require_local_parcels(fips)` before fetching.
Why:    Only counties with open or disclaimer-only terms are used by default;
        restrictive-terms, no-terms, blocked and not-found counties fall back
        to the national-data method (docs/DECISIONS.md D-035).
"""

from __future__ import annotations

from pathlib import Path

import yaml

POLICY_FILE = Path(__file__).with_name("county_policy.yaml")
USE_LOCAL = "use_local_parcels"


def load_policy(path: Path = POLICY_FILE) -> list[dict]:
    return yaml.safe_load(path.read_text())["counties"]


def local_parcel_counties(path: Path = POLICY_FILE) -> set[str]:
    return {c["fips"] for c in load_policy(path) if c["policy"] == USE_LOCAL}


def require_local_parcels(fips: str, path: Path = POLICY_FILE) -> None:
    by_fips = {c["fips"]: c for c in load_policy(path)}
    county = by_fips.get(fips)
    if county is None:
        raise KeyError(f"{fips} is not a Pennsylvania county in the policy file")
    if county["policy"] != USE_LOCAL:
        raise PermissionError(f"{county['county']} County ({fips}): policy is {county['policy']} — use the national-data method")
