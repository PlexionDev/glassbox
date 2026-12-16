/**
 * "What's already in the baseline" bundle (D-439, E-198): for each state with a law ledger (bills/ledger/<abbr>.json),
 * the current-law path split into its trend part and each ledger law's part, every ledger law with where it sits
 * (inside the path, its own line, or in the permit history) and why, and the statewide-reform register row for the
 * five benchmarks (a benchmark that is already state law says so with its citation instead of a number).
 *
 * What:   reads the state's current run (outputs/app-runs/<abbr>-current/run_<fips>.json, the run behind its answer
 *         bundle), its ledger and bills/ledger/benchmark_register.json; writes app/public/bundles/<abbr>/baseline_laws.json.
 *         Every figure is a cite { run, ptr, q } into the run file (R14). Refuses a run whose law parts do not match the
 *         ledger (a run made before the ledger, or with --baseline-laws none), and a run whose path is not the trend
 *         plus its law parts at the median of each part's own range is not checked here (that identity is draw by draw
 *         in the run: tests/model/law-ledger.test.ts). Every sentence the panel shows goes through plainCodes (no
 *         decision or experiment number on screen; the ledger keeps its codes).
 * Run:    node app/scripts/build-baseline-laws.ts [--only PA,NH,KS]   (after the state's current run is made)
 */
import { createHash } from "node:crypto";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { deadBills } from "./build-bundles.ts";
import { plainCodes } from "../lib/plain.ts";

type J = Record<string, any>; // eslint-disable-line @typescript-eslint/no-explicit-any
const ROOT = join(dirname(fileURLToPath(import.meta.url)), "../..");
const sha = (t: string) => createHash("sha256").update(t).digest("hex");
const q = (r: J) => [r.p10, r.p50, r.p90] as [number, number, number];

export const PLACEMENT_TEXT: Record<string, string> = {
  applied: "Already state law: inside the current-law path (only the part of its ramp-up the 2023 to 2025 permits do not already show), never added again as a scenario",
  in_history: "Already in the permit history the path is fitted to; nothing added",
  not_modelled: "Shown as its own line; not inside the path",
};
export const REGISTER_TEXT: Record<string, string> = {
  state_law: "Already state law", partial_state_law: "Partly state law", none_in_screen: "Not state law (none found)", not_checked: "Not checked yet",
};
export const NOT_VALIDATED = "The law parts have not been checked against observed permits: no held-out reform episodes are yet available to test them.";

export function buildBaselineLaws(abbr: string, fips: string, run: { doc: J; path: string; sha256: string }, ledger: J, ledgerText: string, register: J): J {
  const applied = (ledger.laws as J[]).filter((l) => l.treatment === "applied");
  const bl = run.doc.baseline_laws as J | undefined;
  if (applied.length && !bl) throw new Error(`${abbr}: ${run.path} has no baseline_laws block but the ledger applies ${applied.length} laws (rerun the state's current run with this model)`);
  if (bl && bl.ledger_sha256 !== sha(ledgerText)) throw new Error(`${abbr}: the run's ledger (${bl.ledger_sha256}) is not bills/ledger/${abbr.toLowerCase()}.json`);
  if (bl && JSON.stringify((bl.laws as J[]).map((x) => x.id)) !== JSON.stringify(applied.map((l) => l.id))) throw new Error(`${abbr}: the run's law parts differ from the ledger's applied laws`);
  const cite = (ptr: string, r: J) => ({ run: "current", ptr, q: q(r) });
  const total = cite("/baseline/five_year_total", run.doc.baseline.five_year_total);
  const trend = bl ? cite("/baseline_laws/trend/five_year_total", bl.trend.five_year_total) : total;
  const reg = register.states[abbr] as J;
  return {
    schema_version: 1, decision: "D-439", experiment: "E-198", state: abbr, state_fips: fips,
    runs: { current: { path: run.path, run_id: run.doc.run_id, run_json_sha256: run.sha256 } },
    ledger: { path: `bills/ledger/${abbr.toLowerCase()}.json`, sha256: sha(ledgerText), as_of: ledger.as_of, screen: ledger.screen.window },
    rule: plainCodes(ledger.rule.text), not_validated: NOT_VALIDATED,
    path: { label: "Current-law path, five years", five_year: total },
    trend: { label: "Trend part (the permit history carried forward)", five_year: trend },
    laws: (ledger.laws as J[]).map((l) => {
      const i = applied.findIndex((a) => a.id === l.id);
      return { id: l.id, law: plainCodes(l.law), citation: l.citation, effective: l.effective_date ?? "not established", effective_basis: l.effective_basis ? plainCodes(l.effective_basis) : l.effective_basis, reach: plainCodes(l.reach),
        mandate: l.mandate, placement: PLACEMENT_TEXT[l.treatment], treatment: l.treatment, reading: plainCodes(l.reading), reason: l.reason ? plainCodes(l.reason) : null,
        source_url: l.source?.url ?? null,
        part: i >= 0 ? cite(`/baseline_laws/laws/${i}/five_year_total`, bl!.laws[i].five_year_total) : null };
    }),
    already_state_law: (reg.applied_laws as J[]).map((a) => ({ id: a.id, lever: a.lever, label: `Already state law: ${a.citation}`, effective: a.effective_date })),
    // differs is always a list (the register stores one sentence for some states; the panel joins the list)
    benchmarks: Object.fromEntries(Object.entries(reg.levers as J).map(([k, r]) => [k, {
      status: r.status, label: r.status === "state_law" || r.status === "partial_state_law" ? `${REGISTER_TEXT[r.status]}: ${r.citation}` : REGISTER_TEXT[r.status],
      differs: (Array.isArray(r.differs) ? r.differs as string[] : typeof r.differs === "string" ? [r.differs] : []).map(plainCodes), note: r.note ? plainCodes(r.note) : null, citation: r.citation ?? null, effective: r.effective_date ?? null, fetched: !!r.fetched }])),
  };
}

function main(): void {
  const i = process.argv.indexOf("--only");
  const only = i > 0 ? process.argv[i + 1]!.split(",") : null;
  const register = JSON.parse(readFileSync(join(ROOT, "bills/ledger/benchmark_register.json"), "utf8")) as J;
  for (const [abbr, s] of Object.entries(register.states as Record<string, J>)) {
    if (!s.ledger || (only && !only.includes(abbr))) continue;
    const folder = abbr.toLowerCase();
    const path = `outputs/app-runs/${folder}-current/run_${s.fips}.json`;
    if (!existsSync(join(ROOT, path))) throw new Error(`${abbr}: ${path} missing (app/scripts/build-bundles.ts --run)`);
    const text = readFileSync(join(ROOT, path), "utf8");
    const ledgerText = readFileSync(join(ROOT, s.ledger), "utf8");
    const out = buildBaselineLaws(abbr, s.fips, { doc: JSON.parse(text), path, sha256: sha(text) }, JSON.parse(ledgerText), ledgerText, register);
    const dest = join(ROOT, "app/public/bundles", folder, "baseline_laws.json");
    mkdirSync(dirname(dest), { recursive: true });
    writeFileSync(dest, deadBills(JSON.stringify(out, null, 1)) + "\n");
    console.log(`${abbr}: ${out.laws.length} ledger laws, ${out.laws.filter((l: J) => l.part).length} inside the path`);
  }
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) main();
