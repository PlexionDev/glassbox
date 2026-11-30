"""Every file under tests/fixtures/ and data/sample/ is tracked by git (D-442): a fixture a test opens but git ignores or never added
passes in the author's tree and fails on a fresh clone."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.skipif(shutil.which("git") is None or not (ROOT / ".git").exists(), reason="not a git checkout")
def test_every_fixture_file_is_tracked():
    out = subprocess.run(["git", "ls-files", "--others", "--exclude-standard", "--", "tests/fixtures", "data/sample"], cwd=ROOT,
                         capture_output=True, text=True, check=True).stdout.split()
    ignored = subprocess.run(["git", "ls-files", "--others", "--ignored", "--exclude-standard", "--", "tests/fixtures", "data/sample"], cwd=ROOT,
                             capture_output=True, text=True, check=True).stdout.split()
    ignored = [p for p in ignored if "__pycache__" not in p and not p.endswith(".pyc")]
    assert out == [] and ignored == [], f"untracked fixture files: {out + ignored}"
