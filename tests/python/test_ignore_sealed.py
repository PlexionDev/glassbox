"""The repo-root .ignore (read by ripgrep and similar search tools) covers every path the seal and lock guards protect.

Paths come from the guards' own constants (pipeline/sealed.py SEALED_FILE, pipeline/crossval.py LOCK_FILE); the
Spokane and Montana reserve seals are entries of the sealed county-years file, applied through pipeline/sealed.py.
No protected file is opened, listed or hashed here.
"""

from __future__ import annotations

import re
from fnmatch import fnmatch
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _guard_paths() -> list[str]:
    from pipeline import sealed
    out = [sealed.SEALED_FILE.relative_to(ROOT).as_posix()]
    src = (ROOT / "pipeline/crossval.py").read_text()  # the constant, read from source (no import side effects)
    m = re.search(r'^LOCK_FILE\s*=\s*ROOT\s*/\s*"([^"]+)"', src, re.M)
    assert m, "pipeline/crossval.py LOCK_FILE not found"
    out.append(m.group(1))
    return out


def _patterns() -> list[str]:
    lines = (ROOT / ".ignore").read_text().splitlines()
    return [ln.strip() for ln in lines if ln.strip() and not ln.lstrip().startswith("#")]


def _covered(path: str, pats: list[str]) -> bool:
    for p in pats:
        if p.startswith("!"):
            continue
        q = p.lstrip("/")
        if q == path or fnmatch(path, q) or (q.endswith("/") and path.startswith(q)):
            return True
    return False


def test_ignore_covers_every_guarded_path():
    pats = _patterns()
    assert not any(p.startswith("!") for p in pats), "no re-include lines in .ignore"
    for p in _guard_paths():
        assert _covered(p, pats), f".ignore does not cover {p}"


def test_guard_paths_are_the_expected_ones():
    assert set(_guard_paths()) == {"validation/sealed_county_years.json", "validation/locked_test_set.json"}
