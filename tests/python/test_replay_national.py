"""Offline national replay regression tests.

The real, read-only publication records supply the state roster and scope.
Synthetic tables and tiny invented outputs exercise failure handling. These
tests never run an alternative model or score an economic replication.
"""

from __future__ import annotations

import contextlib
import io
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

if Path(__file__).with_name("replay_national.py").is_file():
    import replay_national as runner
else:
    from tools import replay_national as runner

ROOT = (Path(runner.__file__).resolve().parents[1]
        if Path(runner.__file__).parent.name == "tools" else Path.cwd().resolve())


def synthetic_run(quant):
    vals = {f"p{i:02d}": i for i in range(5, 100, 5)}
    region = {"p10": 1, "p50": 2, "p90": 3}
    raw = {"state_fips": "99", "run_id": "synthetic", "forecast_years": list(range(2027, 2032)),
           "reproduce": {"data_mode": "mixed", "command": "synthetic", "model_code_sha256": "synthetic"},
           "baseline": {"five_year_total": {"p10": 10, "p50": 50, "p90": 90, "quantiles": vals},
                        "counties": [{"geoid": "99001", "five_year_total": region}]}}
    plan = ({"abbr": "XX", "fips": "99", "run_id": "synthetic"},
            {"figures": quant.grouped(raw)}, raw["reproduce"].copy())
    return raw, {"state_fips": "99", "run_id": "synthetic", "draws": 5000}, plan


class NationalReplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.info = {}
        cls.archive, cls.quant, cls.release, cls.plan = runner.references(ROOT, cls.info)
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.base = Path(tmp.name).resolve()
        cls.synthetic = cls.base / "synthetic-processed"
        for t in cls.release["tables"]:
            p = cls.synthetic / t["file"]
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b"synthetic table")
        runner.write(cls.synthetic / "provenance.json", {"mode": "mixed", "sources": [{"id": "synthetic"}]})
        # Project builder, disposable paths, no changes to the checkout or its release manifest.
        with patch.object(cls.archive, "DATA", cls.synthetic):
            cls.folder = cls.archive.build(cls.base / "test", tar=True, write_record=False)
        cls.tar = cls.folder.parent / (cls.folder.name + ".tar.gz")
        cls.synthetic_record = runner.read(cls.folder / "MANIFEST.json")
        cls.synthetic_record.pop("rebuild")
        cls.synthetic_record.pop("source_commit")
        cls.record = cls.base / "synthetic.json"
        runner.write(cls.record, cls.synthetic_record)

    def setUp(self):
        scratch = tempfile.TemporaryDirectory(dir=self.base)
        self.addCleanup(scratch.cleanup)
        self.tmp = Path(scratch.name)

    def stage(self, source):
        dest = self.tmp / "check"
        dest.mkdir()
        with patch.object(self.archive, "RECORD", self.record):
            runner.stage_archive(source, dest, self.synthetic_record, self.archive, {})
        return dest

    def test_release_scope_and_runnable_commands(self):
        r = self.info["release"]
        self.assertEqual((r["jurisdictions"], r["published_figures"], r["published_quantiles"]), (50, 58651, 180977))
        self.assertEqual((r["tables"], r["table_bytes"]), (29, 85620658))
        self.assertEqual(r["unavailable"], ["CO/tod_benchmark", "OH/tod_benchmark"])
        self.assertEqual(r["csv"]["rows"], 302)
        self.assertNotIn("MT", {s["abbr"] for s, _, _ in self.plan})
        for s, _, _ in self.plan:
            self.assertEqual(self.archive.run_args(s["abbr"]), runner.command(s)[2:])

    def test_reject_held_state_and_command_injection(self):
        for bad in (dict(abbr="MT", fips="30"), dict(abbr="PA", fips="42", model_command="node cli/run.ts --state 42 --live")):
            with self.assertRaises(ValueError):
                runner.command(bad)

    def test_release_preflight_blocks_synthetic_tables_before_execution(self):
        out = self.tmp / "failure"
        with patch.object(runner, "run_state") as run, contextlib.redirect_stdout(io.StringIO()):
            rc = runner.main(["--repo", str(ROOT), "--processed", str(self.synthetic), "--out", str(out)])
        run.assert_not_called()
        result = runner.read(out / "summary.json")
        self.assertEqual((rc, result["status"], result["states"], result["table_counts"]), (2, "blocked", [], {"mismatch": 29}))

    def test_release_pins_refuse_synthetic_archive(self):
        with self.assertRaisesRegex(ValueError, "Wrong byte count"):
            runner.stage_archive(self.folder, self.tmp, self.release, self.archive, {})

    def test_reject_fabricated_manifest_even_with_new_internal_checksum(self):
        # Same file sizes. The independent release record must still win.
        with self.assertRaisesRegex(ValueError, "manifest differs"):
            runner.stage_archive(self.folder, self.tmp, self.synthetic_record | {"version": "0"}, self.archive, {})

    def test_synthetic_archive_folder_and_processed_inputs(self):
        check = self.stage(self.folder)
        staged = self.tmp / "staged"
        info = {}
        runner.check_tables(self.synthetic, staged, self.synthetic_record, info)
        self.assertEqual(info["table_counts"], {"verified": 29})
        runner.check_tables(check / "tables", check / "tables", self.synthetic_record, {})

    def test_synthetic_original_tar_format_and_crc(self):
        self.stage(self.tar)
        bad = self.tmp / "truncated.tar.gz"
        bad.write_bytes(self.tar.read_bytes()[:-3])
        with self.assertRaises((EOFError, OSError)):
            runner.unpack(bad, self.tmp, self.synthetic_record)

    def test_reject_missing_same_size_change_and_link(self):
        source = self.tmp / "processed"
        shutil.copytree(self.synthetic, source)
        one, two, three = [source / t["file"] for t in self.release["tables"][:3]]
        one.unlink()
        two.write_bytes(b"X" * two.stat().st_size)
        three.unlink()
        three.symlink_to(two)
        summary = {}
        with self.assertRaises(ValueError):
            runner.check_tables(source, self.tmp / "dest", self.synthetic_record, summary)
        self.assertEqual(summary["table_counts"], {"verified": 26, "missing": 1, "mismatch": 1, "link": 1})

    def test_reject_absent_checksum_even_if_original_file_exists(self):
        copy = self.tmp / "archive"
        shutil.copytree(self.folder, copy)
        sums = copy / "SHA256SUMS"
        sums.write_text("".join(sums.read_text().splitlines(keepends=True)[1:]))
        with self.assertRaisesRegex(ValueError, "coverage"):
            self.stage(copy)

    def test_reject_hash_path_and_extra_file(self):
        copy = self.tmp / "archive"
        shutil.copytree(self.folder, copy)
        with (copy / "SHA256SUMS").open("a") as fp:
            fp.write("0" * 64 + "  ../unexpected\n")
        with self.assertRaisesRegex(ValueError, "SHA256SUMS"):
            self.stage(copy)
        (copy / "extra").write_text("unregistered")
        with self.assertRaisesRegex(ValueError, "member"):
            runner.stage_archive(copy, self.tmp / "second", self.synthetic_record, self.archive, {})

    def test_reject_modified_archived_quantile_even_with_updated_checksum(self):
        copy = self.tmp / "archive"
        shutil.copytree(self.folder, copy)
        p = copy / "published/quantiles/pa.json"
        old = runner.digest(p)
        p.write_bytes(b"{}")
        sums = copy / "SHA256SUMS"
        sums.write_text(sums.read_text().replace(old, runner.digest(p)))
        with self.assertRaisesRegex(ValueError, "quantiles differ"):
            self.stage(copy)

    def test_reject_duplicate_keys(self):
        with self.assertRaises(ValueError):
            runner.unique([("command", 1), ("command", 2)])

    def test_exact_synthetic_comparison_and_three_quantile_failure_modes(self):
        doc, profile, plan = synthetic_run(self.quant)
        ok = runner.compare(doc, profile, plan, self.quant)
        self.assertEqual((ok["status"], ok["quantiles"]["identical"]), ("passed", 22))
        node = doc["baseline"]["five_year_total"]["quantiles"]
        del node["p05"]
        node["p95"] -= 1
        node["p99"] = 99
        bad = runner.compare(doc, profile, plan, self.quant)
        self.assertEqual(bad["status"], "failed")
        self.assertEqual(bad["quantiles"], {"identical": 20, "different": 1, "missing": 1, "extra": 1})

    def test_wrong_name_command_model_run_draw_count_and_shadowed_headline(self):
        doc, profile, plan = synthetic_run(self.quant)
        doc["baseline"]["counties"][0]["geoid"] = "99002"
        doc["baseline"]["five_year_total"]["p10"] += 1
        doc["reproduce"].update(command="different", model_code_sha256="wrong")
        doc["run_id"] = "stale"
        profile["draws"] = 1000
        bad = runner.compare(doc, profile, plan, self.quant)
        self.assertEqual((bad["status"], bad["quantiles"]["identical"]), ("failed", 22))
        self.assertEqual(len(bad["issues"]), 6)

    def test_preserve_absent_transit_instead_of_zero(self):
        gap = dict(scenario="tod_benchmark", not_available="missing", increment_vs_baseline={"five_year_total": None},
                   counties=[dict(geoid="99001", not_available="missing", five_year_total=None)])
        doc = {"scenarios": [gap], "baseline": {"counties": [{"geoid": "99001"}]}}
        runner.check_gaps(doc, "CO")
        gap["increment_vs_baseline"]["five_year_total"] = 0
        with self.assertRaises(ValueError):
            runner.check_gaps(doc, "OH")


if __name__ == "__main__":
    unittest.main()
