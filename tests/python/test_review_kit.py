"""Run the review package outside the checkout with no third-party imports."""
from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile

from tools import review_kit as kit


class ReviewKit(unittest.TestCase):
    def test_independent_folder_and_changed_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / "review.zip"
            kit.build(archive)
            folder = root / "standalone"
            with zipfile.ZipFile(archive) as z:
                self.assertFalse(any(k.endswith(".parquet") or "sealed" in k or "holdout" in k
                                     for k in z.namelist()))
                z.extractall(folder)
            command = [sys.executable, "-BS", "verify.py"]
            subprocess.run(command, cwd=folder, check=True, capture_output=True)
            windows = folder / "evidence/national-windows.json"
            data = json.loads(windows.read_bytes())
            data["rows"][0]["actual"] += 100000
            windows.write_text(json.dumps(data), encoding="utf8")
            bad = subprocess.run(command, cwd=folder, capture_output=True, text=True)
            self.assertNotEqual(bad.returncode, 0)
            self.assertIn("Changed file evidence/national-windows.json", bad.stderr)
            # Recompute the file checksum to isolate the independent arithmetic check.
            manifest = folder / "checksums.json"
            checks = json.loads(manifest.read_bytes())
            checks["evidence/national-windows.json"] = kit.sha(windows)
            manifest.write_text(json.dumps(checks), encoding="utf8")
            changed = subprocess.run(command, cwd=folder, capture_output=True, text=True)
            self.assertNotEqual(changed.returncode, 0)
            self.assertIn("ValueError", changed.stderr)
            self.assertNotIn("Changed file", changed.stderr)
