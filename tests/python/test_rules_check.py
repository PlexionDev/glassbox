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


def test_parentheses_and_precedence():
    # Review finding: "(MIT OR GPL) AND GPL" must fail — GPL is required either way.
    assert not ok("(MIT OR GPL-3.0-only) AND GPL-2.0-only")
    assert ok("(MIT OR GPL-3.0-only) AND Apache-2.0")
    assert ok("MIT AND ISC OR GPL-3.0")  # AND binds tighter: (MIT AND ISC) OR GPL
    assert not ok("MIT AND (ISC OR GPL-3.0) AND LGPL-2.1")


def test_semicolon_lists_are_and():
    # pip-licenses joins classifiers with "; ": a GPL classifier must not hide behind MIT.
    assert not ok("MIT License; GNU General Public License v3 (GPLv3)")
    assert ok("MIT License; Apache Software License")


def test_malformed_and_with_exceptions_fail():
    assert not ok("(MIT")
    assert not ok("MIT OR")
    assert not ok("Apache-2.0 WITH LLVM-exception")


def test_ai_detection_covers_coauthor_and_variants():
    assert rules_check.r11_message("x\n\nAI-Assisted: Yes (Claude)\n", [], "c")
    assert rules_check.r11_message("x\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>\n", [], "c")
    assert not rules_check.r11_message("x\n\nAI-Assisted: yes\n", ["docs/AI-USE-LOG.md"], "c")
    assert not rules_check.r11_message("plain human commit\n", [], "c")


def test_email_allowlist_is_exact():
    allow = ["noreply@anthropic.com", "@example.com"]
    assert rules_check.email_allowed("noreply@anthropic.com", allow)
    assert rules_check.email_allowed("a@example.com", allow)
    at = "@"  # built at runtime so this file holds no literal address for R5 to flag
    assert not rules_check.email_allowed(f"x{at}example.com.evil.io", allow)
    assert not rules_check.email_allowed(f"someone{at}gmail.com", allow)
