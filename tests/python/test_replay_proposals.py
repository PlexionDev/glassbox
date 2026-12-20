"""Test the Pennsylvania replay controls from the published references only."""
from collections import Counter
from copy import deepcopy
import unittest

from tools import replay_proposals as pa


class ProposalReplayTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        def read(name):
            path = pa.ROOT / name
            if pa.national.digest(path) != pa.PINS[name]:
                raise ValueError(f"Reference changed at {name}")
            return pa.national.read(path)

        records = {r["path"]: r for r in read(pa.RECORD)["runs"]}
        cls.inputs = {
            bill: (records[f"outputs/app-runs/pa-{bill}/run_42.json"],
                   read(f"validation/repro/quantiles/app-pa-{bill}.json"),
                   read(f"docs/generated/runs/pa_{bill}.json"))
            for bill in pa.BILLS}

    def test_full_references_and_publication_subset(self):
        total = 0
        for bill, data in self.inputs.items():
            state, ref, rep = pa.plan(bill, *data)
            self.assertEqual(rep["command"], pa.quant.LIVE_PREFIX + state["model_command"])
            self.assertEqual(rep["settings"], {"status": "production"})
            total += sum(map(len, pa.quant.ungroup(ref["figures"]).values()))
            cells = pa.selected(bill, ref["figures"])
            self.assertEqual(Counter(k[0] for k in cells), {"state": 19, "county": 201, "house": 609, "senate": 150})
            ptr = ("/scenarios/1" if bill == "hb2185" else "/adu_all_types_scenario")
            self.assertEqual(cells["state", "42", "p50"][0], ptr + "/increment_vs_baseline/five_year_total")
        self.assertEqual(total, 23684)

    def test_cannot_drop_geographic_exclusions_even_if_both_commands_change(self):
        record, ref, doc = deepcopy(self.inputs["sb1346"])
        for r in (record["reproduce"], ref["run"], doc["reproduce"]):
            r["command"] = r["command"].replace(" --exclude-places 4260000:42101,4261000:42003", "")
        with self.assertRaisesRegex(ValueError, "app reference"):
            pa.plan("sb1346", record, ref, doc)

    def test_wrong_identity_model_or_data(self):
        for field in ("run_id", "model_code_sha256", "full_run_sha256"):
            record, ref, doc = deepcopy(self.inputs["hb2186"])
            ref["run"][field] = "changed"
            with self.assertRaisesRegex(ValueError, "app reference"):
                pa.plan("hb2186", record, ref, doc)
        record, ref, doc = deepcopy(self.inputs["hb2185"])
        record["reproduce"]["data_versions"][0]["table_sha256"] = "changed"
        with self.assertRaisesRegex(ValueError, "inputs differ"):
            pa.plan("hb2185", record, ref, doc)

    def test_missing_district_fails(self):
        groups = deepcopy(self.inputs["sb1346"][1]["figures"])
        row = groups["/district_increments/upper/*/homes_added_five_year/adu_all_types/homes_added_five_year"]
        for key in ("name", "index", "values"):
            row[key].pop()
        with self.assertRaisesRegex(ValueError, "geography"):
            pa.selected("sb1346", groups)


if __name__ == "__main__":
    unittest.main()
