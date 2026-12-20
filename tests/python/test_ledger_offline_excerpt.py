"""An excerpt may be all a fresh checkout has, even for a short act (Colorado SB25-002)."""

import json
import shutil

import pytest
import yaml

from bills import law_ledger as L
from bills import ledger_states as S


@pytest.fixture
def offline(tmp_path, monkeypatch):
    law_id = "CO-SB25-002-2025"
    law = next(x for x in yaml.safe_load((L.RULES / "co.yaml").read_text())["laws"] if x["id"] == law_id)
    ledger = L.LEDGER / "co.json"
    row = next(x for x in json.loads(ledger.read_text())["laws"] if x["id"] == law_id)
    source = row["source"]
    manifest = S.STATE_MANIFESTS / "co.json"
    for path in (ledger, manifest, L.ROOT / source["text_path"], L.ROOT / "tools/rules/config.yaml"):
        local = tmp_path / path.relative_to(L.ROOT)
        local.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, local)
    monkeypatch.setattr(L, "ROOT", tmp_path)
    monkeypatch.setattr(L, "LEDGER", tmp_path / "bills/ledger")
    monkeypatch.setattr(L, "SOURCES", tmp_path / "bills/sources")
    monkeypatch.setattr(S, "STATE_MANIFESTS", L.SOURCES / "ledger_states")

    def read():
        return L._state_text_record("co", law["text"], None, [q["quote"] for q in law["quotes"]], law_id)

    return read, row, S.manifest("co")["texts"][law["text"]]


def test_short_act_rebuilds_the_same_citations_without_the_raw_text(offline):
    read, row, record = offline
    assert record["lines"] < L.LONG_TEXT_LINES
    assert not (L.ROOT / record["raw_text"]).exists()
    src = read()
    assert src == row["source"]
    text = L._text(src["text_path"], src["text_sha256"])
    for q in row["quotes"]:
        assert L.locate(text, q["citation"]["quote"], row["id"]) == q["citation"]


def test_altered_short_excerpt_is_rejected(offline):
    read, row, _ = offline
    path = L.ROOT / row["source"]["text_path"]
    path.write_text(path.read_text() + "p10 l33: extra line\n")
    with pytest.raises(ValueError, match="excerpt"):
        read()


def test_short_excerpt_must_match_the_full_text_hash_in_the_manifest(offline):
    read, _, _ = offline
    path = S.STATE_MANIFESTS / "co.json"
    document = json.loads(path.read_text())
    document["texts"]["2025-SB2"]["text_sha256"] = "0" * 64
    path.write_text(json.dumps(document))
    with pytest.raises(ValueError, match="excerpt"):
        read()


def test_fetched_text_cannot_be_ignored_when_an_excerpt_exists(offline):
    read, _, record = offline
    raw = L.ROOT / record["raw_text"]
    raw.parent.mkdir(parents=True, exist_ok=True)
    raw.write_text("p1 l1: changed text\n")
    with pytest.raises(ValueError, match="SHA-256"):
        read()
