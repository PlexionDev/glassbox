"""Offline tests of the rebuilt tables, identifiers, absent cases and bad inputs."""
from collections import Counter
import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools import rebuild_publication as pub


class PublicationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.out = Path(cls.tmp.name) / "tables"
        cls.summary = pub.rebuild(pub.ROOT, cls.out)

    def rows(self, name):
        with (self.out / (name + ".csv")).open(encoding="utf-8", newline="") as f:
            yield from csv.DictReader(f)

    def test_all_source_values(self):
        self.assertEqual(self.summary["rows"], {"state": 303, "county": 18035, "district": 40711})
        self.assertEqual(self.summary["matched_quantiles"],
                         {"state": 5757, "county": 54105, "district": 122133})
        self.assertEqual(self.summary["differences"], 0)
        self.assertEqual(self.summary["runs"], 53)
        self.assertEqual(len(self.summary["input_sha256"]), 55)
        self.assertFalse(any("app-mt-" in f or "app/public/" in f
                             for f in self.summary["input_sha256"]))

    def test_offered_geographies(self):
        coverage = {r["state"]: r for r in self.rows("coverage")}
        self.assertEqual(len(coverage), 50)
        self.assertNotIn("MT", coverage)
        self.assertEqual({s: r["missing_benchmark"] for s, r in coverage.items()
                          if r["missing_benchmark"]}, {"CO": "tod", "OH": "tod"})
        self.assertEqual(coverage["NE"]["lower"], "0")
        self.assertEqual(coverage["DC"]["upper"], "0")
        self.assertEqual(coverage["PA"]["lower"], "203")
        self.assertEqual(coverage["PA"]["upper"], "50")
        for table, fields in [("state", ()), ("county", ("counties",)), ("district", ("lower", "upper"))]:
            counts = Counter((r["state"], r["scenario"]) for r in self.rows(table))
            for ab, row in coverage.items():
                n = sum(int(row[f]) for f in fields) if fields else 1
                for key in ("baseline", "adu", "middle", "tod", "fees", "parking"):
                    expected = 0 if ab in ("CO", "OH") and key == "tod" else n
                    self.assertEqual(counts[ab, key], expected, (ab, key, table))

    def test_pa_proposals_and_benchmark_are_distinct(self):
        pa = {r["scenario"]: r for r in self.rows("state") if r["state"] == "PA"}
        self.assertEqual(len(pa), 10)
        self.assertEqual(pa["parking"]["pa_bill"], "hb2155")
        self.assertEqual(pa["adu"]["run_id"], "d424139f12b9")
        self.assertEqual(pa["hb2186"]["run_id"], "71dffcf468e1")
        self.assertEqual([pa["hb2186"][q] for q in pub.v.HEADLINE], ["3872", "7501", "13477"])
        self.assertEqual(pa["baseline"]["measure"], "current_law_total")
        self.assertEqual(pa["hb2186"]["measure"], "increment_vs_baseline")

    def test_swapped_identifier_fails_independent_readback(self):
        states, defaults, _, docs, _ = pub.inputs(pub.ROOT)
        with TemporaryDirectory() as tmp:
            target = Path(tmp)
            for name in ("state.csv", "county.csv", "district.csv"):
                (target / name).write_bytes((self.out / name).read_bytes())
            path = target / "district.csv"
            before = path.read_bytes()
            after = before.replace(b"PA,42,lower,001,baseline,", b"PA,42,lower,002,baseline,", 1)
            self.assertNotEqual(before, after)
            path.write_bytes(after)
            with self.assertRaisesRegex(ValueError, "expected 002"):
                pub.audit(target, states, defaults, docs, self.summary["rows"])

    def test_source_tampering_is_rejected(self):
        original = Path.read_bytes
        def edit(path):
            content = original(path)
            return content + b" " if path.name == "app-ak-current.json" else content
        with patch.object(Path, "read_bytes", edit), self.assertRaisesRegex(ValueError, "SHA-256"):
            pub.inputs(pub.ROOT)

    def test_deterministic_rebuild(self):
        self.assertEqual(pub.check(pub.ROOT, self.out), self.summary)

    def test_existing_destination_preserved(self):
        with self.assertRaises(FileExistsError):
            pub.rebuild(pub.ROOT, self.out)


if __name__ == "__main__":
    unittest.main()
