"""Legislators by district for every state (D-442), from the Open States people repository (CC0 1.0).

What:   fetch (network) reads the repository's LICENSE and then its archive (codeload.github.com/openstates/people) through
        pipeline/source_access.py and pipeline/http.py; the archive is kept git-ignored under data/raw/bills/members/ with
        its SHA-256. build (no network) reads each state's data/<st>/legislature/*.yml and writes
        app/public/bundles/members/<st>.json: for every current seat holder, the name, chamber, the district as
        Open States names it (no party: the neutrality rule, D-228), our district id where the state has a district bundle (PA, NH, IN, KS, OK), and a link to
        the member's page on the state's official site where the record gives one. Only the fields CLAUDE.md section 2
        allows for legislators are kept: no email, phone, address, birth date, gender or image (an initials avatar is
        drawn from the name on screen). Nebraska has one chamber (Open States role type "legislature").
        bills/members/source.json records the archive, its SHA-256, the licence and the date read.
Why:    The district panels name each district's legislators from official public records (Open States gathers them
        from the legislatures' own sites), with an as-of date. Benefit to the district, never votes or party targeting.
Usage:  uv run python -m bills.members fetch | build | check
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import io
import json
import re
import sys
import tarfile
from pathlib import Path
from urllib.parse import urlparse

import yaml

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw" / "bills" / "members" / "openstates_people_main.tar.gz"
OUT = ROOT / "app" / "public" / "bundles" / "members"
SOURCE_FILE = ROOT / "bills" / "members" / "source.json"
ARCHIVE_URL = "https://codeload.github.com/openstates/people/tar.gz/refs/heads/main"
LICENSE_URL = "https://raw.githubusercontent.com/openstates/people/main/LICENSE"
CHAMBER = {"lower": "house", "upper": "senate", "legislature": "unicameral"}
BUNDLE_STATES = {"pa", "nh", "in", "ks", "ok"}
# The app bundles hold no state of the no-inspection guard's rule (tests/app/no-inspection.test.ts, D-157 fixture rule:
# Washington, North Carolina, Michigan, Montana; Montana stays sealed), so no members file is written for them.
NO_BUNDLE = {"wa", "nc", "mi", "mt"}
# Official legislature hosts a member link may point to (the record's links also hold campaign and party sites).
OFFICIAL_HOST = re.compile(r"(\.gov|\.us|\.gov\.\w+|palegis\.us|legis\.\w+|legislature\.\w+|senate\.\w+|house\.\w+)$", re.I)


def official_link(links: list[dict]) -> str | None:
    for l in links or []:
        u = (l.get("url") or "").strip()
        h = urlparse(u).hostname or ""
        if u.startswith("https://") and OFFICIAL_HOST.search(h) and not re.search(r"campaign|vote|elect", u, re.I):
            return u
    return None


def our_district(st: str, chamber: str, district: str, nh_names: dict[str, str]) -> str | None:
    """Our district id (the district bundles' 3-digit ids) where a state has a bundle."""
    if st not in BUNDLE_STATES or chamber == "unicameral":
        return None
    if st == "nh" and chamber == "house":
        m = re.fullmatch(r"(.+?)\s+(\d+)", district.strip())
        return nh_names.get(f"{m.group(1)} {int(m.group(2)):02d}") if m else None
    return f"{int(district):03d}" if district.strip().isdigit() else None


def current_role(person: dict, st: str, today: str) -> dict | None:
    jur = f"ocd-jurisdiction/country:us/state:{st}/government"
    for r in person.get("roles") or []:
        if r.get("jurisdiction") == jur and r.get("type") in CHAMBER and (not r.get("end_date") or str(r["end_date"]) >= today) \
                and (not r.get("start_date") or str(r["start_date"]) <= today):
            return r
    return None


def nh_house_names() -> dict[str, str]:
    p = ROOT / "app" / "public" / "bundles" / "nh" / "districts" / "districts.json"
    out = {}
    for x in json.loads(p.read_text()):
        if x["chamber"] == "house":
            out[re.sub(r"^State House District\s+", "", x["name"])] = x["district"]
    return out


def _held_back() -> list[re.Pattern]:
    """The Rules Gate's restricted-source patterns (tools/rules/config.yaml, R12): a name that matches one (a legislator
    who shares a restricted provider's name) is left out of the app file and read on the official page instead; the
    rule itself is not changed here (reported for review)."""
    cfg = yaml.safe_load((ROOT / "tools" / "rules" / "config.yaml").read_text())
    return [re.compile(p["pattern"], re.I) for p in cfg["restricted_patterns"]]


def build(archive: bytes, today: str, as_of: str) -> dict[str, dict]:
    """state -> members file, from the archive bytes (pure: no network, no clock)."""
    nh = nh_house_names()
    held = _held_back()
    files: dict[str, list[dict]] = {}
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as t:
        for m in t.getmembers():
            g = re.fullmatch(r"[^/]+/data/([a-z]{2})/legislature/[^/]+\.yml", m.name)
            if not g or not m.isfile():
                continue
            st = g.group(1)
            if st in ("us", "pr") or st in NO_BUNDLE:
                continue
            person = yaml.safe_load(t.extractfile(m).read())
            r = current_role(person, st, today)
            if not r:
                continue
            ch = CHAMBER[r["type"]]
            d = str(r.get("district") or "").strip()
            files.setdefault(st, []).append({
                "name": None if any(p.search(person.get("name") or "") for p in held) else person.get("name"), "chamber": ch, "district": d,
                "district_id": our_district(st, ch, d, nh), "official_page": official_link(person.get("links") or []),
            })
    out = {}
    for st, rows in sorted(files.items()):
        rows.sort(key=lambda x: (x["chamber"], int(x["district"]) if x["district"].isdigit() else 10**6, x["district"], x["name"] or ""))
        out[st] = {"schema_version": 1, "state": st.upper(), "as_of": as_of, "source": "Open States people repository (CC0 1.0), github.com/openstates/people",
                   "fields": "name, chamber, district; our district id where a district bundle exists; the member's page on an official site",
                   "members": rows}
    return out


def fetch() -> None:
    from pipeline import bandwidth
    from pipeline.http import download, fetch_bytes
    with bandwidth.source("d442_members"):
        lic = fetch_bytes(LICENSE_URL, timeout=60)
        if b"CC0 1.0 Universal" not in lic:
            raise SystemExit("openstates/people LICENSE is no longer CC0 1.0: stop and review the terms")
        RAW.parent.mkdir(parents=True, exist_ok=True)
        info = download(ARCHIVE_URL, RAW)
    SOURCE_FILE.parent.mkdir(parents=True, exist_ok=True)
    SOURCE_FILE.write_text(json.dumps({
        "what": "Open States people repository archive (current legislators), read for bills/members.py (D-442)",
        "archive_url": ARCHIVE_URL, "archive_sha256": info["sha256"], "archive_bytes": info["bytes"],
        "license_url": LICENSE_URL, "license": "CC0 1.0 Universal", "license_sha256": hashlib.sha256(lic).hexdigest(),
        "read": dt.date.today().isoformat(),
    }, indent=1) + "\n")


def write_all(files: dict[str, dict]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for st, f in files.items():
        (OUT / f"{st}.json").write_text(json.dumps(f, indent=1, ensure_ascii=False) + "\n")


def check() -> list[str]:
    """Offline: every members file keeps only the allowed fields and states its source and date."""
    bad = []
    allowed = {"name", "chamber", "district", "district_id", "official_page"}
    for p in sorted(OUT.glob("*.json")):
        f = json.loads(p.read_text())
        if not f.get("as_of") or "CC0" not in f.get("source", ""):
            bad.append(f"{p.name}: no source or date")
        for m in f["members"]:
            if set(m) != allowed:
                bad.append(f"{p.name}: fields {sorted(set(m) - allowed)}")
            if m["official_page"] and not m["official_page"].startswith("https://"):
                bad.append(f"{p.name}: {m['name']} link not https")
    return bad


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cmd", choices=["fetch", "build", "check"])
    a = ap.parse_args(argv)
    if a.cmd == "fetch":
        fetch()
        return 0
    if a.cmd == "build":
        src = json.loads(SOURCE_FILE.read_text())
        body = RAW.read_bytes()
        if hashlib.sha256(body).hexdigest() != src["archive_sha256"]:
            raise SystemExit("the archive differs from the SHA-256 recorded in bills/members/source.json; run fetch")
        write_all(build(body, src["read"], src["read"]))
        return 0
    bad = check()
    for b in bad:
        print(b, file=sys.stderr)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
