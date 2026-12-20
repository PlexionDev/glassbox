"""The offline, original-input and publication checks have different success criteria."""
import copy
import json
from pathlib import Path
import tempfile
import unittest

from tools import replay_publication as review, verify_release as release


class ReplayPublication(unittest.TestCase):
    def test_all_inputs_are_accounted_for(self):
        r = review.audit()
        self.assertEqual(r, review.recorded())
        self.assertEqual(len(r["runs"]), 53)
        self.assertEqual(r["table_quantiles"], dict(state=5757, county=54105, district=122133))
        self.assertEqual(r["full_quantiles"], 204661)
        self.assertEqual(sum(r["runs"][k]["matched_quantiles"] for k in review.BILLS), 23684)
        self.assertEqual(sum(r["runs"][k]["exported_rows"] for k in review.BILLS), 963)
        self.assertNotEqual(r["runs"]["pa"]["command_id"], r["runs"]["pa"]["app_id"])

    def test_reject_incomplete_or_duplicate_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            for rows in ([], [{"state": "PA"}] * 2, [{"state": "CT"}]):
                with self.assertRaisesRegex(ValueError, "Missing or duplicate"):
                    review.check_receipts(path, {"pa": None}, rows, "state")
            (path / "pa").mkdir()
            (path / "pa/receipt.json").write_text('{"state":"PA","status":"failed"}')
            with self.assertRaisesRegex(ValueError, "receipt differs"):
                review.check_receipts(path, {"pa": None}, [{"state": "PA", "status": "passed"}], "state")

    def test_geography_and_range_guards(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "data"
            review.pub.rebuild(review.ROOT, root)
            groups = review.rows_by_run(root)
        counts = review.check_ranges(groups)
        self.assertEqual(counts["ordered_rows"], 59049)
        self.assertEqual(counts["local_values_bounded"], 176238)
        self.assertEqual(counts["counties_unchanged"], 65)
        self.assertEqual(review.check_controls(groups)["unchanged_current_law"], 2937)
        row = next(r for t, _, r in groups["sb1346"] if t == "county" and r["area_id"] == "42001")
        original = row["p90"]
        for bad, message in (("99999999", "exceeds"), ("-1", "negative"), (str(int(original)+1), "two-city")):
            row["p90"] = bad
            with self.assertRaisesRegex(ValueError, message):
                review.check_ranges(groups)
        row["p90"] = original
        self.assertEqual(review.check_ranges(groups), counts)

    def test_reject_corrupt_headline_or_array(self):
        row = dict(full_run_pointer="/regions/0/value", p10="10", p50="12", p90="15")
        doc = {"regions": [{"value": {"p10":10,"p50":12,"p90":15,"quantiles":{"p10":10,"p50":12,"p90":15}}}]}
        cell = review.resolve(doc,row["full_run_pointer"])
        fields = ["p10","p50","p90"]
        review.check_cell(cell,row,fields)
        for patch in ({"p50":13}, {"quantiles":{"p10":10,"p50":13,"p90":15}}):
            with self.assertRaises(ValueError):
                review.check_cell(cell | patch,row,fields)
        with self.assertRaises(ValueError):
            review.check_cell(cell,row | {"p90":"13"},fields)

    def test_failed_run_cannot_produce_a_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "summary.json").write_text('{"status":"failed"}')
            with self.assertRaisesRegex(ValueError, "successful national"):
                review.audit(folder, folder)
            with self.assertRaisesRegex(ValueError, "both output"):
                review.audit(folder)

    def test_matching_replay_requires_every_window_and_input(self):
        reference = json.loads((release.TREND / "national-windows.json").read_bytes())
        data = copy.deepcopy(reference)
        release.check_windows(data,reference)
        with self.assertRaisesRegex(ValueError, "manifest"):
            release.check_windows(data,reference,"changed")
        data["rows"][0]["p50"] += 1
        with self.assertRaises(ValueError):
            release.check_windows(data,reference)
        data = copy.deepcopy(reference)
        data["sha256"]["tables/permits_county_annual.parquet"] = "changed"
        with self.assertRaises(ValueError):
            release.check_windows(data,reference)
        data["rows"].pop()
        with self.assertRaises(ValueError):
            release.check_windows(data,reference)
