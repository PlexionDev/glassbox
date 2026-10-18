"""Acquisition of the sentiment and intentions sources (D-193), archived as dated, checksummed as-published vintages.

What:   For each requested source in pipeline/sentiment/sources.json (access "automated" only): check robots and the
        reviewed terms excerpt through pipeline.sentiment.access.Gate (a copy of the law corpus gate) (a changed excerpt stops the run for a re-review), plan
        the source's URLs, download each one through the Gate (pipeline.http: project User-Agent, no email, bandwidth
        limits of pipeline/bandwidth.yaml; at least 1 s between requests to a host, redirects refused, hosts limited to
        the source's own), and write data/sentiment/<source>/<YYYY-MM-DD>[-n]/: raw/<files>, manifest.json (terms and
        robots check, every URL, byte size, SHA-256 and retrieval time; files the publisher answered 404 for) and
        data/sentiment/<source>/latest.json (the newest vintage). Nothing under data/ is committed.
Why:    Paul, 2026-10-18: archive every download with its date and checksum (as-published vintages), keep raw data out
        of the repo, apply the bandwidth limits, re-confirm terms per source before downloading.
Plans:  nyfed_sce: the two SCE chart-data workbooks. indeed_hiring_lab: national, state and metro CSVs and LICENSE.
        wikimedia_pageviews: one monthly per-article series per pre-registered title (pipeline/sentiment/articles.json),
        July 2015 to the last complete month. census_household_pulse: directory listings for 2020-2024, then the
        housing1a and housing1b tables (not the standard-error files) of every survey week or cycle, and the five
        year pages of the HPS tables site (collection dates of each period).
Usage:  uv run python -m pipeline.sentiment.acquire [--source ID ...]
Tests:  tests/python/test_sentiment.py runs every plan through a fake Gate (no network, R17).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import urllib.error
from pathlib import Path
from urllib.parse import quote, urlparse

from pipeline.sentiment import access

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
SOURCES = HERE / "sources.json"
ARTICLES = HERE / "articles.json"
OUT = ROOT / "data" / "sentiment"
AUTOMATED = ("nyfed_sce", "indeed_hiring_lab", "wikimedia_pageviews", "census_household_pulse")

NYFED = "https://www.newyorkfed.org/medialibrary/interactives/sce/sce/downloads/data/"
INDEED = "https://raw.githubusercontent.com/hiring-lab/job_postings_tracker/master/"
WIKI = "https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/all-access/user/"
HHP = "https://www2.census.gov/programs-surveys/demo/tables/hhp/"
HHP_PAGES = "https://www.census.gov/programs-surveys/household-pulse-survey/data/"
HHP_YEARS = range(2020, 2025)  # Paul: Household Pulse 2020-2024 (later folders hold a different survey)
HHP_TABLE = re.compile(r"^housing1[ab]_(?:week|cycle)\d+\.xlsx$")


class Gate(access.Gate):
    """The terms-and-robots Gate, plus one rule for robots.txt only: a redirect is followed (up to 5 hops, RFC 9309 §2.3.1.2)
    when it stays on https and on the same registered site (wikimedia.org/robots.txt -> www.wikimedia.org/robots.txt,
    which answers 404 = no rules). Data downloads still refuse every redirect."""

    def _get(self, url: str, fetch) -> bytes:
        if fetch is not None or not url.endswith("/robots.txt"):
            return super()._get(url, fetch)
        for _ in range(5):
            try:
                return super()._get(url, None)
            except urllib.error.HTTPError as exc:
                loc = exc.headers.get("Location") if exc.code in (301, 302, 307, 308) else None
                if not loc:
                    raise
                a, b = urlparse(url), urlparse(loc)
                site = lambda h: ".".join(h.split(".")[-2:])
                if b.scheme != "https" or site(b.netloc) != site(a.netloc) or not b.path.endswith("/robots.txt"):
                    raise RuntimeError(f"{url}: robots redirect to {loc} leaves the site; unreadable") from exc
                url = loc
        raise RuntimeError(f"{url}: too many robots redirects")


def load_sources() -> dict[str, dict]:
    return {s["id"]: s for s in json.loads(SOURCES.read_text())["sources"]}


def article_slug(title: str) -> str:
    """Title as the per-article endpoint expects it: spaces as underscores, then percent-encoded (slashes too)."""
    return quote(title.replace(" ", "_"), safe="")


def last_complete_month(today: dt.date) -> str:
    first = today.replace(day=1)
    end = first - dt.timedelta(days=1)
    return f"{end:%Y%m%d}00"


def wiki_titles() -> list[tuple[str, str]]:
    """(group key, title) for every pre-registered article, in a fixed order."""
    a = json.loads(ARTICLES.read_text())
    out = [(f"topic:{k}", t) for k, ts in a["topics"].items() for t in ts]
    out += [(f"state:{f}", v["title"]) for f, v in a["states"].items()]
    out += [(f"metro:{c}", v["title"]) for c, v in a["metros"].items()]
    return out


def listing(page: str) -> list[str]:
    """Relative entries of an Apache-style directory listing (no queries, no parents, no absolute links)."""
    return [h for h in re.findall(r'href="([^"?/#][^"]*)"', page) if "://" not in h]


def plan(src_id: str, gate, today: dt.date) -> list[tuple[str, str, str | None]]:
    """(url, file name, group key or None) for one source. Census listings are read through the gate (counted, logged)."""
    if src_id == "nyfed_sce":
        return [(NYFED + n, n, None) for n in ("frbny-sce-data.xlsx", "frbny_sce_housing_chartdata.xlsx")]
    if src_id == "indeed_hiring_lab":
        return [(INDEED + p, p.split("/")[-1], None) for p in
                ("US/aggregate_job_postings_US.csv", "US/state_job_postings_us.csv", "US/metro_job_postings_us.csv", "LICENSE")]
    if src_id == "wikimedia_pageviews":
        end = last_complete_month(today)
        return [(f"{WIKI}{article_slug(t)}/monthly/2015070100/{end}", f"{k.replace(':', '_')}__{article_slug(t)}.json", k) for k, t in wiki_titles()]
    if src_id == "census_household_pulse":
        # The year pages give each week's or cycle's collection dates (the folder year is the release year).
        out = [(f"{HHP_PAGES}tables.{y}.html", f"tables.{y}.html", "period_dates") for y in HHP_YEARS]
        for y in HHP_YEARS:
            periods = [p.rstrip("/") for p in listing(gate.fetch(src_id, f"{HHP}{y}/").decode("utf-8", "replace")) if re.fullmatch(r"(?:wk\d+|cycle\d+)/", p)]
            for p in sorted(periods, key=lambda s: int(re.sub(r"\D", "", s))):
                files = [f for f in listing(gate.fetch(src_id, f"{HHP}{y}/{p}/").decode("utf-8", "replace")) if HHP_TABLE.match(f)]
                out += [(f"{HHP}{y}/{p}/{f}", f"{y}_{p}_{f}", f"{y}/{p}") for f in sorted(files)]
        return out
    raise ValueError(f"{src_id}: not an automated source of this family")


def vintage_dir(src_id: str, today: dt.date, base: Path = OUT) -> Path:
    d = base / src_id / today.isoformat()
    n = 2
    while d.exists():
        d = base / src_id / f"{today.isoformat()}-{n}"
        n += 1
    return d


def acquire(src_id: str, gate, today: dt.date | None = None, base: Path = OUT) -> Path:
    """Check terms and robots, download every planned file, write the vintage and its manifest; return the vintage dir."""
    today = today or dt.date.today()
    src = load_sources()[src_id]
    check = gate.check(src)
    files = plan(src_id, gate, today)
    vdir = vintage_dir(src_id, today, base)
    raw = vdir / "raw"
    got, missing = [], []
    for url, name, group in files:
        try:
            rec = gate.download(src_id, url, raw / name)
        except RuntimeError as exc:
            if src_id == "wikimedia_pageviews" and "HTTP 404" in str(exc):
                missing.append({"url": url, "group": group, "reason": "HTTP 404 (no page or no data); dropped under the registered rule"})
                continue
            raise
        got.append(rec | ({"group": group} if group else {}))
    manifest = {"source_id": src_id, "vintage": vdir.name, "acquired_on": today.isoformat(), "access_check": check,
                "attribution": src.get("attribution"), "files": got, "missing": missing,
                "note": "As-published vintage (D-193): bytes exactly as served; raw/ is never edited. Not committed (data/ is git-ignored)."}
    vdir.mkdir(parents=True, exist_ok=True)
    (vdir / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n")
    (base / src_id / "latest.json").write_text(json.dumps({"vintage": vdir.name, "manifest": str((vdir / "manifest.json").relative_to(base))}) + "\n")
    return vdir


def latest(src_id: str, base: Path = OUT) -> Path:
    p = base / src_id / "latest.json"
    if not p.exists():
        raise FileNotFoundError(f"{src_id}: no vintage acquired (run `uv run python -m pipeline.sentiment.acquire --source {src_id}`)")
    return base / src_id / json.loads(p.read_text())["vintage"]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--source", nargs="*", choices=AUTOMATED, default=list(AUTOMATED))
    args = ap.parse_args()
    gate = Gate()
    for s in args.source:
        v = acquire(s, gate)
        m = json.loads((v / "manifest.json").read_text())
        print(f"{s}: {len(m['files'])} files, {sum(f['bytes'] for f in m['files'])} bytes, {len(m['missing'])} missing -> {v.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
