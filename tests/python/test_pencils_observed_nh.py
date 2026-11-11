"""New Hampshire's observed Pencils measure (coordinator, after D-402; pipeline/pencils_observed.py --state 33): the
RSA 662:5 reader and the floterial cover, then the committed bundles: base House and Senate districts add to the state,
each floterial district is the sum of its base districts and is never added into a total, every county matches the
summary, and the plain floterial line is in the index."""

import json
from pathlib import Path

import pytest

from pipeline import pencils_observed as P

ROOT = Path(__file__).resolve().parents[2]
NH = ROOT / "app/public/bundles/nh/pencils"


def test_rsa_reader_matches_towns_wards_and_spellings():
    text = ("I. Belknap County District No. 1 Center Harbor New Hampton 1 District No. 2 Laconia Ward 1 Laconia Ward 2 4 "
            "District No. 3 Center Harbor New Hampton Laconia Ward 1 Laconia Ward 2 1 II. Carroll County District No. 1 "
            "Hale's Location E. Kingston 1 District No. 2 Atkinson & Gilmanton Academy Grant 1 Source. 2022")
    names = {"Center Harbor", "New Hampton", "Laconia", "Hale's location", "East Kingston", "E. Kingston", "Atkinson and Gilmanton Academy grant"}
    r = P.nh_rsa_districts(text, names)
    assert r[("Belknap", 1)] == (frozenset({"Center Harbor", "New Hampton"}), 1)
    assert r[("Belknap", 2)][0] == frozenset({"Laconia Ward 1", "Laconia Ward 2"})
    assert r[("Carroll", 1)][0] == frozenset({"Hales location", "E. Kingston"})
    assert r[("Carroll", 2)][0] == frozenset({"Atkinson and Gilmanton Academy grant"})
    fl = P.nh_floterials(r, {("Belknap", 1): "001", ("Belknap", 2): "002"}, [("Belknap", 3)])
    assert fl == {("Belknap", 3): ["001", "002"]}


def test_floterial_that_its_base_districts_do_not_cover_is_refused():
    r = {("Belknap", 1): (frozenset({"A"}), 1), ("Belknap", 2): (frozenset({"A", "B"}), 1)}
    with pytest.raises(SystemExit, match="cover"):
        P.nh_floterials(r, {("Belknap", 1): "001"}, [("Belknap", 2)])


@pytest.mark.skipif(not (NH / "index.json").exists(), reason="New Hampshire bundles not built")
def test_committed_bundles_add_up_and_floterials_stay_out_of_totals():
    J = lambda p: json.loads(p.read_text())  # noqa: E731
    st = J(NH / "state/33.json")["observed"]
    summary = J(ROOT / "validation/builder_econ/e193/observed_measure_nh.json")
    house = {p.stem: J(p) for p in (NH / "house").glob("*.json")}
    base = {k: v for k, v in house.items() if not v.get("floterial")}
    flot = {k: v for k, v in house.items() if v.get("floterial")}
    assert len(base) == 164 and len(flot) == 39
    for k in ("buildings", "homes"):
        assert sum(v["observed"][k] for v in base.values()) == st[k]
        assert sum(J(p)["observed"][k] for p in (NH / "senate").glob("*.json")) == st[k]
        assert sum(J(p)["observed"][k] for p in (NH / "county").glob("*.json")) == st[k]
    for name, codes in summary["floterial_districts"].items():
        cty, n = name.rsplit(" ", 1)
        f = flot[f"{P.NH_COUNTIES.index(cty)}{int(n):02d}"]
        for k in ("buildings", "homes"):
            assert f["observed"][k] == sum(base[c]["observed"][k] for c in codes), name
        assert f["observed"]["office_note"] == P.FLOTERIAL_NOTE
    assert J(NH / "index.json")["observed"]["floterial_note"] == P.FLOTERIAL_NOTE
    assert "not added into any total" in P.FLOTERIAL_NOTE
    for v in house.values():
        o = v["observed"]
        assert 2 * o["buildings"] <= o["homes"] <= 4 * o["buildings"]
