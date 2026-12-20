"""Verify the full publication, then alter local copies to prove wrong joins and gaps fail.

The test inputs are the committed publication files read by tools.verify_published.
No data downloads, model runs, or edits to the original files are needed.
"""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools import verify_published as check


class PublishedTests(unittest.TestCase):
    def test_publication(self):
        result = check.verify(check.ROOT)
        self.assertEqual(result["unavailable"], ["CO/tod", "OH/tod"])
        self.assertEqual(result["counts"], {
            "jurisdictions": 50, "runs": 53, "baselines": 50,
            "state_choices": 251, "unavailable_choices": 2, "separate_lines": 9,
            "county_baselines": 2950, "top_county_rows": 1220,
            "legislatures": 49, "districts": 6625, "district_state_totals": 240,
            "district_rows": 32134, "district_rows_not_reached": 4705,
            "detached_rows": 475, "detached_unavailable": 31,
            "workspace_county_rows": 536, "workspace_district_rows": 2024,
        })

    def test_unpublished_stops_before_runs(self):
        original = Path.read_bytes
        opened = []

        def track(path):
            opened.append(path.name)
            return original(path)

        with patch.object(Path, "read_bytes", track):
            with self.assertRaisesRegex(ValueError, "outside the published set"):
                check.verify(check.ROOT, "XX")
        self.assertEqual(opened, [check.PINS.name, "bundles.config.json"])

    def test_single_state_deterministic(self):
        wy = check.verify(check.ROOT, "wy")
        self.assertEqual(wy, check.verify(check.ROOT, "WY"))
        self.assertEqual(wy["run_ids"], {"WY": {"current": "577d714aa6ea"}})
        self.assertEqual(wy["counts"]["district_rows"], 465)

    def tamper(self, state, path, change, expected):
        # Only the production allowlist selects inputs. Keep each change isolated.
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in check.verify(check.ROOT, state)["file_sha256"]:
                target = root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes((check.ROOT / name).read_bytes())
            target = root / path
            doc = json.loads(target.read_bytes())
            change(doc)
            target.write_text(json.dumps(doc), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, expected):
                check.verify(root, state)

    def test_district_pointer(self):
        def change(doc):
            details = doc["detail"]["house"]
            details["001"]["adu"]["source"] = details["002"]["adu"]["source"]
        self.tamper("WY", "app/public/bundles/wy/districts/draws.json", change, "house 001 adu pointer")

    def test_swap_preserves_totals(self):
        def change(doc):
            rows = doc["districts"]["house"]
            rows["001"], rows["002"] = rows["002"], rows["001"]
        self.tamper("WY", "app/public/bundles/wy/districts/draws.json", change, "house 001")

    def test_missing_district(self):
        def change(doc):
            del doc["districts"]["house"]["001"]
        self.tamper("WY", "app/public/bundles/wy/districts/draws.json", change, "house districts")

    def test_false_does_not_equal_zero(self):
        def change(doc):
            doc["districts"]["house"]["001"]["adu"]["p10"] = False
        self.tamper("WY", "app/public/bundles/wy/districts/draws.json", change, "non-integer")

    def test_scenario_substitution(self):
        def change(doc):
            doc["choices"][0]["scenario"] = "parking_benchmark"
        self.tamper("WY", "app/public/bundles/wy/answers.json", change, "adu scenario")

    def test_wrong_upper_bound(self):
        def change(doc):
            doc["choices"][0]["conditions"]["typical"]["five_year"]["p90"] += 1
        self.tamper("WY", "app/public/bundles/wy/answers.json", change, "adu /scenarios/0")

    def test_wrong_inner_quantile(self):
        def change(doc):
            doc["context"]["baseline_five_year"]["quantiles"]["p65"] += 1
        self.tamper("WY", "app/public/bundles/wy/answers.json", change, "baseline P05")

    def test_unavailable_is_not_zero(self):
        def change(doc):
            tod = next(x for x in doc["choices"] if x["id"] == "tod")
            tod["conditions"]["typical"] = {"five_year": {"p10": 0, "p50": 0, "p90": 0}}
        self.tamper("CO", "app/public/bundles/co/answers.json", change, "explicitly unavailable")

    def test_pa_workspace_run_substitution(self):
        def change(doc):
            row = doc["districts"]["house"]["100"]["policy"]["sb1346"]
            row["added_five_year"]["typical"]["run"] = "hb2186"
        self.tamper("PA", "app/public/bundles/pa/workspace.json", change, "house 100 sb1346 run")

    def test_county_pointer(self):
        def change(doc):
            rows = doc["baseline"]["counties"]
            rows[0]["five_year"]["ptr"] = rows[1]["five_year"]["ptr"]
        self.tamper("WY", "app/public/bundles/wy/state_panel.json", change, "county 56001 pointer")

    def test_wrong_run_id(self):
        def change(doc):
            doc["runs"]["current"]["run_id"] = "wrong"
        self.tamper("WY", "app/public/bundles/wy/answers.json", change, "run ID")

    def test_bad_recorded_check(self):
        def change(doc):
            doc["per_draw_check"]["passed"] = False
        self.tamper("WY", "app/public/bundles/wy/districts/draws.json", change, "per-draw check")

    def test_modified_source(self):
        def change(doc):
            doc["figures"][check.BASE]["values"][1] += 1
        self.tamper("WY", "validation/repro/quantiles/app-wy-current.json", change, "SHA-256")

    def test_modified_record(self):
        def change(doc):
            row = next(x for x in doc["runs"] if x["run_id"] == "577d714aa6ea")
            row["sha256"] = "0" * 64
        self.tamper("WY", check.RECORDS, change, "SHA-256")


if __name__ == "__main__":
    unittest.main()
