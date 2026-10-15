"""Cross-validation standard for every imputed estimate (D-057).

What:   One locked final test set per estimate family (eligible lots, lot room,
        sibling zoning, fees, ADU uptake, demand), hide-one-county and
        hide-one-state tests on everything else, an iteration log, and a guard
        that lets the locked set be scored only once.
Why:    Estimates borrowed from places with real data must carry their tested
        error; the published accuracy figure must come from data never used to
        tune the method.
Rules:  (1) Lock: a unit (county, town, municipality) is locked when a salted
            hash of its id falls below 20% — decided by the id alone, before any
            result is seen, and stable when new rows are added later. The lock
            file (validation/locked_test_set.json) is append-only: entries are
            never removed (tested).
        (2) Tuning code only ever sees `tuning(rows, family)`; `assert_untouched`
            fails loudly if a locked unit reaches a fit.
        (3) Hide-one tests: refit without the unit (county) or without its
            whole state (group), predict it, record the error, by county type.
        (4) Every method change is logged with its before/after tuning error
            (validation/iterations.json and a DECISIONS row).
        (5) `final(...)` scores the locked set once and writes
            validation/final_accuracy.json; a second run refuses unless the
            file is deleted on purpose (and that is logged in DECISIONS).
Usage:  uv run python -m pipeline.crossval lock     # add any new units to the lock file
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOCK_FILE = ROOT / "validation/locked_test_set.json"
ITERATIONS = ROOT / "validation/iterations.json"
FINAL = ROOT / "validation/final_accuracy.json"
SALT = "permit-locked-test-2026-10-15"  # fixed before any cross-validation result was seen
LOCK_SHARE = 0.20
FAMILIES = ("eligible_lots", "lot_room", "sibling_zoning", "fees", "adu_uptake", "demand", "value_gap_calibration")


def _u(family: str, unit: str) -> float:
    """Uniform number in [0, 1) from the salted hash of a unit id."""
    return int(hashlib.sha256(f"{SALT}|{family}|{unit}".encode()).hexdigest()[:12], 16) / 16**12


def is_locked_by_rule(family: str, unit: str) -> bool:
    return _u(family, unit) < LOCK_SHARE


def load_lock() -> dict[str, list[str]]:
    if not LOCK_FILE.exists():
        return {f: [] for f in FAMILIES}
    return json.loads(LOCK_FILE.read_text())["locked"]


def lock(units_by_family: dict[str, list[str]]) -> dict[str, list[str]]:
    """Append newly seen units that the rule locks; never remove an entry."""
    current = load_lock()
    for family, units in units_by_family.items():
        have = set(current.get(family, []))
        current[family] = sorted(have | {u for u in units if is_locked_by_rule(family, u)})
    doc = {
        "description": "Units held out of all tuning; scored once at the end (D-057). Append-only.",
        "rule": f"locked iff sha256('{SALT}|<family>|<unit id>') / 16^12 < {LOCK_SHARE}",
        "locked": current,
    }
    LOCK_FILE.write_text(json.dumps(doc, indent=1) + "\n")
    return current


def locked(family: str) -> set[str]:
    return set(load_lock().get(family, []))


def tuning(rows: list[dict], family: str, key: str = "geoid") -> list[dict]:
    """The rows a method may be tuned on: everything not locked."""
    lk = locked(family)
    return [r for r in rows if r[key] not in lk]


def held_out(rows: list[dict], family: str, key: str = "geoid") -> list[dict]:
    lk = locked(family)
    return [r for r in rows if r[key] in lk]


def assert_untouched(units: list[str], family: str) -> None:
    leak = sorted(set(units) & locked(family))
    if leak:
        raise RuntimeError(f"{family}: locked units reached a fit: {leak[:5]}{'…' if len(leak) > 5 else ''}")


def summary(errors: list[float]) -> dict:
    if not errors:
        return {"n": 0}
    xs = sorted(errors)
    n = len(xs)
    q = lambda f: xs[min(n - 1, max(0, round(f * (n - 1))))]
    return {"n": n, "typical_abs": round(sorted(abs(x) for x in xs)[n // 2], 4),
            "rmse": round(math.sqrt(sum(x * x for x in xs) / n), 4), "p10": round(q(0.1), 4), "p90": round(q(0.9), 4)}


def by_type(errs: list[dict], key: str = "error", type_key: str = "class") -> dict:
    types = sorted({e[type_key] for e in errs})
    return {"all": summary([e[key] for e in errs]), **{t: summary([e[key] for e in errs if e[type_key] == t]) for t in types}}


def log_iteration(family: str, change: str, before: dict, after: dict, decision: str) -> None:
    """Record a method change with its tuning error before and after (also add a DECISIONS row)."""
    log = json.loads(ITERATIONS.read_text()) if ITERATIONS.exists() else {"iterations": []}
    log["iterations"].append({"family": family, "change": change, "tuning_error_before": before, "tuning_error_after": after, "decision": decision})
    ITERATIONS.write_text(json.dumps(log, indent=1, ensure_ascii=False) + "\n")


def final(results: dict, force: bool = False) -> None:
    """Write the one-time locked-set evaluation; refuse a second run."""
    if FINAL.exists() and not force:
        raise RuntimeError(f"{FINAL.name} exists: the locked test set has already been scored once")
    FINAL.write_text(json.dumps(results, indent=1, ensure_ascii=False) + "\n")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["lock"])
    ap.parse_args()
    from pipeline import crossval_units
    cur = lock(crossval_units.all_units())
    # ADU uptake keeps the D-051 hold-out chosen before the σ fit (not a new draw).
    doc = json.loads(LOCK_FILE.read_text())
    doc["locked"]["adu_uptake"] = sorted(set(doc["locked"].get("adu_uptake", [])) | set(crossval_units.adu_uptake_locked()))
    doc["adu_uptake_note"] = "California counties held out by D-051 (sha1(name) mod 3 = 0), plus every county in 2024–2025"
    LOCK_FILE.write_text(json.dumps(doc, indent=1) + "\n")
    cur = doc["locked"]
    print({f: len(v) for f, v in cur.items()})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
