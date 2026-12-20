"""One offline verification path for an authorised local copy of the original inputs.

All expensive phases run in sequence. Keep the archive and output outside Git.
For a small public check without release files, run make check-current instead.
"""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from tools import replay_national as runner, replay_publication as publication

ROOT = publication.ROOT
TREND = ROOT / "tools/baseline_replay"


def check_windows(doc, ref, manifest=None):
    """Compare every window, permitting only roundoff below the reporting precision."""
    runner.require(doc.keys() == ref.keys(), "Trend record schema differs")
    for k in ref.keys() - {"sha256", "rows"}:
        runner.require(doc[k] == ref[k], f"Trend metadata differs: {k}")
    runner.require(len(doc["rows"]) == len(ref["rows"]) == 282, "Missing historical window")
    for a, b in zip(doc["rows"], ref["rows"], strict=True):
        runner.require(a.keys() == b.keys(), "Historical variables differ")
        for k, value in b.items():
            if k in {"p10", "p50", "p90", "mean3", "mean5"}:
                runner.require(abs(value - a[k]) < 0.000001, f"Different replay at {b['state']} {b['cutoff']} {k}")
            else:
                runner.require(value == a[k], f"Different observation or identifier: {k}")
    runner.require(doc["sha256"]["MANIFEST.json"] == (manifest or ref["sha256"]["MANIFEST.json"]),
                   "Different archived manifest")
    # The original and current release differ in manifest prose. All table hashes are exact.
    def inputs(d):
        return {k: v for k, v in d["sha256"].items() if k != "MANIFEST.json"}
    runner.require(inputs(doc) == inputs(ref), "Trend input hashes differ")


def check_trend(archive, out):
    node = ["node", "--max-old-space-size=192", "--v8-pool-size=1", "--import", "./tests/model/no-network.ts"]
    env = runner.environment() | {"GLASSBOX_PYTHON": sys.executable}
    with (out / "history.json").open("xb") as dest:
        subprocess.run(node + ["tools/baseline_replay/national.mjs", str(archive)],
                       cwd=ROOT, env=env, stdout=dest, check=True)
    check_windows(runner.read(out / "history.json"), runner.read(TREND / "national-windows.json"),
                  runner.digest(archive / "MANIFEST.json"))
    report = subprocess.check_output(node + ["tools/baseline_replay/national_report.mjs", str(out / "history.json")],
                                     cwd=ROOT, env=env)
    runner.require(json.loads(report) == runner.read(TREND / "national-summary.json"), "Trend summary changed")
    (out / "trend-summary.json").write_bytes(report)


def verify(archive, out, jobs, retries=()):
    marker = out / "verification.json"
    status = {"verified": [], "status": "incomplete"}
    def record(phase):
        status["verified"].append(phase)
        runner.write(marker, status)
    expected = publication.recorded()
    record("published references")
    with tempfile.TemporaryDirectory(dir=out, prefix="inputs-") as tmp:
        snapshot = Path(tmp)
        module, _, release, _ = runner.references(ROOT, {})
        runner.stage_archive(archive, snapshot, release, module, status)
        runner.check_tables(snapshot / "tables", snapshot / "tables", release, status)
        record("input tables")
        states, bills = out / "states", out / "proposals"
        args = ["--archive", str(snapshot), "--out", str(states), "--jobs", str(jobs)]
        for prior in retries:
            args.extend(["--retry-from", str(prior)])
        if runner.main(args) != 0:
            raise ValueError(f"National replay stopped. See {states / 'summary.json'}")
        record("50 state commands")
        from tools import replay_proposals
        if replay_proposals.main(["--processed", str(snapshot / "tables"), "--out", str(bills)]) != 0:
            raise ValueError(f"Proposal replay stopped. See {bills / 'summary.json'}")
        record("three proposal commands")
        checked = publication.audit(states, bills)
        runner.write(out / "publication.json", checked)
        runner.require(checked["comparison"] == expected, "Published comparison differs")
        record("every exported percentile")
        check_trend(snapshot, out)
        status["status"] = "passed"
        record("historical trend")
    print("All checks passed. The record is in", marker)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--jobs", type=int, choices=(1, 2), default=1)
    parser.add_argument("--retry-from", action="append", type=Path, default=[],
                        help="Earlier state output directory, e.g. outputs/verification/states")
    a = parser.parse_args()
    archive, out = a.archive.resolve(), a.out.resolve()
    if out.is_relative_to(archive) or archive.is_relative_to(out):
        parser.error("Keep results separate from the archive")
    try:
        out.mkdir(parents=True, exist_ok=False)
        verify(archive, out, a.jobs, a.retry_from)
    except runner.ERRORS as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
