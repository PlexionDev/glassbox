"""Legislators by district (D-442, bills/members.py) and the state channel log (pipeline/law/state_channels.py): allowed fields
only, our district ids where bundles exist, Nebraska's single chamber, and every state's channel recorded. Offline."""

from __future__ import annotations

import json
import re
from pathlib import Path

from bills import members

ROOT = Path(__file__).resolve().parents[2]


def test_members_files_keep_allowed_fields_only():
    assert members.check() == []
    files = sorted(members.OUT.glob("*.json"))
    assert len(files) == 50 and "mt" not in {p.stem for p in files} and "dc" in {p.stem for p in files}  # Montana stays sealed
    for p in files:
        t = p.read_text()
        assert not re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\.[A-Za-z]{2,}", t), p  # no email
        assert not re.search(r"\(\d{3}\)\s*\d{3}-\d{4}|\b\d{3}-\d{3}-\d{4}\b", t), p  # no phone
        assert "image" not in json.loads(t)["members"][0]


def test_bundle_states_map_to_our_district_ids():
    for st, (h, s) in {"pa": (203, 50), "in": (100, 50), "ks": (125, 40)}.items():
        f = json.loads((members.OUT / f"{st}.json").read_text())
        ids = {(m["chamber"], m["district_id"]) for m in f["members"]}
        assert len({i for c, i in ids if c == "house"}) == h and len({i for c, i in ids if c == "senate"}) == s, st
    pa = json.loads((members.OUT / "pa.json").read_text())
    assert all(re.fullmatch(r"\d{3}", m["district_id"]) for m in pa["members"])
    ne = json.loads((members.OUT / "ne.json").read_text())
    assert {m["chamber"] for m in ne["members"]} == {"unicameral"} and all(re.fullmatch(r"\d{3}", m["district_id"]) for m in ne["members"])


def test_district_mapping_rules():
    assert members.our_district("pa", "house", "8", {}) == "008"
    assert members.our_district("nh", "house", "Belknap 1", {"Belknap 01": "001"}) == "001"
    assert members.our_district("nh", "house", "Hillsborough 40", {}) is None  # a floterial district
    assert members.our_district("ne", "unicameral", "12", {}) is None
    assert members.our_district("ca", "house", "12", {}) is None
    assert members.official_link([{"url": "https://www.repexample.com/"}, {"url": "https://www.palegis.us/house/members/bio/1"}]) == "https://www.palegis.us/house/members/bio/1"


def test_state_channel_log_covers_every_state():
    d = json.loads((ROOT / "bills" / "watch" / "state_channels.json").read_text())
    assert len(d["states"]) == 51
    for st, r in d["states"].items():
        assert r["status"] in ("built", "allowed, no adapter yet", "refused", "not established"), st
        assert r["members_channel"].startswith("Open States people")
        if r["status"] == "refused":
            assert r.get("reason"), st
    assert {s for s, r in d["states"].items() if r["status"] == "built"} == {"PA", "NH", "KS", "MI", "NC", "MA", "WI", "FL", "OR", "IA", "NV", "LA", "KY", "SD", "HI", "VT", "WY"}
