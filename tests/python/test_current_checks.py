"""Check the actual saved release and fail on changed vintages, values or claims."""
import json
import unittest

from tools import current_checks as cc


class CurrentChecks(unittest.TestCase):
    def test_public_files_match_recomputation(self):
        cc.check()

    def test_forecast_identity(self):
        original = json.loads((cc.ROOT / "validation/repro/quantiles/pa.json").read_bytes())
        lines = (cc.ROOT / cc.LOG).read_text().splitlines()
        row = next(r for r in map(json.loads, lines) if r["year"] is None and
                   r["run_id"] == original["run"]["run_id"])
        args = row["state"], row["run_id"], row["forecast_q"]
        self.assertEqual(cc.forecast([row], *args), row["fixed"])
        for patch in (dict(years=[2027]), dict(due="2027-01"), dict(status="scored"),
                      dict(actual=0), dict(forecast_q=[0,0,0]), dict(run_id="different")):
            with self.subTest(change=patch), self.assertRaises(ValueError):
                cc.forecast([row | patch], *args)
        with self.assertRaises(ValueError):
            cc.forecast([row, row], *args)

    def test_district_drift_caught_even_with_identical_baseline(self):
        folder = cc.ROOT / "validation/repro/quantiles"
        doc = json.loads((folder / "pa.json").read_bytes())
        app = json.loads((folder / "app-pa-current.json").read_bytes())
        s = {"abbr": "PA", "run_id": doc["run"]["run_id"]}
        q = doc["figures"][cc.POINTER]["values"]
        data = {"run_id": app["run"]["run_id"], "q": {"baseline": [q[1], q[9], q[17]]}}
        cc.compare(doc, app, s, data)
        key = next(k for k in app["figures"] if "district" in k)
        del app["figures"][key]
        with self.assertRaises(ValueError):
            cc.compare(doc, app, s, data)

    def test_gaps_are_distinct_from_zero(self):
        national = json.loads((cc.BUNDLE / "current_checks.json").read_bytes())["national"]
        table = {r["abbr"]: r["q"] for r in national["states"]}
        self.assertEqual({k for k,v in table.items() if "tod" not in v}, {"OH","CO"})
        self.assertEqual(table["AL"]["tod"], [0,0,0])
        self.assertEqual(table["MS"]["tod"][1], 0)
        self.assertGreater(table["MS"]["tod"][2], 0)

    def test_trend_measures_and_cli_parity(self):
        saved = cc.historical(cc.ROOT)
        saved["currentParityOnly"]["NH"]["offlineRun"] = "platform dependent"
        cc.historical(cc.ROOT, saved)
        saved["rows"][0]["actual"] += 1
        with self.assertRaises(ValueError):
            cc.historical(cc.ROOT, saved)
