"""Keeping current (LAW-MOTOR-BUILD.md §3e, L9; D-199): schedule, mandatory re-check, demotion, diffs and history."""

from __future__ import annotations

import copy
import json
import subprocess
from pathlib import Path

import pytest

from pipeline.law import access, repull

HERE = Path(__file__).resolve().parent
FIX = HERE.parents[2] / "packages" / "law" / "fixtures" / "nh" / "snapshot_fixture.json"


def _snap(date: str) -> dict:
    s = json.loads(FIX.read_text())
    s["snapshot_date"] = date
    return s


def test_config_is_a_schedule_not_a_daemon():
    cfg = repull.load_config()
    assert cfg["interval_days"] >= 1 and "cron" in cfg["note"] and "none is installed" in cfg["note"]
    for path in (HERE.parents[2] / ".github").rglob("*.y*ml") if (HERE.parents[2] / ".github").exists() else []:
        assert "law-repull" not in path.read_text(), f"{path}: no scheduled job is created (coordinator, L9)"


def test_due_by_interval(tmp_path, monkeypatch):
    monkeypatch.setattr(repull, "LAW", tmp_path)
    (tmp_path / "nh").mkdir()
    (tmp_path / "nh" / "latest.json").write_text(json.dumps({"snapshot_date": "2026-10-01"}))
    j = {"abbr": "NH"}
    assert repull.due(j, {"interval_days": 30, "interval_days_by_jurisdiction": {"NH": 14}}, "2026-10-15")
    assert not repull.due(j, {"interval_days": 30}, "2026-10-15")
    assert repull.due({"abbr": "AK"}, {"interval_days": 30}, "2026-10-15"), "never acquired: due"


def test_diff_reports_changed_sections_and_bills():
    old, new = _snap("2026-10-18"), _snap("2026-11-18")
    new["records"]["statute_section"][0]["text_sha256"] = "0" * 64
    new["records"]["statute_section"].pop()
    b = new["records"]["bill"][0]
    b["versions"].append({**b["versions"][0], "version": "Passed the House (HA)"})
    b["status_history"].append({"version": None, "action": "11/01/2026 House: Committee Report"})
    d = repull.diff(old, new)
    assert d["sections"]["changed"] == [old["records"]["statute_section"][0]["id"]]
    assert d["sections"]["removed"] == [old["records"]["statute_section"][-1]["id"]]
    assert d["bills"]["changed"][0]["versions_added"] == ["Passed the House (HA)"] and len(d["bills"]["changed"][0]["status_added"]) == 1
    md = repull.diff_markdown(d)
    assert "2026-10-18 to 2026-11-18" in md and "Sections changed" in md


def test_history_keeps_every_dated_snapshot(tmp_path, monkeypatch):
    monkeypatch.setattr(repull, "LAW", tmp_path)
    for date in ("2026-10-18", "2026-11-18"):
        repull.write_snapshot("nh", date, _snap(date))
    h = repull.history("nh")
    assert [r["snapshot_date"] for r in h["snapshots"]] == ["2026-10-18", "2026-11-18"] and h["latest"] == "2026-11-18"
    assert (tmp_path / "nh" / "2026-10-18" / "snapshot.json").exists(), "an older snapshot is kept"


class _Gate:
    def __init__(self, robots: dict, terms_changed: bool = False, home: str = '<a href="/terms">Terms of use</a>'):
        self.robots_text, self._robots, self._terms, self.home = {}, robots, terms_changed, home

    def check(self, src):
        if self._terms:
            raise self._terms if isinstance(self._terms, Exception) else access.TermsChanged(f"{src['id']}: terms changed")
        for h in src["hosts"]:
            self.robots_text[h] = self._robots.get(h, "")
        return {}

    def fetch(self, src_id, url, retries=1, getter=None):
        return self.home.encode()


@pytest.fixture(autouse=True)
def _policy_store(tmp_path, monkeypatch):
    monkeypatch.setattr(repull, "POLICY_LINKS", tmp_path / "policy_links.json")


def test_recheck_demotes_on_changed_robots_terms_or_ai_rule():
    src = {"id": "nh_gc", "hosts": ["gc.nh.gov"], "robots_reviewed": [{"host": "gc.nh.gov", "sha256": access.sha256_text("User-agent: *\nCrawl-delay: 11\n")}]}
    doc = {"sources": [src]}
    j = {"abbr": "NH", "adapter": "nh"}
    urls = ["https://gc.nh.gov/rsa/html/LXIV/674/674-mrg.htm"]
    assert repull.recheck(j, doc, _Gate({"gc.nh.gov": "User-agent: *\nCrawl-delay: 11\n"}), urls) == []
    changed = repull.recheck(j, doc, _Gate({"gc.nh.gov": "User-agent: *\nCrawl-delay: 20\n"}), urls)
    assert changed and "robots.txt of gc.nh.gov changed since review" in changed[0]
    assert "terms changed" in repull.recheck(j, doc, _Gate({}, terms_changed=True), urls)[0]
    ai = "User-agent: *\nCrawl-delay: 11\n\nUser-agent: ClaudeBot\nDisallow: /\n"
    src2 = {**src, "robots_reviewed": [{"host": "gc.nh.gov", "sha256": access.sha256_text(ai)}]}
    assert any("AI-agent rule" in r for r in repull.recheck(j, {"sources": [src2]}, _Gate({"gc.nh.gov": ai}), urls))


def test_a_demoted_snapshot_is_limited_with_its_reason_and_passes_the_snapshot_checks(tmp_path):
    prev = _snap("2026-10-18")
    d = repull.demoted_snapshot({"abbr": "NH"}, prev, "2026-11-18", ["robots.txt of gc.nh.gov changed since review"])
    assert d["coverage"]["tier"] == "limited" and d["coverage"]["demoted"]["from_tier"] == prev["coverage"]["tier"]
    assert all("demoted on 2026-11-18" in v["note"] for v in d["coverage"]["items"].values())
    p = tmp_path / "s.json"
    p.write_text(json.dumps(d))
    root = HERE.parents[2]
    out = subprocess.run(["node", str(root / "packages/law/src/cli.ts"), "snapshot", str(p)], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr + out.stdout


def test_recheck_fails_closed_and_separates_failures_from_changes():
    from pipeline import bandwidth
    j = {"abbr": "NH", "adapter": "nh"}
    no_hash = {"id": "nh_gc", "hosts": ["gc.nh.gov", "new.gc.nh.gov"], "robots_reviewed": [{"host": "gc.nh.gov", "sha256": access.sha256_text("")}]}
    r = repull.recheck(j, {"sources": [no_hash]}, _Gate({}), [])
    assert any("new.gc.nh.gov has no reviewed hash" in x for x in r), "a host with no reviewed hash demotes (fail closed)"

    class Boom(_Gate):
        def __init__(self, exc):
            super().__init__({})
            self.exc = exc

        def check(self, src):
            raise self.exc
    src = {"id": "nh_gc", "hosts": ["gc.nh.gov"], "robots_reviewed": []}
    with pytest.raises(bandwidth.BandwidthStop):
        repull.recheck(j, {"sources": [src]}, Boom(bandwidth.AcquisitionPaused("budget reached")), [])
    with pytest.raises(repull.RecheckFailed):
        repull.recheck(j, {"sources": [src]}, Boom(RuntimeError("robots.txt: HTTP 503")), [])
    with pytest.raises(repull.RecheckFailed):
        repull.recheck(j, {"sources": [src]}, Boom(OSError("timed out")), [])


def test_history_is_never_overwritten_and_repeated_demotions_keep_the_original_tier(tmp_path, monkeypatch):
    monkeypatch.setattr(repull, "LAW", tmp_path)
    repull.write_snapshot("nh", "2026-10-18", _snap("2026-10-18"))
    with pytest.raises(FileExistsError):
        repull.write_snapshot("nh", "2026-10-18", _snap("2026-10-18"))
    prev = _snap("2026-10-18")
    d1 = repull.demoted_snapshot({"abbr": "NH"}, prev, "2026-11-18", ["terms changed"])
    d2 = repull.demoted_snapshot({"abbr": "NH"}, d1, "2026-12-18", ["terms changed"])
    assert d2["coverage"]["demoted"]["from_tier"] == prev["coverage"]["tier"] and d2["coverage"]["demoted"]["previous_snapshot"] == "2026-10-18"
    assert repull.diff(prev, d1)["sections"]["removed"] == [] and "Demotion" in repull.diff_markdown(repull.diff(prev, d1))


def test_diff_reports_removed_versions_status_fields_headings_rules_and_reach():
    old, new = _snap("2026-10-18"), _snap("2026-11-18")
    b = old["records"]["bill"][0]
    b["versions"].append({**b["versions"][0], "version": "Old version"})
    b["status_history"].append({"version": None, "action": "an entry later withdrawn"})
    new["records"]["bill"][0]["title"] = "a new title"
    new["records"]["statute_section"][0]["heading"] = "Renamed"
    new["records"]["drafting_rule"][0]["value"] = "changed"
    new["records"]["reach"].pop()
    d = repull.diff(old, new)
    c = d["bills"]["changed"][0]
    assert c["versions_removed"] == ["Old version"] and c["status_removed"] and c["fields_changed"] == ["title"]
    assert d["sections"]["heading_changed"] == [old["records"]["statute_section"][0]["id"]]
    assert d["drafting_rules"]["changed"] == [old["records"]["drafting_rule"][0]["id"]] and d["reach"]["removed"] == [old["records"]["reach"][-1]["id"]]


def test_trailing_heading_keeps_closing_cross_references():
    from pipeline.law import guard
    assert guard.clean("(e) Filing a certificate of amendment pursuant to\nNRS 278.473 .").endswith("NRS 278.473 .")
    assert guard.clean("A term has the meaning ascribed to it in\nKRS 100.111.").endswith("KRS 100.111.")
    assert guard.clean("197.065 Matters.\n(1) Text here.\nADVISORY COMMITTEES") == "197.065 Matters.\n(1) Text here."


def test_recheck_with_no_source_fails():
    with pytest.raises(repull.RecheckFailed):
        repull.recheck({"abbr": "ZZ", "adapter": "generic", "source": "none"}, {"sources": []}, _Gate({}), [])


def test_recheck_scans_the_home_page_policy_links_and_demotes_on_change():
    """D-201: the first pass records each host's policy links; a link added or removed later demotes."""
    src = {"id": "nh_gc", "hosts": ["gc.nh.gov"], "robots_reviewed": [{"host": "gc.nh.gov", "sha256": access.sha256_text("")}]}
    j, doc = {"abbr": "NH", "adapter": "nh"}, {"sources": [src]}
    notes: list[str] = []
    assert repull.recheck(j, doc, _Gate({}), [], record=True, notes=notes) == [] and "recorded (first scan)" in notes[0]
    assert repull.recheck(j, doc, _Gate({}), [], record=True) == []
    moved = _Gate({}, home='<a href="/legal/terms-2027">Terms of use</a> <a href="/privacy">Privacy policy</a>')
    r = repull.recheck(j, doc, moved, [], record=True)
    assert r and "policy links on https://gc.nh.gov/ changed" in r[0] and "Privacy policy -> https://gc.nh.gov/privacy" in r[0]
    assert repull.policy_links('<a href="/about">About</a><a href="https://x.gov/copyright">Copyright</a>', "https://x.gov/") == ["Copyright -> https://x.gov/copyright"]


def test_unreadable_terms_demote_the_source():
    src = {"id": "nh_gc", "hosts": ["gc.nh.gov"], "robots_reviewed": [{"host": "gc.nh.gov", "sha256": access.sha256_text("")}]}
    r = repull.recheck({"abbr": "NH", "adapter": "nh"}, {"sources": [src]}, _Gate({}, terms_changed=access.TermsUnreadable("nh_gc: terms unreadable (HTTP 404)")), [])
    assert r and r[0].startswith("terms unreadable")


def test_policy_scan_fails_closed_on_redirects_robots_and_ai_signals():
    """D-201 review: a home page that cannot be scanned never lets the re-pull through silently."""
    src = {"id": "nh_gc", "hosts": ["gc.nh.gov"], "robots_reviewed": [{"host": "gc.nh.gov", "sha256": access.sha256_text("")}]}
    j, doc = {"abbr": "NH", "adapter": "nh"}, {"sources": [src]}

    class G(_Gate):
        def __init__(self, answers):
            super().__init__({})
            self.answers = answers

        def fetch(self, src_id, url, retries=1, getter=None):
            a = self.answers[url]
            if isinstance(a, Exception):
                raise a
            return a.encode()
    same = G({"https://gc.nh.gov/": PermissionError("https://gc.nh.gov/: redirected to /home; not followed"), "https://gc.nh.gov/home": '<a href="/terms">Terms</a>'})
    assert repull.recheck(j, doc, same, [], record=True) == [], "one same-host redirect is followed"
    off = G({"https://gc.nh.gov/": PermissionError("https://gc.nh.gov/: redirected to https://other.gov/; not followed")})
    with pytest.raises(repull.RecheckFailed):
        repull.recheck(j, doc, off, [], record=True)
    ai = G({"https://gc.nh.gov/": PermissionError("https://gc.nh.gov/: AI-agent rule: robots meta tag 'noai'")})
    assert any("AI or text-and-data-mining reservation" in r for r in repull.recheck(j, doc, ai, [], record=True))
    robots = G({"https://gc.nh.gov/": PermissionError("https://gc.nh.gov/: disallowed by robots.txt for the project User-Agent")})
    assert any("home page not scannable" in r for r in repull.recheck(j, doc, robots, [], record=True))
    excused = {**src, "policy_scan_exceptions": [{"host": "gc.nh.gov", "reason": "reviewed 2026-10-19: policy pages linked from the terms page"}]}
    assert repull.recheck(j, {"sources": [excused]}, robots, [], record=True) == []


def test_a_dated_folder_with_a_snapshot_is_never_re_acquired(tmp_path):
    from pipeline.law.pa import refuse_existing
    refuse_existing(tmp_path)
    (tmp_path / "snapshot.json").write_text("{}")
    with pytest.raises(FileExistsError, match="never re-acquired in place"):
        refuse_existing(tmp_path)


def test_a_policy_scan_exception_excuses_only_a_robots_refusal():
    src = {"id": "nh_gc", "hosts": ["gc.nh.gov"], "robots_reviewed": [{"host": "gc.nh.gov", "sha256": access.sha256_text("")}],
           "policy_scan_exceptions": [{"host": "gc.nh.gov", "reason": "reviewed"}]}

    class G(_Gate):
        def fetch(self, src_id, url, retries=1, getter=None):
            raise PermissionError(f"{url}: AI-agent rule: X-Robots-Tag 'noai'")
    assert any("AI or text-and-data-mining reservation" in r for r in repull.recheck({"abbr": "NH", "adapter": "nh"}, {"sources": [src]}, G({}), [], record=True))


@pytest.mark.parametrize("message", [
    "https://gc.nh.gov/: robots text of gc.nh.gov not kept in this run",
    "https://gc.nh.gov/: robots.txt of gc.nh.gov not checked in this run",
    "https://gc.nh.gov/: host gc.nh.gov is not one of nh_gc's hosts ['x']",
    "https://gc.nh.gov/: redirected to https://other.gov/; not followed",
])
def test_a_policy_scan_exception_never_excuses_a_gate_failure_or_redirect(message):
    """D-201: with a reviewed exception present, only a robots.txt refusal is excused; any other refusal yields a reason
    to demote or a failed re-check, never a note."""
    src = {"id": "nh_gc", "hosts": ["gc.nh.gov"], "robots_reviewed": [{"host": "gc.nh.gov", "sha256": access.sha256_text("")}],
           "policy_scan_exceptions": [{"host": "gc.nh.gov", "reason": "reviewed"}]}

    class G(_Gate):
        def fetch(self, src_id, url, retries=1, getter=None):
            raise PermissionError(message)
    notes: list[str] = []
    try:
        reasons = repull.recheck({"abbr": "NH", "adapter": "nh"}, {"sources": [src]}, G({}), [], record=True, notes=notes)
    except repull.RecheckFailed:
        reasons = ["failed"]
    assert reasons, message
    assert not any("reviewed exception" in n for n in notes), message
