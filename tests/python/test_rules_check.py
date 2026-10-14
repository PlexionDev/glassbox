"""Tests for the Rules Gate's license evaluator (tools/rules_check.py, R2)."""

import importlib.util
import sys
from pathlib import Path

spec = importlib.util.spec_from_file_location("rules_check", Path("tools/rules_check.py"))
rules_check = importlib.util.module_from_spec(spec)
sys.modules["rules_check"] = rules_check  # dataclasses need the module registered
spec.loader.exec_module(rules_check)
ok = rules_check.license_ok


def test_allowed_spdx_ids_pass():
    for lic in ["MIT", "Apache-2.0", "BSD-3-Clause", "ISC", "0BSD"]:
        assert ok(lic), lic


def test_classifier_aliases_pass():
    assert ok("MIT License")
    assert ok("Apache Software License")


def test_copyleft_and_public_domain_fail():
    for lic in ["GPL-3.0", "LGPL-2.1", "AGPL-3.0", "MPL-2.0", "EUPL-1.2", "CC0-1.0", "Unlicense", "BUSL-1.1"]:
        assert not ok(lic), lic


def test_unknown_or_ambiguous_fail():
    assert not ok("")
    assert not ok("UNKNOWN")
    assert not ok("BSD License")  # ambiguous: could be the 4-clause license


def test_or_needs_one_allowed_option():
    assert ok("Apache-2.0 OR BSD-2-Clause")
    assert ok("(MIT OR CC0-1.0)")
    assert not ok("GPL-2.0 OR LGPL-2.1")


def test_and_needs_every_part_allowed():
    assert ok("MIT AND ISC")
    assert not ok("MIT AND CC-BY-3.0")
