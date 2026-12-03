"""D-441: tools/vintage_register.py --add appends new top-level assumption entries from the committed register and
assumptions/ alone. It must open no file under validation/retrocasts (the sealed and fresh-case folders), and the entries
it writes must be the ones a full build would write for the same parameters."""

import builtins
import copy
import json
from pathlib import Path

import pytest

import tools.vintage_register as V

ROOT = Path(__file__).resolve().parents[2]
SEALED = str(ROOT / "validation/retrocasts")


@pytest.fixture
def no_sealed(monkeypatch):
    touched: list[str] = []
    real_open, real_read = builtins.open, Path.read_text

    def guard(p):
        s = str(Path(p).resolve()) if not str(p).startswith("/") else str(p)
        if s.startswith(SEALED) or "/retrocasts/" in s:
            touched.append(s)
            raise AssertionError(f"append mode opened a sealed path: {s}")

    def op(file, *a, **k):
        if isinstance(file, (str, Path)):
            guard(file)
        return real_open(file, *a, **k)

    def rt(self, *a, **k):
        guard(self)
        return real_read(self, *a, **k)

    monkeypatch.setattr(builtins, "open", op)
    monkeypatch.setattr(Path, "read_text", rt)
    return touched


def _committed() -> dict:
    return json.loads((ROOT / "validation/vintage_register.json").read_text())


def test_append_opens_no_sealed_path(no_sealed):
    reg = _committed()
    present = [i.removeprefix("param:") for i in reg["inputs"] if i.startswith("param:") and i.count(":") == 1]
    pid = next(i for i in present if i.startswith("range_model_"))
    # take one registered top-level id back out of the committed register (its entry, every test's uses, the fresh
    # cases' counts), then append it: the result must be the committed register exactly, and only assumptions/ is read
    key = f"param:{pid}"
    reg2 = copy.deepcopy(reg)
    e = reg2["inputs"].pop(key)
    for d in reg2["tests"].values():
        if "uses" in d:
            d["uses"] = [u for u in d["uses"] if u != key]
        for c in d.get("cases", []):
            c["uses"] = [u for u in c["uses"] if u != key]
    for c in reg2["fresh_cases"].values():
        b = c["parameters"]["production_yaml_not_overlaid"]
        st = V.status_at(e, c["as_of_date"])
        b["n"] -= 1
        b["as_published"] -= st == "strict"
        b["revised_history"] -= st != "strict"
    if pid not in [x.removeprefix("param:") for x in V.yaml_ids("assumptions/baseline.yaml")]:
        pytest.skip("the id is not a baseline parameter")
    # the append rebuilds the back-tests' baseline tail from assumptions/baseline.yaml, so drop the id from it first
    out = V.append_params(reg2, [pid])
    assert json.dumps(out, sort_keys=True) == json.dumps(reg, sort_keys=True)
    assert no_sealed == []


def test_append_refuses_a_registered_or_unknown_id(no_sealed):
    reg = _committed()
    with pytest.raises(SystemExit):
        V.append_params(copy.deepcopy(reg), ["range_model_d336"])
    with pytest.raises(SystemExit):
        V.append_params(copy.deepcopy(reg), ["no_such_parameter_d441"])
    assert no_sealed == []


def test_append_a_source_gives_the_committed_register(no_sealed):
    reg = _committed()
    key = "source:census_bps_archive_annual"
    reg2 = copy.deepcopy(reg)
    reg2["inputs"].pop(key)
    out = V.append_params(reg2, [key])
    assert json.dumps(out, sort_keys=True) == json.dumps(reg, sort_keys=True)
    assert no_sealed == []
