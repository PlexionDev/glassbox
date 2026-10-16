"""Peak memory and runtime of the full all-states district build and check (README, computational requirements).

What:   Runs `districts.build` (50 states + DC) and then `districts.check`, each in its own child process, and
        records each step's wall-clock time and peak resident memory (getrusage of the finished child), plus the
        machine. Raw files are downloaded first if missing; that download is timed separately and not counted
        in the build figures.
Output: validation/compute/districts_profile.json
Usage:  make districts-profile   (uv run python -m districts.profile [--data-dir DIR])
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import resource
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "validation/compute/districts_profile.json"
DATA_DIR = str(ROOT / "data")  # set from --data-dir; masked in the record


def run(args: list[str]) -> dict:
    """One step in a fresh child process (so the peak is that step's alone)."""
    code = ("import resource, subprocess, sys, time; t = time.perf_counter(); "
            "r = subprocess.run(sys.argv[1:]); w = time.perf_counter() - t; "
            "m = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss; "
            "print(f'@@{r.returncode} {w} {m}'); sys.exit(r.returncode)")
    p = subprocess.run([sys.executable, "-c", code, sys.executable, *args], cwd=ROOT, capture_output=True, text=True)
    line = [x for x in p.stdout.splitlines() if x.startswith("@@")][-1]
    rc, wall, maxrss = line[2:].split()
    peak = int(maxrss) * (1 if sys.platform == "darwin" else 1024)  # bytes on macOS, KiB on Linux
    if int(rc) != 0:
        raise SystemExit(f"{' '.join(args)} failed:\n{p.stdout[-2000:]}\n{p.stderr[-2000:]}")
    shown = [x.replace(DATA_DIR, "<data-dir>") for x in args]  # no local paths in the committed record
    return {"command": "python " + " ".join(shown), "wall_seconds": round(float(wall), 1), "peak_memory_gb": round(peak / 1e9, 2)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", type=Path, default=ROOT / "data")
    a = ap.parse_args()
    global DATA_DIR
    DATA_DIR = str(a.data_dir)
    d = ["--data-dir", str(a.data_dir)]
    t = time.perf_counter()
    subprocess.run([sys.executable, "-m", "districts.build", "--fetch-only", *d], cwd=ROOT, check=True)
    fetch = round(time.perf_counter() - t, 1)
    build = run(["-m", "districts.build", *d])
    check = run(["-m", "districts.check", "--dir", str(a.data_dir / "processed/districts")])
    res = {"description": __doc__.split("\n\n")[0], "measured_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "machine": {"system": platform.system(), "release": platform.release(), "machine": platform.machine(),
                       "cpus": os.cpu_count(), "python": platform.python_version()},
           "raw_files_present_check_seconds": fetch, "build": build, "check": check}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
