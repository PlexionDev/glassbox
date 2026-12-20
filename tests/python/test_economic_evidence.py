"""Check D-532 interval arithmetic and D-542 sensitivity using released summaries only.

The offline rebuild must also match the report's saved bytes, including PA
reach. Run with make test or python3 -m unittest discover -s tests/python
-p test_economic_evidence.py from the repository root.
"""
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from tools import economic_evidence as evidence


def read(path):
    return json.loads((evidence.ROOT / path).read_bytes())


class IntervalTest(unittest.TestCase):
    def test_boundaries_and_symmetric_tail_penalty(self):
        forecast = {"p10": 20, "p50": 25, "p90": 40}
        for y in [20, 25, 40]:
            r = evidence.interval_parts(forecast, y)
            self.assertTrue(r["inside"])
            self.assertEqual((r["width"], r["penalty"], r["score"]), (20, 0, 20))
        for y, side in [(17, "below"), (43, "above")]:
            r = evidence.interval_parts(forecast, y)
            self.assertFalse(r["inside"])
            self.assertEqual((r["miss_side"], r["miss"], r["penalty"], r["score"]), (side, 3, 30, 50))

    def test_invalid_counts_and_reversed_range(self):
        with self.assertRaises(ValueError):
            evidence.interval_parts({"p10": 0, "p50": 1, "p90": 2}, -1)
        with self.assertRaises(ValueError):
            evidence.interval_parts({"p10": 3, "p50": 1, "p90": 2}, 1)

    def test_equal_weight_and_sign_do_not_depend_on_units(self):
        small = {"score": 5, "baseline_score": 10, "inside": True, "baseline_inside": True}
        large = {**small, "score": 2000, "baseline_score": 1000}
        self.assertEqual(evidence.summarize([small, large])["median_improvement_pct"], -25)
        self.assertEqual(evidence.improvement(small), 50)
        self.assertEqual(evidence.improvement(large), -100)


class ReportTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bundle = evidence.build()
        cls.hb, cls.sb = cls.bundle["bills"]

    def test_house_and_senate_host_lot_scope(self):
        doc = (evidence.ROOT / "docs/MODEL_AND_ASSUMPTIONS.md").read_text()
        self.assertIn("The published version 6 bill commands use detached host lots only and omit the house-size cap.", doc)
        for bill in self.bundle["bills"]:
            run = read(f"docs/generated/runs/pa_{bill['id']}.json")
            flags = run["reproduce"]["command"].split()
            self.assertEqual(flags[flags.index("--adu-headline") + 1], "all_types")
            self.assertFalse(any(a.startswith(("--adu-attached-lots", "--adu-size-cap")) for a in flags))
            self.assertEqual("--approval-clock" in flags, bill["id"] == "sb1346")
            for key in ("p10", "p50", "p90"):
                self.assertEqual(run["adu_all_types_scenario"]["increment_vs_baseline"]["five_year_total"][key],
                                 bill["published"][key])
        for meta in self.bundle["reach"]["runs"].values():
            self.assertNotIn("--adu-size-cap", meta["command"])
            self.assertNotIn("--adu-attached-lots", meta["command"])

    def test_kansas_distinguishes_approximation_and_rerun(self):
        value = self.bundle["borrowed"]
        self.assertEqual((value["estimated_reduction"], value["measured_reduction"]), (0.3381, 0.4706))
        data = read(evidence.VALUE)
        state = next(s for s in data["states"] if s["abbr"] == "KS")
        row = next(r for r in state["rows"] if r["choice"] == "adu")
        row["panel_basis"] = "different population"
        with self.assertRaisesRegex(ValueError, "Kansas input"):
            evidence.borrowed_input(data)

    def test_checked_in_report_matches_offline_rebuild(self):
        blob = evidence.render(self.bundle)
        self.assertEqual(blob, (evidence.ROOT / evidence.OUTPUT).read_bytes(),
                         "Regenerate with python3 -m tools.economic_evidence")
        self.assertEqual(self.bundle["reach"]["sources"][evidence.RUNS], self.bundle["sources"][evidence.RUNS])
        self.assertNotIn('"command"', json.dumps(self.bundle["bills"]))
        self.assertNotIn(b"file://", blob)

    def test_eight_cases_are_two_distinct_designs(self):
        summary = self.bundle["summary"]
        self.assertEqual([summary[k] for k in ("n", "inside", "wins", "ties", "losses")], [8, 6, 2, 1, 5])
        self.assertAlmostEqual(summary["median_improvement_pct"], -3.159457)
        self.assertEqual(summary["leave_one_out_median_pct"], [-6.284315, -0.034599])
        self.assertIsNone(summary["baseline_inside"])
        register, blind = self.bundle["by_outcome"]
        self.assertEqual((register["n"], register["inside"], register["baseline_inside"]), (6, 5, 5))
        self.assertLess(register["n"], self.bundle["design"]["register_minimum"])
        self.assertEqual((blind["n"], blind["inside"], blind["losses"]), (2, 1, 2))
        self.assertIsNone(blind["baseline_inside"])
        adu = next(x for x in self.bundle["by_family"] if x["label"] == "ADU")
        self.assertEqual((adu["n"], adu["wins"], adu["losses"]), (4, 2, 2))
        self.assertTrue(all(r["role"] in {"held_out", "blind"} for r in self.bundle["cases"]))

    def test_public_sources_alone_reproduce_the_exhibit(self):
        inputs = set(self.bundle["sources"]) | set(self.bundle["reach"]["sources"])
        # Only the published comparison register and score card are required
        # alongside the public sensitivity and app records.
        with TemporaryDirectory() as folder:
            root = Path(folder)
            for path in inputs:
                self.assertTrue(path in {evidence.CARD, evidence.RUNS, evidence.ARCHIVE, evidence.RECORD,
                                         "bills/definitions/sb1346.json"} or path.startswith(evidence.BUNDLES))
                self.assertNotIn("..", Path(path).parts)
                target = root / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes((evidence.ROOT / path).read_bytes())
            self.assertEqual(evidence.build(root), self.bundle)

    def test_no_effect_scores_use_public_ranges_or_published_blind_scores(self):
        inputs = list(map(read, [evidence.EVIDENCE, evidence.CARD, evidence.SCORECARD]))
        fresh = {c["case"]: c for c in inputs[1]["fresh_cases"]["cases"]}
        for row in self.bundle["cases"]:
            n = row["no_effect"]
            if row["case"] in fresh:
                self.assertIsNone(n)
                self.assertIsNone(row["baseline_inside"])
                scores = fresh[row["case"]]["benchmark_interval_scores_80"]
                self.assertEqual(scores["no_reform_baseline_distribution"], row["baseline_score"])
                continue
            self.assertEqual(evidence.interval_parts(n["forecast"], row["actual"])["score"], row["baseline_score"])
            self.assertEqual(n["inside"], row["baseline_inside"])
            self.assertIn(n["source"].split("#")[0], self.bundle["sources"])
        pairs = evidence.comparisons(evidence.ROOT, {})
        pairs["vt_act179_2020"][1]["p90"] += 1
        with self.assertRaisesRegex(ValueError, "no-effect score mismatch"):
            evidence.paired_cases(*inputs, pairs)
        scores = fresh["raleigh_missing_middle_2021"]["benchmark_interval_scores_80"]
        scores["no_reform_baseline_distribution"] += 1
        with self.assertRaisesRegex(ValueError, "no-reform distribution mismatch"):
            evidence.paired_cases(*inputs)

    def test_coverage_can_hide_a_worse_score(self):
        cases = {r["case"]: r for r in self.bundle["cases"]}
        hit = cases["grand_rapids_housing_now_2018"]
        self.assertTrue(hit["inside"])
        self.assertEqual((hit["width"], hit["penalty"], hit["baseline_score"]), (340, 0, 182))
        self.assertEqual(hit["result"], "loss")
        miss = cases["raleigh_missing_middle_2021"]
        self.assertEqual((miss["width"], miss["miss"], miss["penalty"]), (1530, 315, 3150))
        self.assertEqual((miss["score"], miss["baseline_score"], miss["difference"]), (4680, 1187, 3493))
        self.assertEqual(cases["ut_hb82_2021"]["penalty"], 49420)
        self.assertEqual(cases["fl_impact_fee_caps_2021"]["result"], "tie")
        self.assertEqual(cases["dc_zr16_adu_2016"]["improvement_pct"], 0.027676)

    def test_changed_released_score_and_repeated_case_are_rejected(self):
        display, card, scorecard = map(read, [evidence.EVIDENCE, evidence.CARD, evidence.SCORECARD])
        rows = display["calibration"]["rows"]
        row = next(r for r in rows if r["held_out"])
        row["range_score"] += 1
        with self.assertRaisesRegex(ValueError, "score or source mismatch"):
            evidence.paired_cases(display, card, scorecard)
        row["range_score"] -= 1
        rows.append(row)
        with self.assertRaisesRegex(ValueError, "repeated held-out case"):
            evidence.paired_cases(display, card, scorecard)

    def test_combinations_exclude_production_seeds_and_failures(self):
        for bill in (self.hb, self.sb):
            single, joint = bill["single"], bill["joint"]
            self.assertEqual(bill["planned"], 1 + len(bill["seed_medians"]) + single["planned"] + joint["planned"])
            self.assertEqual(bill["failed"], single["failed"] + joint["failed"])
            self.assertEqual(bill["done"], 1 + len(bill["seed_medians"]) + single["done"] + joint["done"])
            self.assertEqual(joint["max_run"]["forecast"]["p50"], joint["max"])
        self.assertEqual(self.hb["single"], {"planned": 8, "done": 8, "failed": 0, "min": 7299, "max": 9027})
        self.assertEqual(self.sb["single"], {"planned": 8, "done": 7, "failed": 1, "min": 7080, "max": 8748})
        for bill, counts in [(self.hb, (31, 12, 1, 12)), (self.sb, (15, 7, 0, 3))]:
            self.assertEqual(tuple(bill["joint"][k] for k in ("done", "within_10pct", "below_single_min",
                                                             "above_single_max")), counts)
        failed, = [s for s in self.sb["one_at_a_time"] if s["forecast"] is None]
        self.assertEqual(failed["factor"], "sb1346_big_cities")
        self.assertIsNone(failed["delta"])
        self.assertEqual(self.sb["failed"], self.bundle["reach"]["spread"]["included_failed"])

    def test_joint_changes_need_not_add(self):
        joint = self.sb["joint"]
        # The largest Senate median combines three changes, each observed alone.
        self.assertEqual(joint["max"] - self.sb["published"]["p50"] - (1479 - 121 + 261), 829)
        self.assertEqual(joint["nonadditivity"], {"min": -835, "max": 829, "median_abs": 26})
        self.assertEqual(self.hb["joint"]["nonadditivity"], {"min": -865, "max": 1069, "median_abs": 49})

    def test_invalid_single_change_fails_closed(self):
        detail = read(evidence.RUNS)["headlines"]["hb2186"]
        headline = next(r for r in read(evidence.SPREAD)["headlines"] if r["id"] == "hb2186")
        row = next(r for r in detail["rows"] if r["kind"] == "one_at_a_time")
        row["choices"].update(adu_noise_sd="0.74", adu_transfer_split="0.25")
        with self.assertRaisesRegex(ValueError, "single change"):
            evidence.bill_sensitivity("hb2186", detail, headline)
