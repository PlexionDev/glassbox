# Encoding a bill in a day

How to take a new housing bill from the bill watch to an encoded bill with its own run and its place in the app. Every
step is rule-based: a person reads the bill and writes the clause rules; no AI reads the text and the code only finds
quotes, numbers their lines and copies values out of the quoted words. Nothing here changes model code or
`assumptions/`; a bill is expressed through settings the model already has, and anything it cannot express is listed
as not modelled.

## Morning: find it and fetch the text

1. **Run the watch.** `make bill-watch` reads each build state's official legislative record through the source guard
   (`pipeline/source_access.py`, `pipeline/http.py`) and writes `bills/watch/<state>.json`. A bill the written rule
   (`bills/watch/housing_rule.yaml`) lists, with no final action and no definition, has its printed text read and
   mapped to levers by the same written rules as a bill a user pastes in (`app/lib/billMapper.ts`,
   `app/scripts/map-watched-bills.ts`). It shows in the bill pickers at once with its result, labelled "Mapped
   automatically from the bill text" and a line that Glassbox has not reviewed its reach and clauses; a user who
   changes any setting sees "Mapped automatically, then adjusted by you". Encoding the bill (the steps below) is what
   makes it "Reviewed by Glassbox".
2. **Pick the printed text.** On the bill's official page, take the current printer's number (Pennsylvania) or the
   current version (other states). Add an entry to `bills/sources/manifest.json` with the bill, session, printer's
   number, `pdf_url` and `bill_page_url` (copy an existing entry's shape).
3. **Fetch and hash it.** `uv run python -m bills.reader fetch` downloads the PDF through the guard, writes the numbered
   lines to `bills/sources/<BILL>_PN<n>.txt` and records the PDF and text SHA-256. The PDF itself stays in
   `data/raw/bills/` and is not committed.

## Midday: write the clause rules

4. **Copy a rule file.** Start `bills/rules/<bill>.yaml` from the nearest existing one (`hb2186.yaml` for ADUs,
   `hb2185.yaml` for homes per lot, `hb2155.yaml` for parking). Fill `bill`, `source`, `title`, `chamber`, `session`,
   `prime_sponsor`, `printers_number` and `status` (as of today, from the official page; the watch's
   `bills/watch/<state>.json` holds the last action and its date).
5. **One clause per operative provision.** For each: the section, a quote of fewer than 15 words that occurs exactly
   once in the hashed text, a plain reading, any values read from the quote, and the model mapping:
   - `set`: the clause changes an existing assumption (it becomes a `--set id=value` flag);
   - `default`: the clause matches an existing assumption's current value;
   - `structural`: the clause matches how the model is built;
   - `flag`: a scenario input of `cli/run.ts` applies it (excluded places, market parking for missing middle, all ADU
     types, the 14-day approval deadline, and the lever flags listed in `app/lib/levers.ts` `commandFor`);
   - `not_modeled`: no existing setting expresses it; say whether the run over- or understates the bill because of it.
   Never invent a parameter. If the bill needs one the model does not have, the clause is `not_modeled` and the gap is a
   finding in its own right.
6. **Read and check.** `uv run python -m bills.reader read` writes `bills/definitions/<bill>.json` (validated against
   `bills/schema/bill_definition.schema.json`); `uv run python -m bills.reader check` must pass. Fix any quote the reader
   cannot find exactly once.

## Afternoon: run it and put it in the app

7. **Run the bill.** Take the overlay command from the definition (`overlay.command`) and run it, for example
   `node cli/run.ts --state 42 --adu-headline all_types --out-dir outputs/bill_<bill>`. About a minute on a laptop.
8. **Add it to the app.** In `app/bundles.config.json`, add the bill's run flags under the state's `runs` and a choice
   under `choices` (id, label, plain description, run, bill, scenario). `tests/app/bundles.test.ts` checks the run flags
   are the definition's overlay flags. Rebuild the bundles as the README says, and add the policy id to
   `app/lib/workspace.ts` and its levers to `app/lib/levers.ts` `POLICY_LEVERS` if they are live levers.
9. **Lever grid and combinations (optional the same day).** `make lever-grid` adds the bill's official stored run so the
   policy panel and "Build your own scenario" can move its levers; `make bill-combos` adds it to the combined-bills
   method once `app/scripts/combo-runs.ts` lists it. Both are long runs; the bill shows with its own run without them.
10. **Check the automatic mapping against your reading.** Compare the rule file with the levers the watch mapped for the
    bill (`bills/watch/mapped.json`). Where your reading differs, your reading wins in the definition; if a written
    mapping rule misread a common clause, fix the rule in `app/lib/billMapper.ts` (with a test) so every bill not yet
    reviewed benefits.
11. **Record it.** A row in `docs/DECISIONS.md` (what was encoded, which clauses are not modelled and why) and in
    `docs/AI-USE-LOG.md`. Run `make test` in an undisturbed tree before committing. The next `make bill-watch` then
    shows the bill as "Reviewed by Glassbox", with its last action and check date.

## Running the watch daily

The watch is built to run once a day: `make bill-watch` (a few minutes; New Hampshire asks for 11 seconds between
requests). It needs no key and sends only the project's User-Agent. Each run writes the check date into every state's
file and marks bills new or changed since the previous check, so committing the files after each run keeps a dated
record. A state whose record the guard refuses (a robots refusal or an HTTP 403 is final) is written as "checked by
hand", with the reason, and nothing is listed or guessed for it; today that is Indiana (its robots rules are an HTML
page; its API needs a key) and Oklahoma (its site's certificate cannot be verified by the guard, and no terms basis is
recorded for it). Before a state is left to hand checks, its official bulk channel and the cross-state sources are
checked too; what was found is in `docs/DATA_PROVENANCE.md` ("Bill watch"). Nothing that needs a key or an account is
used without Paul's decision.
No scheduled job is set up in this repository; to run it daily, add one only with Paul's go-ahead, for example a
local cron entry that runs `cd <repo> && make bill-watch`.

## The written relevance rule

`bills/watch/housing_rule.yaml` holds the include and exclude terms, the housing subjects (New Hampshire's subject
code, the Pennsylvania statutes a bill amends) and when each session ends. Every listed bill records which terms
matched, so a staffer can check any listing by hand. Changing the rule changes its SHA-256, and
`python -m bills.watch check` (run by the tests) then asks for a fresh `make bill-watch`.

## Keys (optional)

Nothing here needs a key: `make test`, the app and `make bill-watch OFFLINE=1` run on the saved watch files
(`bills/watch/*.json`), and each state on screen shows the date of its saved check. With a free Open States API key,
`make bill-watch` reads Ohio, Arizona, Indiana and Oklahoma, whose own sites refuse the project's access rules, from
Open States, a third party that gathers the records from those sites, and reads Florida from it only when the
Florida Senate's list cannot be read; every other state keeps its official channel. Each state read from Open States
says so on screen and in its watch file. Open States states no rate limit on the pages read, so the watch keeps its
own: one request every seven seconds (doubled after a "too many requests" answer) and at most 450 a run; a large
session is read over several daily runs.

How a judge gets a key: sign up at open.pluralpolicy.com, then request an API key on the account page (free).

Give Glassbox the key once, in the macOS Keychain: `security add-generic-password -s glassbox-openstates -a "$USER" -w`
(it prompts for the key, so the key is not left in your shell history). The environment variable `OPENSTATES_API_KEY`
also works. Glassbox reads the Keychain first, then the environment, at run time only. It never prints, logs or saves a
key, never puts it in a web address, and sends it only as the `X-API-KEY` header (`bills/keys.py`; tested in
`tests/python/test_bill_keys.py`).

**LegiScan (optional).** A LegiScan key (legiscan.com, free tier) stored as `glassbox-legiscan` in the Keychain (or
`LEGISCAN_API_KEY`) adds a backup where Open States has a gap and a cross-check of the states read from Open States;
disagreements show as notes beside the list, credited to LegiScan (CC BY 4.0), and are never merged. LegiScan takes the
key only in the web address, so Glassbox removes it from every record, log line, error and saved answer, never keeps a
full request address, uses https only, and stops at 9,000 queries a month (the key allows 10,000).
