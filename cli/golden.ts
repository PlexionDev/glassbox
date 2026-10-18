/**
 * Golden-output regression tests (docs/TUNING-PROGRAM.md §1): `make golden`, `make golden-ci`.
 *
 * What:   Runs reference states with a fixed seed and reduced draws, reduces each run output to a
 *         canonical form (every number rounded to 6 significant digits; run ID and provenance timestamps
 *         dropped), and compares its SHA-256 and a short headline summary with the committed golden file
 *         validation/golden/<mode>/run_<fips>.json. Any difference fails, listing the headline numbers that
 *         moved, unless it is accepted with `--accept E-NNN`, which must name an experiment in
 *         validation/experiments.json (the log explains every change to outputs).
 * Why:    Tuning changes must never move results silently; same seed = same result is checked on every run.
 * Modes:  fixtures — PA, NH, RI on the committed offline samples (CI, empty environment);
 *         live — PA, NH plus five sample states (CA, TX, FL, OH, WA) on full data (local, `make data-live`).
 * Report-only blocks (E-081): top-level blocks that read results and feed nothing back (REPORT_ONLY, today the W6
 *         rent_price_effects block) are left out of the run hash, so adding one cannot move run_<fips>.json; each is
 *         hashed on its own into validation/golden/<mode>/report_<fips>.json, with the same --accept rule.
 * Output: validation/golden/<mode>/run_<fips>.json (hash + summary), report_<fips>.json (report-only blocks),
 *         validation/golden/status_<mode>.json.
 * Usage:  node cli/golden.ts [--mode fixtures|live] [--accept E-NNN]
 */

import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { parseArgs } from "node:util";

const { values } = parseArgs({ options: { mode: { type: "string", default: "live" }, accept: { type: "string" }, resummarize: { type: "boolean", default: false } } });
const mode = values.mode!;
const STATES = mode === "fixtures" ? ["42", "33", "44"] : ["42", "33", "06", "48", "12", "39", "53"];
const DRAWS = "300";
const SENS_DRAWS = "60";
const OUT = `outputs/golden/${mode}`;
// Fixture mode builds its own tables from the committed samples (never the live data/processed).
const DATA_DIR = mode === "fixtures" ? "outputs/golden/fixture-data" : "data";
const DIR = `validation/golden/${mode}`;
const DROP = new Set(["run_id", "reproduce"]);
/** Top-level report-only blocks: hashed separately (report_<fips>.json), never part of the run hash. Only add a key
 *  that is NEW to the run output: listing an existing key would silently drop it from the run hash. */
const REPORT_ONLY = ["rent_price_effects", "long_range_context"];

/** Canonical form: keys sorted, numbers to 6 significant digits, volatile keys dropped. */
function canon(x: unknown): unknown {
  if (typeof x === "number") return Number.isFinite(x) ? Number(x.toPrecision(6)) : String(x);
  if (Array.isArray(x)) return x.map(canon);
  if (x && typeof x === "object") {
    return Object.fromEntries(Object.keys(x).filter((k) => !DROP.has(k)).sort().map((k) => [k, canon((x as Record<string, unknown>)[k])]));
  }
  return x;
}

type Run = Record<string, any>;
const withoutReportOnly = (r: Run): Run => Object.fromEntries(Object.entries(r).filter(([k]) => !REPORT_ONLY.includes(k)));
/** Headline numbers shown when a golden test fails (where the change landed). */
function summary(r: Run): Record<string, number | string> {
  const s: Record<string, number | string> = {
    baseline_p50: r.baseline.five_year_total.p50, baseline_p10: r.baseline.five_year_total.p10, baseline_p90: r.baseline.five_year_total.p90,
  };
  for (const sc of r.scenarios) s[`${sc.scenario}_five_year_p50`] = sc.increment_vs_baseline.five_year_total.p50;
  if (r.value_gap?.net_homes_five_year?.total) s.net_homes_p50 = r.value_gap.net_homes_five_year.total.p50;
  // E-088: manufactured homes placed, a separate line (not in permit counts); new keys, existing ones unchanged.
  const mh = r.value_gap?.net_homes_five_year?.manufactured_homes_placed_not_in_permit_counts;
  if (mh) { s.mh_placed_p50 = mh.five_year.p50; s.net_homes_with_mh_placed_p50 = r.value_gap.net_homes_five_year.total_with_manufactured_homes_placed.p50; }
  // E-116: the federal LIHTC expansion, a separate line (not in the permit baseline); new keys, existing ones unchanged.
  const lx = r.value_gap?.net_homes_five_year?.federal_lihtc_expansion_current_law_from_2026;
  if (lx) { s.lihtc_expansion_p50 = lx.five_year.p50; s.net_homes_with_lihtc_expansion_p50 = r.value_gap.net_homes_five_year.total_with_federal_lihtc_expansion.p50; }
  if (r.value_gap?.constraint_counts) for (const [k, v] of Object.entries(r.value_gap.constraint_counts)) s[`constraint_${k}`] = v as number;
  const dem = r.demographics?.counties as Run[] | undefined;
  if (dem?.length) s.demographic_counties = dem.length;
  s.napkin_ok = String(r.napkin_check.ok);
  return Object.fromEntries(Object.entries(s).map(([k, v]) => [k, typeof v === "number" ? Number(v.toPrecision(6)) : v]));
}

function main(): void {
  if (values.resummarize) { // refresh headline summaries from the last outputs; hashes must still match
    for (const st of STATES) {
      const path = `${DIR}/run_${st}.json`;
      if (!existsSync(path)) continue;
      const g = JSON.parse(readFileSync(path, "utf8"));
      const run = withoutReportOnly(JSON.parse(readFileSync(`${OUT}/run_${st}.json`, "utf8")) as Run);
      if (createHash("sha256").update(JSON.stringify(canon(run))).digest("hex") !== g.sha256) throw new Error(`${st}: last output does not match the golden hash`);
      writeFileSync(path, JSON.stringify({ ...g, summary: summary(run) }, null, 1) + "\n");
    }
    return;
  }
  if (values.accept) {
    const log = JSON.parse(readFileSync("validation/experiments.json", "utf8")) as { experiments: { id: string }[] };
    if (!log.experiments.some((e) => e.id === values.accept)) throw new Error(`--accept ${values.accept}: no such experiment in validation/experiments.json`);
  }
  mkdirSync(DIR, { recursive: true });
  if (mode === "fixtures") execFileSync("uv", ["run", "--frozen", "python", "-m", "pipeline.run", "--fixtures", "--data-dir", DATA_DIR], { stdio: "ignore" });
  const results: Record<string, { status: string; report?: string; changed?: Record<string, [unknown, unknown]>; seconds: number }> = {};
  for (const st of STATES) {
    const t0 = Date.now();
    execFileSync("node", ["cli/run.ts", "--state", st, "--draws", DRAWS, "--sensitivity-draws", SENS_DRAWS, "--out-dir", OUT, "--data-dir", `${DATA_DIR}/processed`, "--sensitivity", "compute"], { stdio: "ignore" });
    const full = JSON.parse(readFileSync(`${OUT}/run_${st}.json`, "utf8")) as Run;
    const run = withoutReportOnly(full);
    const hash = createHash("sha256").update(JSON.stringify(canon(run))).digest("hex");
    const report = Object.fromEntries(REPORT_ONLY.filter((k) => k in full).map((k) => [k, full[k]]));
    const reportHash = createHash("sha256").update(JSON.stringify(canon(report))).digest("hex");
    const reportPath = `${DIR}/report_${st}.json`;
    const oldReport = existsSync(reportPath) ? (JSON.parse(readFileSync(reportPath, "utf8")) as { sha256: string }) : undefined;
    let reportStatus = "match";
    if (!oldReport || oldReport.sha256 !== reportHash) {
      if (!oldReport || values.accept) {
        writeFileSync(reportPath, JSON.stringify({ state_fips: st, mode, draws: Number(DRAWS), blocks: Object.keys(report), sha256: reportHash,
          experiment: values.accept ?? "initial report golden" }, null, 1) + "\n");
        reportStatus = oldReport ? `accepted (${values.accept})` : "created";
      } else reportStatus = "CHANGED";
    }
    const sum = summary(run);
    const path = `${DIR}/run_${st}.json`;
    const seconds = Math.round((Date.now() - t0) / 100) / 10;
    const old = existsSync(path) ? (JSON.parse(readFileSync(path, "utf8")) as { sha256: string; summary: Record<string, unknown>; experiment: string }) : undefined;
    if (old && old.sha256 === hash) { results[st] = { status: reportStatus === "CHANGED" ? "REPORT CHANGED" : "match", report: reportStatus, seconds }; continue; }
    const changed = old ? Object.fromEntries(Object.keys({ ...old.summary, ...sum }).filter((k) => old.summary[k] !== sum[k]).map((k) => [k, [old.summary[k], sum[k]] as [unknown, unknown]])) : undefined;
    if (!old || values.accept) {
      writeFileSync(path, JSON.stringify({ state_fips: st, mode, draws: Number(DRAWS), sensitivity_draws: Number(SENS_DRAWS), sha256: hash,
        experiment: values.accept ?? "initial golden (pre-program baseline)", summary: sum }, null, 1) + "\n");
      results[st] = { status: old ? `accepted (${values.accept})` : "created", report: reportStatus, ...(changed ? { changed } : {}), seconds };
    } else {
      results[st] = { status: "CHANGED", report: reportStatus, changed, seconds };
    }
  }
  const passed = Object.values(results).filter((r) => r.status !== "CHANGED" && r.status !== "REPORT CHANGED" && r.report !== "CHANGED").length;
  writeFileSync(`validation/golden/status_${mode}.json`, JSON.stringify({ mode, passed, total: STATES.length, states: results }, null, 1) + "\n");
  for (const [st, r] of Object.entries(results)) {
    console.log(`${st}: ${r.status}; report-only blocks: ${r.report} (${r.seconds}s)`);
    if (r.changed) for (const [k, [a, b]] of Object.entries(r.changed)) console.log(`    ${k}: ${a} → ${b}`);
  }
  if (passed < STATES.length) {
    console.error("Golden outputs changed. Log an experiment that explains the change, then: node cli/golden.ts --mode " + mode + " --accept E-NNN");
    process.exit(1);
  }
}

main();
