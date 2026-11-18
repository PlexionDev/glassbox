"""D-428: every registration file under validation/registrations has a row in the experiment log (validation/experiments.json
and its rendered docs/EXPERIMENTS.md) that shows its current state: a scored result (a committed result file) is never
shown as pending, and the row carries the result's verdict word. Reads committed records only."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from pipeline import experiments as X

ROOT = Path(__file__).resolve().parents[2]
REG = ROOT / "validation/registrations"


def _registrations() -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for f in sorted(REG.glob("*.json")):
        exp = json.loads(f.read_text()).get("experiment")
        m = re.fullmatch(r"(e\d{3})_registration(?:_amendment_\d+)?\.json", f.name)
        assert m, f"unexpected file name {f.name}"
        eid = exp or f"E-{m.group(1)[1:]}"
        assert eid == f"E-{m.group(1)[1:]}", f"{f.name} names {exp}"
        out.setdefault(eid, []).append(f.relative_to(ROOT).as_posix())
    return out


def _verdict(eid: str) -> str | None:
    """The verdict word of a committed result file, if the experiment has been scored."""
    n = eid[2:]
    for p in (ROOT / f"validation/accuracy/e{n}/result.json", ROOT / f"validation/accuracy/e{n}_result.json"):
        if p.exists():
            d = json.loads(p.read_text())
            r = d.get("readings") or {}
            v = r.get("result") or r.get("primary") or d.get("verdict") or d.get("result")
            assert isinstance(v, str), f"{p}: no verdict word"
            return v
    return None


REGS = _registrations()


def test_there_are_registrations():
    assert {"E-192", "E-194", "E-196"} <= set(REGS)


@pytest.mark.parametrize("eid", sorted(REGS))
def test_registration_has_a_current_row(eid):
    rows = {r["id"]: r for r in X.load()["experiments"]}
    assert eid in rows, f"{eid} is registered ({REGS[eid][0]}) but has no row in validation/experiments.json"
    row = rows[eid]
    verdict = _verdict(eid)
    if verdict is not None:
        assert row.get("decision") not in (None, "pending"), f"{eid} has a committed result ({verdict}) but its row says pending"
        text = f"{row.get('decision', '')} {row.get('note', '')}"
        assert verdict.lower() in text.lower(), f"{eid}: the row does not state the result's verdict ({verdict})"
    doc = (ROOT / "docs/EXPERIMENTS.md").read_text()
    line = next((x for x in doc.splitlines() if x.startswith(f"| {eid} |")), None)
    assert line is not None, f"{eid} missing from docs/EXPERIMENTS.md (rerun pipeline.experiments render)"
    decision = row.get("decision", "pending")
    assert f"| {decision}" in line, f"{eid}: docs/EXPERIMENTS.md does not show the decision {decision!r}"


def test_rendered_log_is_current(tmp_path, monkeypatch):
    monkeypatch.setattr(X, "DOC", tmp_path / "EXPERIMENTS.md")
    X.render()
    assert (tmp_path / "EXPERIMENTS.md").read_text() == (ROOT / "docs/EXPERIMENTS.md").read_text()
