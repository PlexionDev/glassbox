# Deploy-time bandwidth protection (D-188)

Nothing here is applied. The site is not deployed and the repository is private. These files say what to switch on
when Glassbox goes public. Each host has its own syntax, so the files are provider-neutral. Translate each one into
the host's settings at deploy time, then tick the checklist below.

| File | What it sets |
| ---- | ------------ |
| [`../app/public/robots.txt`](../app/public/robots.txt) | Ships with the app build. Crawlers may read the landing and explanatory pages (`/`, `/compare/`, `/chamber/`, `/map/`), but not the data bundles, downloads, bulk archives or generated documents (briefs, PDFs, starter bills, exports). Named AI crawlers (GPTBot, ClaudeBot, CCBot, Google-Extended, PerplexityBot, Bytespider and others) have their own group and get the four pages only. Tested in `tests/app/robots.test.ts`. |
| [`cache-headers.yaml`](cache-headers.yaml) | CDN caching. Hashed assets (`/assets/*`) are cached for a year and marked immutable. HTML always revalidates. Data bundles are cached for 5 minutes at the browser and 1 hour at the CDN, with a purge on each release. Versioned bulk archives are immutable. |
| [`rate-limits.yaml`](rate-limits.yaml) | Per-client limits for bundles, downloads, generated documents, and the generate and export endpoints. Those endpoints don't exist yet; the limits are for when they do. A client over a limit gets a 429 with `Retry-After`. |
| [`bot-filter.yaml`](bot-filter.yaml) | Hosting-layer filtering. The host's managed bot rules and AI-crawler blocking, with the same AI user agents as robots.txt allowed on the four pages only. Generic HTTP-library agents are challenged on data paths, and repeat offenders are blocked. |
| `make bulk-archives` ([`../tools/bulk_archives.py`](../tools/bulk_archives.py)) | Builds reproducible `.tar.gz` and `.tar.zst` archives of the app bundles and input tables in `outputs/bulk/`, with a manifest and `SHA256SUMS`. A whole dataset costs one request. Publish them under `/bulk/` with the run ID in the name. |

## Deploy checklist (Paul, at deploy time)

Do these on the hosting account before the first public URL exists:

- [ ] **Spending cap.** Set a hard monthly spending limit on the hosting account. Pick the setting that pauses
      or degrades service rather than billing overage. Write down the amount.
- [ ] **Bandwidth alerts.** Turn on usage alerts at 50%, 80% and 100% of the plan's monthly bandwidth, and send them to
      the project contact address (not a personal one). If the host offers it, add an alert on a sudden spike, for example
      daily egress over five times the trailing average.
- [ ] **CDN caching.** Apply `cache-headers.yaml`. Check that a hashed asset returns `immutable` and an HTML page
      returns `must-revalidate`, using the browser's network panel or a header check.
- [ ] **Rate limits.** Apply `rate-limits.yaml`. Check that the 21st download in an hour from one address gets a 429.
- [ ] **Bot filtering.** Turn on the host's managed bot protection and AI-crawler blocking. Then add `bot-filter.yaml`.
- [ ] **robots.txt.** Check that `/robots.txt` serves the committed file.
- [ ] **Bulk archives.** Run `make bulk-archives` on the release commit, upload `outputs/bulk/` under `/bulk/`, and link it
      from the data download page.
- [ ] **No telemetry.** The app has no telemetry (CLAUDE.md §00). Use the host's own aggregate traffic and
      bandwidth figures; add no analytics script.

The pipeline's own downloads have their own protection: `pipeline/bandwidth.yaml` sets the caps, concurrency,
conditional GET, resumable downloads, an optional schedule window and a monthly budget. `make bandwidth` shows the
current status. See README, "Bandwidth protection".
