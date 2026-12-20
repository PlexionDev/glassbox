"""Verify the export and independently recompute the simple historical diagnostics.

Use Python 3.11 or later. No package install, network, data keys or website needed.
This checks derived records, not the unpublished model inputs or measured full files.
"""
import csv
import hashlib
import io
import json
import argparse
import shutil
import tempfile
import zipfile
from pathlib import Path
from statistics import mean
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE if Path(__file__).name == "verify.py" else HERE.parent


def require(ok, name):
    if not ok:
        raise ValueError(name)


def read(path):
    return json.loads((ROOT / path).read_bytes())


def sha(path):
    return hashlib.sha256((ROOT / path).read_bytes()).hexdigest()


def history():
    data = read("evidence/national-windows.json")
    report = read("evidence/national-summary.json")
    rows, coverage = data["rows"], data["coverage"]
    require(len(coverage) == 47 and sum(c["retained"] for c in coverage.values()) == 2691, "Scope")
    require(len(rows) == len({(r["state"], r["cutoff"]) for r in rows}) == 282, "Window count")
    for s in coverage:
        require(sorted(r["cutoff"] for r in rows if r["state"] == s) == list(range(2014, 2020)), "Cutoffs")
    def wape(group, method):
        return 100 * sum(abs(r[method]-r["actual"]) for r in group) / sum(r["actual"] for r in group)
    def check(group, ref):
        states = sorted({r["state"] for r in group})
        require(len(group) == ref["n"] and len(states) == ref["jurisdictions"], "Geographies")
        require(sum(r["p10"] <= r["actual"] <= r["p90"] for r in group) == ref["inside"], "Coverage")
        require(sum(r["p50"] < r["actual"] for r in group) == ref["p50"]["low"], "Direction")
        for method in ("p50", "lastYear", "mean3", "mean5"):
            equal = mean(wape([r for r in group if r["state"] == s],method) for s in states)
            require(abs(equal-ref[method]["equalStateWapePct"]) < 1e-6, "Equal-area result")
            require(abs(wape(group,method)-ref[method]["wapePct"]) < 1e-6, "Permit-weighted result")
    for name, group in {"all":rows, "endpoints":[r for r in rows if r["cutoff"] in (2014,2019)],
                        "intact":[r for r in rows if coverage[r["state"]]["intact"]],
                        "beyondPrior":[r for r in rows if r["state"] not in ("PA","NH","RI")]}.items():
        check(group,report["summary"][name])
        print(f'{name:12} {len(group):3} windows   trend {wape(group,"p50"):5.2f}%   last pace {wape(group,"lastYear"):5.2f}%')
    for cutoff in range(2014,2020):
        check([r for r in rows if r["cutoff"] == cutoff],report["byCutoff"][str(cutoff)])
    return rows, coverage


def publication():
    subprocess.run([sys.executable, "-BS", "tools/rebuild_publication.py", "--check", "results"], cwd=ROOT, check=True)
    measured = read("evidence/national_replay.json")
    reference = measured["comparison"]
    for file, digest in reference["table_sha256"].items():
        require(sha(Path("results") / file) == digest, file)
    runs = reference["runs"]
    require(len(runs) == 53 and set(runs) == set(measured["measured_files"]), "Commands")
    require(sum(v["matched_quantiles"] for v in runs.values()) == reference["full_quantiles"] == 204661,
            "Five-year comparisons")
    require(sum(r["exported_rows"] for r in runs.values()) == 59049, "Table rows")
    require(sum(reference["table_quantiles"].values()) == 181995, "Published percentiles")
    with (ROOT / "results/county.csv").open(encoding="utf8", newline="") as src:
        counties = {}
        for row in csv.DictReader(src):
            if row["scenario"] in ("hb2186","sb1346"):
                counties.setdefault(row["area_id"],{})[row["scenario"]] = [int(row[k]) for k in ("p10","p50","p90")]
    changed = sorted(k for k,v in counties.items() if v["hb2186"] != v["sb1346"])
    require(len(counties) == 67 and changed == ["42003","42101"], "PA coverage")
    print("53 commands, 59,049 exported rows and 181,995 published percentiles accounted for.")
    print("The Pennsylvania ADU columns differ in Allegheny and Philadelphia counties only.")


def export_history(data):
    table = io.StringIO(newline="")
    out = csv.writer(table, lineterminator="\n")
    out.writerow(["state", "retained_counties", "reference_counties", "cutoff", "first_year", "last_year",
                  "actual", "trend_p10", "trend_p50", "trend_p90", "repeat_last_year", "three_year_pace",
                  "five_year_pace", "position"])
    for r in sorted(data["rows"], key=lambda r: (r["state"],r["cutoff"])):
        code, y = r["state"], r["cutoff"]
        c = data["coverage"][code]
        require(len(code) == 2 and code.isalpha() and code.isupper()
                and r["inclusion"] in {"inside", "above", "below"}, "Invalid identifier")
        out.writerow([code, c["retained"], c["reference"], y, y+2, y+6] +
                     [r[k] for k in ("actual","p10","p50","p90","lastYear","mean3","mean5","inclusion")])
    return table.getvalue().encode("utf8")


INTRO = """# Glassbox Housing · Offline evidence

Open **results/state.csv** for all 303 state estimates. Use **results/coverage.csv** to check availability. The county and district tables preserve codes with leading zeros. The table guide explains the column definitions. Do not add medians across areas or policies.

Open **evidence/historical_comparisons.csv** for each period, the retained counties, later reported permits and three alternative forecasts. The trend uses revised history and omits calibration and later law adjustments. A trend for total permits cannot establish what a bill caused. See **evidence/NATIONAL.md** for limitations. Source links and project commands in the guides refer to the full repository.

From the unzipped folder, run `python3 -BS verify.py` with Python 3.11 or later. No packages, network or website required. The verifier rebuilds the tables and recomputes the historical comparison. It checks the two-city boundary, counts and data integrity. A changed result stops the check.

**evidence/national_replay.json** records comparison counts and measured file hashes from 53 successful simulations. The 204,661 values include repeated forecasts across commands. Exported tables select 181,995 percentiles. This package contains derived records only. The original tables, measured full reports and individual draws are outside the package. The full checkout and original archive are required to repeat the simulations. An exact match cannot establish forecast accuracy.

The project license applies to code. The source terms for the data remain separate. OpenAI Codex assisted with implementation and tests.

"""


def build(output):
    """Publish only the explicit list of compact derived records. Never copy a folder."""
    from tools import replay_publication as replay
    proof = replay.recorded()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        stats = replay.pub.rebuild(ROOT, root / "results")
        require(stats["output_sha256"] == proof["table_sha256"], "Changed publication")
        files = ["LICENSE", "NOTICE", "tools/rebuild_publication.py", "tools/verify_published.py",
                 "tools/published_checksums.json", "tests/python/test_rebuild_publication.py",
                 *stats["input_sha256"]]
        require(len(files) == len(set(files)) == 61, "Unexpected publication inputs")
        entries = {name: (ROOT / name).read_bytes() for name in files}
        entries.update({"results/" + name: (root / "results" / name).read_bytes() for name in replay.pub.FILES})
        for name in ["national-windows.json", "national-summary.json", "NATIONAL.md", "national-design.md"]:
            entries["evidence/" + name] = (ROOT / "tools/baseline_replay" / name).read_bytes()
        entries["evidence/national_replay.json"] = replay.RECEIPT.read_bytes()
        entries["evidence/historical_comparisons.csv"] = export_history(json.loads(entries["evidence/national-windows.json"]))
        entries["verify.py"] = Path(__file__).read_bytes()
        entries["README.md"] = INTRO.encode("utf8") + (ROOT / "docs/REBUILD_PUBLICATION.md").read_bytes()
        entries["checksums.json"] = (json.dumps({k: hashlib.sha256(v).hexdigest() for k, v in entries.items()},
                                                sort_keys=True, indent=2) + "\n").encode()
        archive = root / "review.zip"
        with zipfile.ZipFile(archive, "w") as z:
            for name, body in sorted(entries.items()):
                require(not Path(name).is_absolute() and ".." not in Path(name).parts and "\\" not in name,
                        "Unsafe path")
                info = zipfile.ZipInfo(name)
                info.external_attr = 0o100644 << 16
                z.writestr(info, body, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
        folder = root / "isolated"
        with zipfile.ZipFile(archive) as z:
            z.extractall(folder)
        subprocess.run([sys.executable, "-BS", "verify.py"], cwd=folder, check=True)
        output.parent.mkdir(parents=True, exist_ok=True)
        if output.exists():
            require(output.read_bytes() == archive.read_bytes(), "Use a new output path. Existing kit differs.")
        else:
            with output.open("xb") as dest, archive.open("rb") as src:
                shutil.copyfileobj(src, dest)
        print(output.name, hashlib.sha256(archive.read_bytes()).hexdigest())


def check():
    recorded = read("checksums.json")
    require(len(recorded) == 75, "Incomplete file inventory")
    for path, digest in recorded.items():
        target = ROOT / path
        require(target.resolve().is_relative_to(ROOT) and sha(path) == digest, "Changed file " + path)
    publication()
    history()
    require(export_history(read("evidence/national-windows.json")) ==
            (ROOT / "evidence/historical_comparisons.csv").read_bytes(), "Trend CSV differs")
    print("Verified the saved tables and historical arithmetic. No new model runs or policy effect tests.")


if __name__ == "__main__":
    if Path(__file__).name == "verify.py":
        check()
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--out", type=Path, required=True)
        build(parser.parse_args().out)
