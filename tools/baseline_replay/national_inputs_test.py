# SPDX-License-Identifier: Apache-2.0
"""Offline checks of the release manifest acceptance and rejection rules."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from national_inputs import REBUILD, verify_manifest


class ManifestTest(unittest.TestCase):
    def setUp(self):
        record = json.loads(Path("replication/archive_manifest.json").read_bytes())
        self.manifest = dict(record, source_commit=None, rebuild=REBUILD)

    def test_full_current_manifest(self):
        for commit in [None, "f" * 40]:
            doc = dict(self.manifest, source_commit=commit)
            actual, digest = verify_manifest(json.dumps(doc).encode())
            self.assertEqual(len(digest), 64)
            self.assertEqual(actual, {k: v for k, v in doc.items() if k not in {"source_commit", "rebuild"}})

    def test_bad_manifest_rejected(self):
        modified = deepcopy(self.manifest)
        modified["tables"][0]["sha256"] = "0" * 64
        for doc in [modified, dict(self.manifest, states=[]), dict(self.manifest, source_commit="x"),
                    dict(self.manifest, rebuild="unknown"), dict(self.manifest, other=1)]:
            with self.assertRaises(ValueError):
                verify_manifest(json.dumps(doc).encode())
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            verify_manifest(b'{"states":[],"states":[]}')


if __name__ == "__main__":
    unittest.main()
