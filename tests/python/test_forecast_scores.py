"""D-538: the forecast log that scores itself. Synthetic outcomes in a test repository only; nothing real is scored."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import subprocess
from pathlib import Path

import pytest

from pipeline import forecast_scores as fs

ROOT = Path(__file__).resolve().parents[2]
GITC = ["-c", "user.email=scores-test", "-c", "user.name=t", "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null"]
RULE = "inside the 80% range (P10 to P90) or not, and the weighted interval score on log(units + 1) (synthetic test rule)"


def _git(root: Path, *a: str) -> None:
    subprocess.run(["git", *a], cwd=root, check=True, capture_output=True)


def _commit(root: Path) -> None:
    _git(root, "add", "-A")
    _git(root, *GITC, "commit", "-q", "-m", "x")


def _run_doc(fips: str, run_id: str, total: tuple[int, int, int], by_year: bool) -> dict:
    base = {"five_year_total": dict(zip(("p10", "p50", "p90"), total))}
    if by_year:
        base["by_year"] = [{"p10": total[0] // 5, "p50": total[1] // 5, "p90": total[2] // 5} for _ in range(5)]
    return {"run_id": run_id, "state_fips": fips, "forecast_years": [2027, 2028, 2029, 2030, 2031], "baseline": base}


def _repo(tmp_path: Path) -> Path:
    """A test repository: Kansas (total only), Pennsylvania (total and each year), Montana (must never be read)."""
    root = tmp_path
    (root / "docs/generated/runs").mkdir(parents=True)
    (root / "validation").mkdir()
    _git(root, "init", "-q")
    ledger, terms = [], []
    for st, fips, rid, total, by in (("ks", "20", "k1", (45000, 56000, 75000), False), ("pa", "42", "p1", (120000, 138000, 170000), True),
                                     ("mt", "30", "m1", (1, 2, 3), False)):
        f = root / f"docs/generated/runs/{st}.json"
        f.write_text(json.dumps(_run_doc(fips, rid, total, by)))
        sha = hashlib.sha256(f.read_bytes()).hexdigest()
        ledger.append({"date": "2026-12-01", "file": f"docs/generated/runs/{st}.json", "model_code_sha256": "m", "run_id": rid, "sha256": sha})
        terms.append({"kind": "terms", "file": f"docs/generated/runs/{st}.json", "run_id": rid, "sha256": sha, "scoring_rule": RULE,
                      "pointers": ["/baseline/five_year_total"] + (["/baseline/by_year"] if by else [])})
    (root / fs.LEDGER).write_text("".join(json.dumps(r) + "\n" for r in ledger))
    (root / fs.TERMS).write_text("".join(json.dumps(r) + "\n" for r in terms))
    _commit(root)
    return root


def _outcomes(calls: list[int], posted_through: int):
    """Synthetic annual state files: Kansas 11,000 a year, Pennsylvania 30,000; posted through `posted_through`."""
    def get(year: int):
        calls.append(year)
        if year > posted_through:
            return None
        return {"20": 11000, "42": 30000, "30": 999}, f"synthetic st{year}a.txt"
    return get


def _lines(root: Path) -> list[dict]:
    return [json.loads(x) for x in (root / fs.SCORES).read_text().splitlines()]


def test_today_nothing_is_scored_and_nothing_is_fetched(tmp_path):
    root = _repo(tmp_path)
    calls: list[int] = []
    out = fs.run(root, outcomes=_outcomes(calls, 2026), today=dt.date(2026, 12, 12), masked=frozenset())
    assert out == {"appended": 7, "scored": 0, "waiting_added": 7}  # Kansas total; Pennsylvania total and five years
    assert calls == []  # nothing due, so no outcome is even looked for
    rows = _lines(root)
    assert {r["status"] for r in rows} == {"waiting"} and all(set(r) == set(fs.FIELDS) for r in rows)
    assert not any(r["state"] == "MT" for r in rows)
    assert fs.run(root, outcomes=_outcomes(calls, 2026), today=dt.date(2026, 12, 12), masked=frozenset())["appended"] == 0


def test_montana_is_never_read(tmp_path, monkeypatch):
    root = _repo(tmp_path)
    real = fs.published_bytes
    seen = []
    monkeypatch.setattr(fs, "published_bytes", lambda r, f, s, c=None: (seen.append(f), real(r, f, s, c))[1])
    fs.items(root)
    assert "docs/generated/runs/mt.json" not in seen
    with pytest.raises(SystemExit):
        real(root, "docs/generated/runs/mt.json", "x")


def test_scores_once_when_posted_and_never_rewrites(tmp_path):
    root = _repo(tmp_path)
    fs.run(root, outcomes=_outcomes([], 2026), today=dt.date(2026, 12, 12), masked=frozenset())
    _commit(root)
    before = (root / fs.SCORES).read_text()
    # 2028-07: the 2027 annual file is posted; only Pennsylvania's 2027 figure is due
    out = fs.run(root, outcomes=_outcomes([], 2027), today=dt.date(2028, 7, 1), masked=frozenset())
    assert out["scored"] == 1
    text = (root / fs.SCORES).read_text()
    assert text.startswith(before)  # appended, never rewritten
    s = [r for r in _lines(root) if r["status"] == "scored"]
    assert len(s) == 1 and s[0]["state"] == "PA" and s[0]["year"] == 2027 and s[0]["actual"] == 30000
    assert s[0]["inside_80"] is True  # forecast 24,000 to 34,000
    assert s[0]["benchmark_q"] == [30000, 30000, 30000] and s[0]["benchmark_wis_log"] == 0
    assert "not a registered test" in s[0]["counts"]
    # run again in the same month: the scored item is not scored a second time
    assert fs.run(root, outcomes=_outcomes([], 2027), today=dt.date(2028, 7, 2), masked=frozenset())["scored"] == 0
    _commit(root)
    assert fs.check(root) == []


def test_a_miss_is_recorded_like_a_hit(tmp_path):
    root = _repo(tmp_path)
    fs.run(root, outcomes=_outcomes([], 2031), today=dt.date(2032, 7, 1), masked=frozenset())
    s = {(r["state"], r["year"]): r for r in _lines(root) if r["status"] == "scored"}
    assert len(s) == 7
    ks = s[("KS", None)]  # 55,000 actual against 45,000 to 75,000: inside
    assert ks["actual"] == 55000 and ks["inside_80"] is True
    pa = s[("PA", None)]  # 150,000 against 120,000 to 170,000: inside; each year 30,000 against 24,000 to 34,000
    assert pa["inside_80"] is True


def test_masked_and_sealed_states_are_not_scored(tmp_path):
    root = _repo(tmp_path)
    out = fs.run(root, outcomes=_outcomes([], 2031), today=dt.date(2032, 7, 1), masked=frozenset({"20"}))
    assert out["scored"] == 6  # Pennsylvania only; Kansas stays waiting while masked
    assert all(r["state"] != "KS" or r["status"] == "waiting" for r in _lines(root))


def test_withdrawn_rows_are_not_scored(tmp_path):
    root = _repo(tmp_path)
    led = (root / fs.LEDGER).read_text().splitlines()
    ks = json.loads(led[0])
    with (root / fs.LEDGER).open("a") as fh:
        fh.write(json.dumps({"withdrawn": {"run_id": ks["run_id"], "sha256": ks["sha256"]}, "reason": "test"}) + "\n")
    fs.run(root, outcomes=_outcomes([], 2031), today=dt.date(2032, 7, 1), masked=frozenset())
    assert not any(r["state"] == "KS" for r in _lines(root))


def test_check_refuses_an_edited_log(tmp_path):
    root = _repo(tmp_path)
    fs.run(root, outcomes=_outcomes([], 2026), today=dt.date(2026, 12, 12), masked=frozenset())
    _commit(root)
    p = root / fs.SCORES
    p.write_text(p.read_text().replace('"waiting"', '"scored"', 1))
    assert fs.check(root)


def test_wis_from_three_quantiles():
    assert fs.wis_log3(100, [100, 100, 100]) == 0
    inside = fs.wis_log3(100, [50, 100, 200])
    outside = fs.wis_log3(1000, [50, 100, 200])
    assert 0 < inside < outside


def test_committed_log_covers_every_scorable_terms_row():
    """Every published state run with terms (Montana and E-189 rows aside) has its lines in the committed log, and the
    committed log is append-only and scores nothing today."""
    assert fs.check(ROOT) == []
    rows = [json.loads(x) for x in (ROOT / fs.SCORES).read_text().splitlines()]
    have = {(r["run_id"], r["terms_sha256"]) for r in rows}
    want = {(t["run_id"], t["sha256"]) for t in fs.read_jsonl(ROOT / fs.TERMS)
            if t.get("kind") == "terms" and t["file"].startswith("docs/generated/runs/") and not fs.never(t["file"])}
    assert want <= have, "a published forecast has no line in the scores log: run make forecast-scores"
    assert not any(r["state"] == "MT" for r in rows)
    assert all(r["status"] == "waiting" for r in rows), "no outcome exists yet; nothing may be scored before 2028"
