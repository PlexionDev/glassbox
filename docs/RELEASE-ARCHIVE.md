# Release archive

**Ruling (Paul, 2026-10-21):** "Start archiving every source's current release with its download date and checksum going forward, so future back-tests can be strictly as-published."

**Why.** The P4 vintage audit found that no back-test origin is strictly as-published: many inputs are today's release of a historical series, and five series (QCEW, LAUS, PPI, FHFA HPI, HCD APR) have no first-published vintage in the repository. From 2026-10-21 on, every file the pipeline fetches is kept exactly as fetched, so a future back-test can use the release that was current on its origin date, or refuse.

## What is kept

| Item | Where | Committed |
| --- | --- | --- |
| The bytes of every fetched file, unchanged, read-only | `data/archive/<source_id>/<download_date>/<file>` | No (git-ignored, like all of `data/`) |
| Index: one line per source (releases, files, stored bytes, undated releases, first and last dates) | `validation/release_archive_manifest.json` | Yes |
| Per-file records, one release per line | `validation/release_archive/<source_id>.json` | Yes |

Each release records: source id, file, URL, download date and time (UTC), how that date is known, archive time, SHA-256, size, archive path, the release label recorded for the source (`version` in `pipeline/sources.yaml`), the publisher's `Last-Modified` header when the server sent one, and the terms/robots basis already recorded for the host (`pipeline/source_access.py`: `sources.yaml`, `access_extra.yaml`, the law and sentiment gates, BLS documented products under D-217). The records are split by source so that no committed file nears the Rules Gate's 5 MB limit and a new release is a one-line diff.

## Rules

- **Every acquisition is archived.** `pipeline/http.py` `download()` and `fetch_bytes()` call the archive after each successful fetch, so `make data` (`pipeline.run`), the GTFS feeds, the retrocast and experiment fetchers and `pipeline/office_stock.py` are covered; the law corpus and the sentiment track archive in their gates' `download()`, and the Pennsylvania bill pages that `pipeline/law/pa.py` fetches with `gate.fetch()` are archived where they are written. A directory listing is archived as `<path>__index`; a server refusal page ("Request Rejected") is not a release and is not archived. Archiving is fail-closed: if a file cannot be archived, the fetch fails rather than go unrecorded. robots.txt reads are not archived (they are access checks, kept by the gates under `raw/_access/`). Fixture runs (`make data` with fixtures) fetch nothing and archive nothing.
- **Never overwritten.** A new release gets a new dated folder; a second release on the same day gets a time suffix. Files are linked into place with `os.link`, which fails rather than replace an existing file, and are made read-only.
- **No second copy of identical bytes.** When a fetch returns the current release again (HTTP 304, or the same SHA-256), the release gains a dated check ("unchanged since" its download date) and nothing is stored. A 304 for a file not yet archived records it without a download date (the bytes were fetched earlier), with the confirmation date in `date_basis`. If bytes return to an older release, a new entry points at the stored copy.
- **No new downloads to build it.** The archive only keeps what the pipeline already fetches; the bandwidth limits and the terms-and-robots guard are unchanged. Restricted sources (Fannie Mae and the zoning-atlas files listed as restricted in the Rules Gate) and sources whose gate access is not "automated" are never archived.
- **Checksums only.** Files are hashed by streaming their bytes; nothing is parsed or shown, so sealed inputs and masked-state files (D-157) are only hashed. A file the operating system will not open is skipped and listed under `skipped` in the index.

## Seeding from files already on disk (2026-10-21)

`python -m pipeline.release_archive seed --from <checkouts>` archived the raw files already present in each checkout's `data/raw`, `data/raw_asof`, `data/cache`, `data/law/<state>/<date>/raw` and `data/sentiment/<source>/<vintage>/raw` folders, without any network access. Folders under `data/raw_asof` are mapped to their `sources.yaml` ids (for example `acs5_seq_2016` to `census_acs5_asof`); the same mapping applies to live fetches into those folders.

- A file whose acquisition the pipeline recorded keeps that date: matched by SHA-256 to a `provenance.json` (`make data`, as-of cases, law snapshots), a sentiment vintage manifest, or by path and SHA-256 to the bandwidth `validators.json`. The earliest recorded date for the same bytes is used. Which record supplied the date is kept in `date_basis`.
- Any other file is marked `"archived 2026-10-21, original download date unknown"`, has no download date and sits in a folder named `<date>_date-unknown`. It counts only from its archive date, so it never stands in for an earlier origin.

On this machine the archive is stored in the integration checkout (`<projects folder>/permit-cv/data/archive`); a worktree links its `data/archive` to it. On APFS the copies are copy-on-write clones, so the archive takes almost no extra disk until the original files change. Worktrees share the bytes (a path already holding identical bytes is reused, never replaced), but each branch carries its own records; the integration branch's records are the reference, and a worktree that fetches data should merge its new record lines into them.

## As-of resolver

```python
from pipeline.release_archive import as_of, ArchiveRefused
as_of("fhfa_hpi_county", "2026-11-30")              # every file's release current on that date
as_of("fhfa_hpi_county", "2026-11-30", file="...")  # one file
```

or `python -m pipeline.release_archive as-of <source_id> <YYYY-MM-DD> [--file NAME]`.

A release is current from its download date (an undated release from its archive date) until the next release of the same file; releases are ordered by fetch time (UTC, to the microsecond for live fetches). The resolver raises `ArchiveRefused` for a date before the first archived release, for a source with no archived release, and when the order of two different releases of a file is unknown: an undated release could have been fetched at any time before it was archived, so it is certainly older than another release only if that one was fetched after the undated one was archived. It never falls back to a later release: a back-test that needs an earlier vintage refuses instead.

A download date is when Glassbox fetched the file, which may be later than the publisher's release date, so the resolver is conservative: a release posted before it was fetched counts only from the fetch.

## Rules for the resolver and for failures (coordinator, 2026-10-21)

- **Unknown order refuses.** When two different releases of a file exist and which was fetched later is not known (an undated release), `as_of` refuses on that date and every later one, until a dated newer release is archived. It never guesses.
- **An archive failure fails the fetch.** If a fetched file cannot be archived (disk full, checksum drift between the fetched and archived copies), the fetch fails, so no acquisition goes unrecorded.

## Sealed releases (D-087)

A file fetched into a sealed case's folder (a folder whose name holds a case id in `validation/sealed_county_years.json`, e.g. `data/raw_asof/bps_place_raleigh_missing_middle_2021/`), or into a folder named as sealed or locked, is marked `"sealed": true` in its record with the seals it carries (`sealed_by`: `case:<id>` or `folder:<name>`). The same bytes archived from any other folder carry the same seals, since a Census region file holds the sealed places whatever folder it was fetched into. Live fetches into such folders are marked the same way.

A sealed release resolves only through the seal helpers: `as_of` asks `pipeline.sealed.active_seals` (mirrored by `activeSeals` in `cli/sealed.ts`) and refuses while any seal is in force. There is no argument, flag or command-line option that returns it, and a manifest passed in with the seal stripped is still checked against the committed records. A case seal ends only when the approved change removes the case from `validation/sealed_county_years.json` at fresh-case scoring; a sealed or locked folder's seal never ends through the archive. Sealed files were only hashed, never opened.

## Checks

- `python -m pipeline.release_archive verify` re-hashes every archived file against the records.
- `tests/python/test_release_archive.py`: an entry is written on acquisition (`download()` and `fetch_bytes()`), entries are never overwritten, the records' checksums match the archived bytes (and a sample of the committed records where the bytes are on the machine), the resolver refuses dates before the first archived release, seeding keeps recorded dates and marks the rest unknown, and sealed releases resolve only once the seal helper reports the seal lifted, with no override. Tests write only to temporary folders; under pytest the archive is off unless a test points it at one.
