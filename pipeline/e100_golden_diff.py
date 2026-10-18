"""E-100 (D-137) golden field diff: every field that moved between two sets of golden run outputs, classified.

What:   Flattens each pair of run_<fips>.json files (before = the golden runs on the base commit, after = this branch),
        lists every changed path with its before and after value, and puts each in one class (registered with E-100;
        the ADU class was narrowed to an explicit list of path prefixes after the code review):
          adu_path      — a path under one of ADU_PREFIXES (the adu_benchmark scenario, adu_types_variant, the ADU
                          sensitivity panel, and the ADU entries of the report blocks computed from ADU results);
          bookkeeping   — run_id, reproduce, assumptions_versions;
          other         — anything else. Each must be explained in the close as a downstream total of the ADU path
                          (a figure computed from ADU results, e.g. a sum over scenarios) or E-100 fails its golden rule.
        Writes counts per class and state, and the full list of `other` paths, to the output JSON.
Usage:  uv run --frozen python -m pipeline.e100_golden_diff --before <dir> --after <dir> --out <json>
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from pipeline.no_inspection import is_masked, mask_value

BOOKKEEPING = ("run_id", "reproduce", "assumptions_versions")
# Explicit ADU-path prefixes (review fix: no substring rule). Regexes on the flattened path; [..] holds a list key.
ADU_PREFIXES = (
    r"^scenarios\[adu_benchmark\]\.",
    r"^adu_types_variant\.",
    r"^sensitivity\.scenarios\.adu\.",
    r"^long_range_context\.state\.adu_benchmark(_faster|_slower)?\.",
    r"^long_range_context\.counties\[\d+\]\.release_speed\.(faster|slower)\.adu_benchmark\.",
    r"^long_range_context\.counts\.adu_benchmark\.",
    r"^long_range_context\.counties\[\d+\]\.adu_benchmark\.",
    r"^long_range_context\.districts\.(lower|upper)\[\d+\]\.variants\.adu_benchmark\.",
    # release_speed rows are the long-range block's faster/slower variants of the ADU benchmark's district balance
    r"^long_range_context\.districts\.(lower|upper)\[\d+\]\.release_speed\.(faster|slower)\.adu_benchmark\.",
    r"^rent_price_effects\.(state|counties\[\d+\])\.(scenarios\.)?\[?adu_benchmark\]?",
    r"^rent_price_effects\..*\[adu_benchmark\]",
)


def flatten(x, prefix=""):
    if isinstance(x, dict):
        for k, v in x.items():
            yield from flatten(v, f"{prefix}.{k}" if prefix else k)
    elif isinstance(x, list):
        # Scenario lists are keyed by their scenario name so a reorder never hides a change.
        seen: dict[str, int] = {}
        for i, v in enumerate(x):
            key = v.get("scenario") if isinstance(v, dict) and "scenario" in v else (v.get("id") if isinstance(v, dict) and "id" in v else str(i))
            key = str(key)
            seen[key] = seen.get(key, 0) + 1
            if seen[key] > 1:  # review fix: repeated keys never collapse into one path
                key = f"{key}#{seen[key]}"
            yield from flatten(v, f"{prefix}[{key}]")
    else:
        yield prefix, x


def classify(path: str) -> str:
    head = path.split(".")[0].split("[")[0]
    if head in BOOKKEEPING:
        return "bookkeeping"
    if any(re.match(p, path) for p in ADU_PREFIXES):
        return "adu_path"
    return "other"


def group(path: str) -> str:
    """Path with list indices collapsed, cut at four levels (for the counts per group)."""
    return ".".join(re.sub(r"\[\d+\]", "[i]", path).split(".")[:4])


def same(a, b) -> bool:
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        return a == b or (a != 0 and abs(a - b) <= 1e-9 * abs(a))
    return a == b


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--before", required=True)
    ap.add_argument("--after", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--base-commit", default="", help="commit the before runs were made on (recorded instead of the path)")
    a = ap.parse_args()
    report: dict = {"experiment": "E-100", "before_commit": a.base_commit, "after": a.after, "states": {}}
    names = sorted({p.name for p in Path(a.before).glob("run_*.json")} | {p.name for p in Path(a.after).glob("run_*.json")})
    for name in names:
        fb, fa = Path(a.before) / name, Path(a.after) / name
        if not (fb.exists() and fa.exists()):  # review fix: a missing file fails
            report["states"][Path(name).stem] = {"other": [{"path": "(file)", "before": fb.exists(), "after": fa.exists()}]}
            continue
        b = dict(flatten(json.loads(fb.read_text())))
        f = dict(flatten(json.loads(fa.read_text())))
        changed = [p for p in sorted(set(b) | set(f)) if not same(b.get(p), f.get(p))]
        classes: dict[str, list] = {"adu_path": [], "bookkeeping": [], "other": []}
        masked = is_masked(fb.stem.removeprefix("run_"))  # D-157: hashes, never values, for no-inspection states
        for p in changed:
            bv, av = (mask_value(fb.stem.removeprefix("run_"), p, b.get(p)), mask_value(fb.stem.removeprefix("run_"), p, f.get(p))) if masked else (b.get(p), f.get(p))
            classes[classify(p)].append({"path": p, "before": bv, "after": av})
        groups: dict[str, int] = {}
        for p in changed:
            groups[group(p)] = groups.get(group(p), 0) + 1
        report["states"][fb.stem] = {
            "changed": len(changed),
            "by_class": {k: len(v) for k, v in classes.items()},
            "changed_paths_by_group": dict(sorted(groups.items())),
            "other": classes["other"],
            "bookkeeping": classes["bookkeeping"][:20],
            "adu_path_examples": classes["adu_path"][:15],
        }
    report["other_total"] = sum(len(s.get("other", [])) for s in report["states"].values())
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(report, indent=1, default=str) + "\n")
    print(json.dumps({k: {"changed": v.get("changed"), "by_class": v.get("by_class")} for k, v in report["states"].items()}, indent=1))
    print("other paths:", report["other_total"])


if __name__ == "__main__":
    main()
