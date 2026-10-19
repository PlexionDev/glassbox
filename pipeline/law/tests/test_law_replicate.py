"""D-200: the law corpus's provenance document is generated from sources.json, and the stored corpus reproduces its
committed text-hash manifests (pipeline/law/replicate.py; make law-replicate)."""

from __future__ import annotations

import hashlib
import json

from pipeline.law import provenance_doc, replicate


def test_data_provenance_law_rows_are_generated_from_sources_json():
    assert provenance_doc.check() == 0, "run uv run python -m pipeline.law.provenance_doc write"
    text = provenance_doc.DOC.read_text()
    srcs = json.loads(provenance_doc.SOURCES.read_text())["sources"]
    assert all(f"| {s['id']} |" in text for s in srcs)


def _snap(text: str) -> dict:
    return {"jurisdiction": {"abbr": "ZZ"}, "coverage": {"tier": "partial"},
            "records": {"statute_section": [{"id": "ZZ:1", "text": text}], "bill": [], "clause": []}}


def test_manifest_and_check_catch_a_changed_text_or_raw_file(tmp_path, monkeypatch):
    law, man = tmp_path / "law", tmp_path / "manifests"
    monkeypatch.setattr(replicate, "LAW", law)
    monkeypatch.setattr(replicate, "MANIFESTS", man)
    monkeypatch.setattr(replicate, "jurisdictions", lambda: [{"abbr": "ZZ", "adapter": "pa"}])
    d = law / "zz" / "2026-10-18"
    (d / "raw").mkdir(parents=True)
    (d / "raw" / "a.html").write_bytes(b"<p>Text.</p>")
    (d / "snapshot.json").write_text(json.dumps(_snap("Sec. 1. Text.")))
    (d / "provenance.json").write_text(json.dumps({"downloads": [{"path": "a.html", "sha256": hashlib.sha256(b"<p>Text.</p>").hexdigest()}]}))
    (law / "zz" / "latest.json").write_text(json.dumps({"snapshot_date": "2026-10-18", "snapshot": "2026-10-18/snapshot.json"}))
    assert replicate.cmd_manifest(None) == 0 and (man / "zz.json").exists()
    assert replicate.check_one({"abbr": "ZZ", "adapter": "pa"}) == []
    (d / "snapshot.json").write_text(json.dumps(_snap("Sec. 1. Other text.")))
    assert any("stored text differs from the manifest" in e for e in replicate.check_one({"abbr": "ZZ", "adapter": "pa"}))
    (d / "snapshot.json").write_text(json.dumps(_snap("Sec. 1. Text.")))
    (d / "raw" / "a.html").write_bytes(b"<p>Changed.</p>")
    assert any("differs from its recorded SHA-256" in e for e in replicate.check_one({"abbr": "ZZ", "adapter": "pa"}))
