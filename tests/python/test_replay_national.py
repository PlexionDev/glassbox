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

    def original_metadata(self):
        # Reconstruct just the two public metadata files, without using any data tables.
        rec = self.release
        manifest = rec | {"sealed_input": rec["sealed_input"] | runner.ORIGINAL_TEXT,
                          "source_commit": runner.ORIGINAL_COMMIT,
                          "rebuild": "From a checkout of the source commit: make setup, then "
                                     "make rebuild-state STATE=<abbr> ARCHIVE=<this folder>"}
        runner.write(self.tmp / "MANIFEST.json", manifest)
        hashes = {
            "CITATION.cff": "78d8b1c0a9237a50d3fb8a37572b0377222d44a94976418fae5ba5ec7dfa06cb",
            "DATA_DICTIONARY.md": "b971803967ae1bf5fe78cd3d76e529eb886940365b9a9e582e88cc55f74ef96d",
            "LICENSES.md": "a07ee10a939bb1cf023495991a245891598996f4b83d6fa7b6131db4b2d1a4a6",
            "README.md": "f16c2cb45cd34040c5fbb8944d196cf7d7cb26653d431c4a16ed2daa7340eb7c",
            "MANIFEST.json": runner.digest(self.tmp / "MANIFEST.json"),
            rec["csv"]["file"]: rec["csv"]["sha256"],
        }
        hashes.update({"tables/" + t["file"]: t["sha256"] for t in rec["tables"]})
        hashes.update({f"published/quantiles/{s['abbr'].lower()}.json": s["quantile_file_sha256"]
                       for s in rec["states"]})
        self.assertEqual(set(hashes), runner.members(rec).keys() - {"SHA256SUMS"})
        (self.tmp / "SHA256SUMS").write_text("".join(f"{h}  {name}\n" for name, h in sorted(hashes.items())))
        return manifest

    def test_accept_only_pinned_original_metadata(self):
        self.original_metadata()
        data = runner.check_archive_manifest(self.tmp, self.release)
        self.assertEqual(data["archive_text_differences"], ["sealed_input.why_sealed", "sealed_input.effect"])
        self.assertEqual(data["archive_source_commit"], "349526e09146eec437a442db769473eb27bd4cb3")
        with (self.tmp / "SHA256SUMS").open("a") as f:
            f.write("\n")
        with self.assertRaises(ValueError):
            runner.check_archive_manifest(self.tmp, self.release)

    def test_reject_drift_in_original_identity_exclusion_text_and_guard(self):
        original = self.original_metadata()
        for changed in ({"source_commit": "0" * 40}, {"rebuild": "edited"},
                        *({"sealed_input": original["sealed_input"] | {key: "edited"}}
                          for key in ("why_sealed", "effect", "what", "input", "in_archive"))):
            with self.subTest(changed=list(changed)), self.assertRaises(ValueError):
                runner.write(self.tmp / "MANIFEST.json", original | changed)
                runner.check_archive_manifest(self.tmp, self.release)

    def test_original_metadata_cannot_override_new_release_inputs(self):
        self.original_metadata()
        for changed in ({"tables": []}, {"states": []}, {"csv": {}},
                        {"sealed_input": self.release["sealed_input"] | {"in_archive": True}}):
            with self.subTest(changed=list(changed)), self.assertRaises(ValueError):
                runner.check_archive_manifest(self.tmp, self.release | changed)

    def test_district_input_gate_requires_crosswalk_and_all_allocation_hashes(self):
        # Synthetic local inputs. Source-only tests need no processed files or live model.
        block = self.tmp / runner.PA_BLOCK_FILE
        files = [block, self.tmp / "validation/district_allocation_e181.json"]
        files.extend(self.tmp / "validation/district_allocation_e181" / (s["fips"] + ".json")
                     for s in self.release["states"])
        for path in files:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"synthetic")
        pin = runner.fingerprint(self.tmp, sorted(files), names=True)
        with patch.object(runner, "DISTRICT_HASH", pin), patch.object(runner, "PA_BLOCK_HASH", runner.digest(block)):
            self.assertEqual(runner.district_inputs(self.tmp, self.release)["files"], 52)
            block.write_bytes(b"different")
            with self.assertRaisesRegex(ValueError, "crosswalk differs"):
                runner.district_inputs(self.tmp, self.release)
            block.write_bytes(b"synthetic")
            files[-1].write_bytes(b"different")
            with self.assertRaisesRegex(ValueError, "allocation inputs differ"):
                runner.district_inputs(self.tmp, self.release)
            files[-1].unlink()
            with self.assertRaisesRegex(ValueError, "Missing file"):
                runner.district_inputs(self.tmp, self.release)

    def retry_example(self, *, legacy=False, interrupted=False):
        doc, profile, plan = synthetic_run(self.quant)
        profile.update(sensitivity_draws=1000,
                       phases=[{"phase": "load data", "ms": 1, "heap_mb": 1},
                               {"phase": "assemble and write output", "ms": 1, "heap_mb": 1}],
                       scenario_ms={"synthetic": 1}, total_ms=2, peak_rss_mb=1)
        s, q, _ = plan
        s.update(model_command="node cli/run.ts --state 99 --sensitivity skip", quantile_file_sha256="synthetic")
        q["run"] = {"full_run_sha256": "synthetic"}
        prior, fresh = self.tmp / "previous", self.tmp / "new"
        source = prior / "xx"
        source.mkdir(parents=True)
        fresh.mkdir()
        runner.write(source / "run_99.json", doc)
        runner.write(source / "profile_99.json", profile)
        receipt = runner.verify_output(source, plan, self.quant)
        receipt.update(state="XX", published_run_id="synthetic", published_command=s["model_command"],
                       reference_sha256="synthetic", published_file_sha256="synthetic")
        meta = dict(release={"example": True}, tables=[{"file": str(i)} for i in range(29)],
                    table_counts={"verified": 29}, district_inputs={"example": True})
        old = meta.copy()
        if legacy:
            old.pop("district_inputs")
            receipt.pop("profile_sha256")
        runner.write(source / "receipt.json", receipt)
        listed = {k: v for k, v in receipt.items() if k != "differences"}
        old.update(mode="replay", status="running" if interrupted else "failed",
                   states=[] if interrupted else [listed])
        runner.write(prior / "summary.json", old)
        return prior, fresh, meta, plan

    def run_retry_example(self, prior, fresh, meta, plan, expect_reuse, earlier=()):
        retries = [r for p in (*earlier, prior) if (r := runner.retry_source(p, meta)) is not None]
        before = {p.name: runner.digest(p) for p in (prior / "xx").iterdir()}
        with patch.object(runner.subprocess, "run", return_value=runner.subprocess.CompletedProcess([], 1)) as node:
            with contextlib.redirect_stdout(io.StringIO()):
                row = runner.run_state(plan, self.tmp, fresh, self.quant, retries)
            self.assertEqual(node.call_count, 0 if expect_reuse else 1)
        self.assertEqual(before, {p.name: runner.digest(p) for p in (prior / "xx").iterdir()})
        self.assertEqual(row["reused"], expect_reuse)
        if expect_reuse:
            self.assertEqual(row["quantiles"]["identical"], 22)
            self.assertEqual(row["previous_receipt_sha256"], before["receipt.json"])
            self.assertEqual(row["profile_sha256"], before["profile_99.json"])
        else:
            self.assertFalse((fresh / "xx/run_99.json").exists())

    def test_retry_prior_pass_without_launching_model(self):
        self.run_retry_example(*self.retry_example(), True)

    def test_retry_interrupted_summary_with_completed_state(self):
        self.run_retry_example(*self.retry_example(interrupted=True), True)

    def test_retry_legacy_pass_records_new_profile_hash(self):
        self.run_retry_example(*self.retry_example(legacy=True), True)

    def test_retry_uses_next_valid_source_after_corruption(self):
        args = self.retry_example()
        bad = self.tmp / "first"
        shutil.copytree(args[0], bad)
        (bad / "xx/run_99.json").write_text("{}")
        self.run_retry_example(*args, True, earlier=(bad,))

    def test_single_state_confirmation_needs_pa_and_pinned_inputs(self):
        prior, _, meta, _ = self.retry_example(legacy=True)
        path = prior / "summary.json"
        doc = runner.read(path) | dict(mode="single-state confirmation", status="passed",
                                      block_file_sha256=runner.PA_BLOCK_HASH,
                                      archive_manifest_sha256=runner.ORIGINAL_MANIFEST,
                                      sha256sums_sha256=runner.ORIGINAL_SUMS,
                                      archive_source_commit=runner.ORIGINAL_COMMIT)
        runner.write(path, doc)
        self.assertIsNone(runner.retry_source(prior, meta))
        doc["states"][0]["state"] = "PA"
        runner.write(path, doc)
        self.assertIsNotNone(runner.retry_source(prior, meta))
        for key in ("block_file_sha256", "archive_manifest_sha256", "sha256sums_sha256", "archive_source_commit"):
            runner.write(path, doc | {key: "modified"})
            self.assertIsNone(runner.retry_source(prior, meta))

    def test_retry_rejects_tampered_profile(self):
        args = self.retry_example()
        with (args[0] / "xx/profile_99.json").open("a") as out:
            out.write(" ")
        self.run_retry_example(*args, False)

    def test_retry_cannot_drop_new_profile_digest(self):
        args = self.retry_example(legacy=True, interrupted=True)
        rec = args[0] / "xx/receipt.json"
        runner.write(rec, runner.read(rec) | {"reused": False})
        self.run_retry_example(*args, False)

    def test_retry_rejects_incomplete_legacy_profile(self):
        args = self.retry_example(legacy=True)
        stats = args[0] / "xx/profile_99.json"
        runner.write(stats, runner.read(stats) | {"phases": []})
        self.run_retry_example(*args, False)

    def test_retry_rechecks_legacy_profile_identity(self):
        args = self.retry_example(legacy=True)
        stats = args[0] / "xx/profile_99.json"
        runner.write(stats, runner.read(stats) | {"draws": 1})
        self.run_retry_example(*args, False)

    def test_retry_rejects_tampered_full_file_outside_quantiles(self):
        args = self.retry_example()
        path = args[0] / "xx/run_99.json"
        runner.write(path, runner.read(path) | {"other": 1})
        self.run_retry_example(*args, False)

    def test_retry_rechecks_quantiles_even_with_updated_receipt_hash(self):
        args = self.retry_example(interrupted=True)
        path = args[0] / "xx/run_99.json"
        doc = runner.read(path)
        doc["baseline"]["counties"][0]["five_year_total"]["p10"] = 0
        runner.write(path, doc)
        rec = args[0] / "xx/receipt.json"
        runner.write(rec, runner.read(rec) | {"replay_file_sha256": runner.digest(path)})
        self.run_retry_example(*args, False)

    def test_retry_rejects_invalid_or_missing_receipt(self):
        args = self.retry_example()
        (args[0] / "xx/receipt.json").unlink()
        self.run_retry_example(*args, False)

    def test_retry_rejects_failed_state(self):
        args = self.retry_example(interrupted=True)
        rec = args[0] / "xx/receipt.json"
        runner.write(rec, runner.read(rec) | {"status": "failed"})
        self.run_retry_example(*args, False)

    def test_retry_rejects_disagreement_with_summary(self):
        args = self.retry_example()
        rec = args[0] / "xx/receipt.json"
        runner.write(rec, runner.read(rec) | {"extra": "unrecorded"})
        self.run_retry_example(*args, False)

    def test_retry_rejects_prior_table_or_district_drift(self):
        prior, _, meta, _ = self.retry_example()
        for key in ("tables", "district_inputs", "release"):
            self.assertIsNone(runner.retry_source(prior, meta | {key: "different"}))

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
