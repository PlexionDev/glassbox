"""Released records and synthetic failure cases, no live downloads or outcome scoring."""
import json
import unittest

from tools import policy_diagnostics as policy


class PolicyDiagnostics(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = policy.build(policy.ROOT)

    def test_proxy_cohort_and_limit(self):
        k1 = self.report["price_benchmark"]
        self.assertEqual((k1["n"], k1["distinct_papers"]), (4, 3))
        self.assertEqual((k1["min"], k1["median"], k1["max"]), (2.2, 3.85, 9.5))
        self.assertEqual(self.report["evidence_limit"]["eligible_episodes"], 0)
        self.assertEqual(self.report["evidence_limit"]["minimum"]["held_out_episodes"], 8)
        self.assertEqual({r["bin"]: r["coverage_80"] for r in self.report["historical_baseline_only"]["rows"]},
                         {"under 20": 0.397, "urban": 0.614})

    def test_independent_response_reconstruction(self):
        for state, expected in {"pa": (0.53, 1.42, 2.78), "nh": (0.53, 1.41, 2.76),
                                "ri": (0.53, 1.42, 2.77)}.items():
            record = self.report["states"][state]
            self.assertIs(record["published_response_matches"], None if state == "ri" else True)
            calc = record["fee_response_reconstructed"]
            self.assertEqual(calc["draws"], 5000)
            self.assertEqual(tuple(calc["range"][k] for k in policy.LEVELS), expected)
            self.assertTrue(record["median_below_lowest_price_estimate"])
            self.assertFalse(record["range_includes_price_median"])
            self.assertNotIn("replay", record)

    def test_same_cut_and_different_cost_bases(self):
        row = self.report["states"]["pa"]["same_half_cut"]
        self.assertEqual((row["benchmark_added_median"], row["pooled_local_added_median"]), (10193, 2031))
        self.assertEqual((row["difference_of_medians"], row["percent_change_of_medians"]), (-8162, -80.07))

    def test_stability_and_direction(self):
        def outcome(sigma):
            return policy.response(230075, 0.215, 0.2, 0.45, sigma)

        self.assertGreater(outcome(0.29), outcome(0.57))
        self.assertGreater(outcome(0.57), outcome(1.2))
        self.assertGreater(outcome(1.2), 0)
        self.assertAlmostEqual(outcome(0.57), 1.60, places=2)
        curve = {"sigma_0.29": 50, "sigma_0.57": 30, "sigma_1.2": 10}
        rows = {policy.FEE: {"saving_per_home": 25000, "decisive_assumption": {"five_year_total_p50_at": curve}}}
        self.assertEqual(policy.mechanisms(rows)["added_units_by_fixed_sigma"], curve)
        curve["sigma_0.57"] = 55
        with self.assertRaisesRegex(ValueError, "decline"):
            policy.mechanisms(rows)

    def test_wrong_model_or_duplicate_scenario_is_rejected(self):
        run = json.loads((policy.ROOT / "docs/generated/runs/nh.json").read_bytes())
        run["scenarios"].reverse()
        self.assertEqual(policy.extract(run, "nh", False)[1], self.report["states"]["nh"]["published_statewide"])
        run["scenarios"].append(run["scenarios"][0])
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            policy.extract(run, "nh", False)
        run["reproduce"]["model_code_sha256"] = "earlier version"
        with self.assertRaisesRegex(ValueError, "identity"):
            policy.extract(run, "nh", False)

    def test_bad_distributions(self):
        for v in (True, -1, 3, float("nan")):
            with self.assertRaisesRegex(ValueError, "reversed"):
                policy.span({"p10": 0, "p50": v, "p90": 2})


if __name__ == "__main__":
    unittest.main()
