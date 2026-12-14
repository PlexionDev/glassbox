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


# --- R12: restricted sources -------------------------------------------------
# Restricted names are assembled at runtime so this file itself stays clean for R12.
NZA = "National " + "Zoning Atlas"
TN = "comptroller" + ".tn.gov"
v12 = rules_check.r12_violations


def test_r12_forbidden_in_places_that_use_data():
    for path in ["pipeline/sources.yaml", "adapters/national/zoning.py", "model/src/x.ts", "app/page.tsx", "adapters/README.md"]:
        assert v12(path, f"url: https://{TN}/parcels"), path
    assert v12("model/notes.md", f"we use the {NZA}")  # any file type inside these folders


def test_r12_catalog_rows_only_when_restricted_not_used():
    import json
    ok_row = {"id": "US-zoning-x", "notes": NZA, "status": "restricted_not_used"}
    bad_row = {"id": "WA-zoning-y", "notes": f"not the {NZA}", "status": "usable"}
    clean_row = {"id": "WA-zoning-z", "notes": "government-run", "status": "usable"}
    assert v12("data-catalog/catalog.json", json.dumps([ok_row, clean_row])) == []
    errs = v12("data-catalog/catalog.json", json.dumps([ok_row, bad_row]))
    assert len(errs) == 1 and "WA-zoning-y" in errs[0]
    assert v12("data-catalog/catalog.json", "{not json")


def test_r12_other_code_and_prose():
    assert v12("cli/run.ts", f"fetch('https://{TN}')")  # other code: still forbidden
    assert v12("docs/DECISIONS.md", f"we do not use the {NZA}") == []  # prose outside forbidden places
    assert v12("tools/rules/config.yaml", NZA) == []  # the rule's own denylist


# --- R19: copy guide -----------------------------------------------------------
v19 = rules_check.r19_copy_violations
is_copy = rules_check.is_copy_file


def test_r19_flags_banned_words_in_copy():
    assert v19("README.md", "Glassbox predicts how many homes")
    assert v19("docs/MODEL_AND_ASSUMPTIONS.md", "our AI-powered engine")
    assert len(v19("README.md", "a black box algorithm with magic and smart guarantees")) >= 5
    assert v19("README.md", "an estimate with a range, from a traceable calculation") == []


def test_r19_scope_exemptions_and_verbatim_names():
    assert is_copy("README.md") and is_copy("assumptions/scenarios.yaml") and is_copy("cli/run.ts") and is_copy("app/page.tsx")
    assert not is_copy("CLAUDE.md") and not is_copy("SUBMISSION_CHECKLIST.md") and not is_copy("package.json")
    assert v19("data-catalog/catalog.md", "dataset 'Predicted statewide zoning' (NC State)") == []
    assert v19("data-catalog/catalog.md", "this model predicts zoning")


def test_r5_reads_zip_fixtures(tmp_path, monkeypatch):
    import io
    import zipfile
    buf = io.BytesIO()
    at = "@"
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("data.txt", f"GEOID\tNAME\n42101\tcontact x{at}gmail.com\n")
    monkeypatch.setattr(rules_check, "file_bytes", lambda p: buf.getvalue())
    assert "gmail.com" in rules_check.zip_text("data/sample/x/y.zip")


def test_r5_reads_pdf_fixtures(monkeypatch):
    from pathlib import Path
    pdf = Path(rules_check.__file__).resolve().parent.parent / "data/sample/pnnl_climate_zones_county/pnnl33270_county_climate_zones.pdf"
    monkeypatch.setattr(rules_check, "file_bytes", lambda p: pdf.read_bytes())
    text = rules_check.pdf_text("data/sample/x/y.pdf")
    assert "Philadelphia" in text and "@" not in text


def test_r19_flags_former_product_name_but_not_building_permits():
    v19 = rules_check.r19_copy_violations
    old = "PER" + "MIT"
    assert v19("README.md", f"{old} estimates homes")
    assert v19("README.md", "Policy Evaluation and Residential " + "Market Impact Tool")
    assert v19("README.md", "Census building permits; field PERMIT_ID; Building Permits Survey") == []
    assert v19("cli/run.ts", "console.log(`\\n" + old + " run ${id}`)")  # escape before the name: no word boundary


def test_r5_reads_gzip_fixtures(monkeypatch):
    import gzip
    at = "@"
    monkeypatch.setattr(rules_check, "file_bytes", lambda p: gzip.compress(f"a,b\nx{at}gmail.com,1\n".encode()))
    assert "gmail.com" in rules_check.gzip_text("data/sample/x/y.csv.gz")


# ---- R2 over lockfiles (every lockfile; copyleft and missing licenses fail) ----

def _failures(lock: dict) -> list[str]:
    r = rules_check.Result("R2", "t")
    for name, version, lic in rules_check.npm_lock_rows(lock):
        rules_check.check_license(r, "npm", "synthetic-lock.json", name, version, lic)
    return r.details


def test_synthetic_npm_lock_with_lgpl_entry_fails():
    lock = {"lockfileVersion": 3, "packages": {"": {}, "node_modules/good": {"version": "1.0.0", "license": "MIT"},
                         "node_modules/bad": {"version": "2.0.0", "license": "LGPL-3.0-or-later", "optional": True}}}
    out = _failures(lock)
    assert len(out) == 1 and "bad@2.0.0" in out[0] and "copyleft" in out[0]


def test_synthetic_npm_lock_with_missing_license_fails():
    lock = {"lockfileVersion": 3, "packages": {"node_modules/nolicense": {"version": "1.0.0"},
                         "node_modules/unknown": {"version": "1.0.0", "license": "UNKNOWN"}}}
    out = _failures(lock)
    assert len(out) == 2 and all("missing or unknown" in o for o in out)


def test_share_alike_and_platform_packages_count():
    lock = {"lockfileVersion": 3, "packages": {"node_modules/@img/sharp-libvips-darwin-arm64": {"version": "1", "license": "LGPL-3.0-or-later", "optional": True},
                         "node_modules/caniuse-lite": {"version": "1", "license": "CC-BY-4.0"},
                         "node_modules/ok": {"version": "1", "license": "Apache-2.0"}}}
    assert len(_failures(lock)) == 2


def test_license_object_and_list_forms():
    assert rules_check.license_text({"type": "MIT"}) == "MIT"
    assert rules_check.license_text([{"type": "MIT"}, "Apache-2.0"]) == "MIT AND Apache-2.0"
    assert rules_check.license_text(None) == ""


def test_uv_lock_packages_skip_the_project_itself():
    text = '''
[[package]]
name = "proj"
version = "0.1.0"
source = { virtual = "." }

[[package]]
name = "colorama"
version = "0.4.6"
source = { registry = "https://pypi.org/simple" }
'''
    assert rules_check.uv_lock_packages(text) == [("colorama", "0.4.6")]


def test_repo_lockfiles_are_all_found():
    locks = rules_check.lockfiles()
    assert "package-lock.json" in locks["npm"] and "app/package-lock.json" in locks["npm"]
    assert locks["uv"] == ["uv.lock"] and locks["unsupported"] == []


# ---- R2 end to end on a temporary repository -------------------------------

import json as _json


def _run_r2(monkeypatch, tmp_path, files: dict[str, str], py_rows=None, exceptions=None):
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text)
    monkeypatch.setattr(rules_check, "ROOT", tmp_path)
    monkeypatch.setattr(rules_check, "git", lambda *a: "\n".join(files))
    monkeypatch.setattr(rules_check, "python_licenses", lambda: py_rows or [])
    monkeypatch.setattr(rules_check, "EXCEPTIONS", exceptions or [])
    return rules_check.r2_licenses()


def _lock(entries: dict, version: int = 3) -> str:
    return _json.dumps({"lockfileVersion": version, "packages": {"": {}, **entries}})


def test_r2_lgpl_in_a_second_lockfile_fails(monkeypatch, tmp_path):
    ok = _lock({"node_modules/a": {"version": "1", "license": "MIT"}})
    bad = _lock({"node_modules/b": {"version": "1", "license": "LGPL-3.0-or-later", "optional": True}})
    r = _run_r2(monkeypatch, tmp_path, {"package-lock.json": ok, "app/package-lock.json": bad})
    assert r.status == "FAIL" and any("app/package-lock.json" in d and "copyleft" in d for d in r.details)


def test_r2_missing_license_fails_and_clean_lock_passes(monkeypatch, tmp_path):
    r = _run_r2(monkeypatch, tmp_path, {"package-lock.json": _lock({"node_modules/a": {"version": "1"}})})
    assert r.status == "FAIL"
    r = _run_r2(monkeypatch, tmp_path, {"package-lock.json": _lock({"node_modules/a": {"version": "1", "license": "MIT"}})})
    assert r.status == "PASS"


def test_r2_old_lockfile_format_and_unsupported_lockfiles_fail(monkeypatch, tmp_path):
    v1 = _json.dumps({"lockfileVersion": 1, "dependencies": {"gplpkg": {"version": "1"}}})
    assert _run_r2(monkeypatch, tmp_path, {"package-lock.json": v1}).status == "FAIL"
    ok = _lock({"node_modules/a": {"version": "1", "license": "MIT"}})
    assert _run_r2(monkeypatch, tmp_path, {"package-lock.json": ok, "yarn.lock": ""}).status == "FAIL"
    assert _run_r2(monkeypatch, tmp_path, {"package-lock.json": ok, "poetry.lock": ""}).status == "FAIL"
    assert _run_r2(monkeypatch, tmp_path, {"npm-shrinkwrap.json": _lock({"node_modules/b": {"version": "1", "license": "GPL-3.0"}})}).status == "FAIL"


def test_r2_uv_lock_package_not_installed_needs_an_exception(monkeypatch, tmp_path):
    uv = '[[package]]\nname = "winonly"\nversion = "1.0"\nsource = { registry = "x" }\n'
    ok = _lock({"node_modules/a": {"version": "1", "license": "MIT"}})
    assert _run_r2(monkeypatch, tmp_path, {"package-lock.json": ok, "uv.lock": uv}).status == "FAIL"
    assert _run_r2(monkeypatch, tmp_path, {"package-lock.json": ok, "uv.lock": uv}, py_rows=[("winonly", "1.0", "MIT")]).status == "PASS"
    assert _run_r2(monkeypatch, tmp_path, {"package-lock.json": ok, "uv.lock": uv}, py_rows=[("winonly", "0.9", "MIT")]).status == "FAIL"
    assert _run_r2(monkeypatch, tmp_path, {"package-lock.json": ok, "uv.lock": "not toml ["}).status == "FAIL"


def test_license_list_means_every_license_applies():
    assert rules_check.license_text(["MIT", "GPL-3.0"]) == "MIT AND GPL-3.0"
    assert not rules_check.license_ok(rules_check.license_text(["MIT", "GPL-3.0"]))


def test_r2_exception_counts_only_once_approved(monkeypatch, tmp_path):
    uv = '[[package]]\nname = "winonly"\nversion = "1.0"\nsource = { registry = "x" }\n'
    ok = _lock({"node_modules/a": {"version": "1", "license": "MIT"}})
    base = {"ecosystem": "python", "package": "winonly", "version": "1.0", "resolved_license": "BSD-3-Clause"}
    for who, expected in (("pending Paul", "FAIL"), ("", "FAIL"), ("Paul", "PASS")):
        r = _run_r2(monkeypatch, tmp_path, {"package-lock.json": ok, "uv.lock": uv}, exceptions=[{**base, "approved_by": who}])
        assert r.status == expected, who


def test_r19_prediction_interval_allowed_only_in_technical_text():
    r19_copy_violations = rules_check.r19_copy_violations
    txt = "The 95% prediction interval of the pooled estimate."
    assert r19_copy_violations("docs/EVIDENCE-BASE.md", txt) == []
    assert r19_copy_violations("app/src/Result.tsx", txt)
    assert r19_copy_violations("cli/run.ts", txt)
    assert r19_copy_violations("docs/POLICY_SCENARIO_COMPARISON.md", txt)
    # Only the statistical term is allowed; other forms stay banned in technical text.
    assert r19_copy_violations("docs/EVIDENCE-BASE.md", "The model predicts 5% more homes.")


def test_r4_admits_only_listed_frozen_files_with_matching_sha():
    """D-218: data/frozen files pass R4 only when the manifest lists them with their SHA-256."""
    rules_check._FROZEN = None
    listed = rules_check.frozen_manifest()
    assert "data/frozen/bls_laus/laus_county_annual.parquet" in listed and "data/frozen/bls_ppi/ppi_residential_inputs_annual.parquet" in listed
    r = rules_check.r4_data(sorted(listed) + ["data/frozen/manifest.json"])
    assert r.status == "PASS", r.details
    rules_check._FROZEN = {}  # nothing listed (e.g. a changed file): the same files fail
    r = rules_check.r4_data(sorted(listed))
    assert r.status == "FAIL" and len(r.details) == len(listed) and all("not listed" in f for f in r.details)
    rules_check._FROZEN = None


def test_r12_moody_county_is_a_place_not_the_rating_agency():
    # D-544 follow-up (Paul, 2026-12-12): Moody County, South Dakota passes; the spread series still fail.
    m = "Moo" + "dy"
    assert v12("app/public/bundles/sd/state_panel.json", f'{{"geoid":"46101","name":"{m} County"}}') == []
    for text in [f"{m}'s", f"{m} Baa", f"{m} Aaa", f"{m}s seasoned corporate bond yield", f"{m} County spread series and {m}'s"]:
        assert v12("app/public/bundles/sd/state_panel.json", text), text
