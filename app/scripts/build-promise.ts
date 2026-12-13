/**
 * Builds app/public/bundles/promise.json (promise and delivery, f7/record).
 *
 * What: for each state bundle with a "what's already in the baseline" file (app/public/bundles/<st>/baseline_laws.json),
 *       every enacted law the model carries ("applied": a statewide mandate on a lever the model runs) becomes one page:
 *       the law and its official source (bills/ledger/<st>.json), the law's own five-year part and the current-law path
 *       that includes it, both as published in that bundle with its run ID, the date the run was made (the state's
 *       answers.json "created"), and the forecast years. Then the forecast log lane's scoring log
 *       (validation/forecast_scores.jsonl, if present) adds, per year and for the five-year total, the path as fixed
 *       there, the actual permits once scored, and when each is due. Record text goes through plainCodes (no internal
 *       codes on screen). Montana is never read. Nothing is computed from a
 *       run and nothing is scored here.
 * Run:  node app/scripts/build-promise.ts [--check]
 */
import { existsSync, readFileSync, readdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { plainCodes } from "../lib/plain.ts";
import { deliveryFor, parseScoreLines, type PromiseFile, type PromiseLaw, type Q3 } from "../lib/promise.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const OUT = "app/public/bundles/promise.json";
const SCORES = "validation/forecast_scores.jsonl";
const LEDGER = "validation/forecast_ledger.jsonl";
const HELD = new Set(["mt"]);

const json = (root: string, p: string) => JSON.parse(readFileSync(join(root, p), "utf8"));

export function buildPromise(root = ROOT): PromiseFile {
  const scoresPath = join(root, SCORES);
  const rows = existsSync(scoresPath) ? parseScoreLines(readFileSync(scoresPath, "utf8")) : [];
  const laws: PromiseLaw[] = [];
  const states = readdirSync(join(root, "app/public/bundles")).filter((d) => /^[a-z]{2}$/.test(d) && !HELD.has(d)).sort();
  for (const st of states) {
    const blPath = `app/public/bundles/${st}/baseline_laws.json`;
    if (!existsSync(join(root, blPath))) continue;
    const bl = json(root, blPath);
    const ans = json(root, `app/public/bundles/${st}/answers.json`);
    const ledger = json(root, `bills/ledger/${st}.json`);
    const runId: string = bl.runs.current.run_id;
    if (ans.runs?.current?.run_id !== runId) throw new Error(`${st}: baseline_laws and answers come from different runs`);
    const rowsSt = deliveryFor(rows, st);
    // the day fixed: the forecast ledger's dates for this state's published run (append-only; every version kept)
    const runFile = `docs/generated/runs/${st.toLowerCase()}.json`;
    const ledgerRows = readFileSync(join(root, LEDGER), "utf8").split("\n").filter((x) => x.includes(`"${runFile}"`))
      .map((x) => JSON.parse(x) as { date: string; run_id: string });
    const dates = ledgerRows.map((r) => r.date).sort();
    if (!dates.length) throw new Error(`${st}: no ${runFile} row in ${LEDGER}`);
    // Two runs of the same model version, named apart on the page: the app's state run (this bundle; it carries each
    // law's part) and the state's published run on the forecast ledger (the run file the briefs read). Their current-law
    // paths must be the same figures, or the page would set two different forecasts side by side.
    const latest = ledgerRows.filter((r) => r.date === dates.at(-1)).at(-1)!;
    const runDoc = json(root, runFile);
    if (runDoc.run_id !== latest.run_id) throw new Error(`${st}: ${runFile} is not the run the ledger's latest row records`);
    const rp = runDoc.baseline.five_year_total;
    const pq = bl.path.five_year.q as Q3;
    if (rp.p10 !== pq[0] || rp.p50 !== pq[1] || rp.p90 !== pq[2]) throw new Error(`${st}: the ledger run's current-law path differs from the app run's`);
    for (const [i, l] of (bl.laws as { id: string; treatment: string; part: { ptr: string; q: Q3 } | null }[]).entries()) {
      if (l.treatment !== "applied" || !l.part) continue;
      const full = (ledger.laws as Record<string, unknown>[]).find((x) => x.id === l.id);
      if (!full) throw new Error(`${l.id}: not in bills/ledger/${st}.json`);
      const law = bl.laws[i];
      laws.push({
        id: l.id, state: bl.state, state_name: ans.state, law: plainCodes(law.law), citation: law.citation,
        enacted: (full.enacted as string | undefined) ?? null, effective: law.effective, reach: plainCodes(law.reach), reading: plainCodes(law.reading),
        source_url: law.source_url, lever: (full.model_lever as string | undefined) ?? (full.levers as string[])[0]!,
        run_id: runId, run_command: ans.runs.current.command, run_src: `app/public/bundles/${st}/answers.json`,
        ledger_run_id: latest.run_id, ledger_run_file: runFile, ledger_command: runDoc.reproduce?.command ?? null,
        fixed: dates.at(-1)!, first_fixed: dates[0]!, ledger: LEDGER, years: ans.forecast_years,
        part: { q: l.part.q, src: blPath, ptr: `/laws/${i}/part/q` },
        path: { q: bl.path.five_year.q, src: blPath, ptr: "/path/five_year/q" },
        not_validated: plainCodes(bl.not_validated),
        delivery: rowsSt.length ? {
          source: SCORES,
          rows: rowsSt.map((r) => ({ year: r.year, forecast_q: r.forecast_q, actual: r.status === "scored" ? r.actual : null, status: r.status, due: r.due, run_id: r.run_id, fixed: r.fixed, actual_source: r.actual_source })),
        } : null,
      });
    }
  }
  return {
    schema_version: 1,
    about: "Promise and delivery: each enacted housing law the model carries with its own published figure, the figure as published, and actual permits beside it once the forecast log has scored them (validation/forecast_scores.jsonl). Built by app/scripts/build-promise.ts; nothing is scored here.",
    scores_file: SCORES, scores_present: rows.length > 0, laws,
  };
}

if (import.meta.main) {
  const text = JSON.stringify(buildPromise(), null, 1) + "\n";
  if (process.argv.includes("--check")) {
    if (readFileSync(join(ROOT, OUT), "utf8") !== text) { console.error(`${OUT} differs from a rebuild: run node app/scripts/build-promise.ts`); process.exit(1); }
    console.log(`${OUT} matches a rebuild`);
  } else {
    writeFileSync(join(ROOT, OUT), text);
    console.log(`wrote ${OUT}`);
  }
}
