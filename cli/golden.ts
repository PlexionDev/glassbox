/**
 * Golden-output regression tests (docs/TUNING-PROGRAM.md §1): `make golden`, `make golden-ci`.
 *
 * What:   Runs reference states with a fixed seed and reduced draws, reduces each run output to a
 *         canonical form (every number rounded to 6 significant digits; run ID and provenance timestamps
 *         dropped), and compares its SHA-256 and a short headline summary with the committed golden file
 *         validation/golden/<mode>/run_<fips>.json. Any difference fails, listing the headline numbers that
 *         moved, unless it is accepted with `--accept E-NNN`, which must name an experiment in
 *         validation/experiments.json (the log explains every change to outputs), or, for a disclosed fix that is not an
 *         experiment, `--accept D-NNN`, which must name a row of docs/DECISIONS.md.
 * Why:    Tuning changes must never move results silently; same seed = same result is checked on every run.
 * Modes:  fixtures — PA, NH, RI on the committed offline samples (CI, empty environment);
 *         live — PA, NH plus five sample states (CA, TX, FL, OH, WA) on full data (local, `make data-live`).
 * Report-only blocks (E-081): top-level blocks that read results and feed nothing back (REPORT_ONLY, today the W6
 *         rent_price_effects block) are left out of the run hash, so adding one cannot move run_<fips>.json; each is
 *         hashed on its own into validation/golden/<mode>/report_<fips>.json, with the same --accept rule.
 * No-inspection states (D-157, validation/no_inspection.json; live mode: Washington): the stored summary holds salted
 *         hashes, not values, and changed fields print "changed (masked, D-157)" only, in stdout and the status file.
 *         A stored summary from before the rule is rewritten to hashes when its run hash matches (format only).
 * Output: validation/golden/<mode>/run_<fips>.json (hash + summary), report_<fips>.json (report-only blocks),
 *         outputs/golden/<mode>/status_<mode>.json (every check, with timings; not committed). The committed
 *         validation/golden/status_<mode>.json is written only with --accept or when it does not exist yet, so a
 *         check never modifies a tracked file.
 * Usage:  node cli/golden.ts [--mode fixtures|live] [--accept E-NNN]
 */

import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { parseArgs } from "node:util";
import { FREEZE_MANIFEST, pinnedProblems } from "./freeze-manifest.ts";
import { canon, changedFields, needsMasking, parseRun, resultLines, rewrittenGolden, storedSummary, summary, summaryFormat, withoutReportOnly, REPORT_ONLY, type Golden, type Result } from "./golden-lib.ts";

const { values } = parseArgs({ options: { mode: { type: "string", default: "live" }, accept: { type: "string" }, resummarize: { type: "boolean", default: false } } });
const mode = values.mode!;
const STATES = mode === "fixtures" ? ["42", "33", "44"] : ["42", "33", "06", "48", "12", "39", "53"];
const DRAWS = "300";
const SENS_DRAWS = "60";
const OUT = `outputs/golden/${mode}`;
// Fixture mode builds its own tables from the committed samples (never the live data/processed).
const DATA_DIR = mode === "fixtures" ? "outputs/golden/fixture-data" : "data";
const DIR = `validation/golden/${mode}`;

/** Rewrite the stored summary (hash already verified equal). */
function writeSummary(path: string, st: string, g: Golden, sum: Record<string, unknown>): void {
  writeFileSync(path, JSON.stringify(rewrittenGolden(st, g, sum), null, 1) + "\n");
}

function main(): void {
  if (values.resummarize) { // refresh headline summaries from the last outputs; hashes must still match
    for (const st of STATES) {
      const path = `${DIR}/run_${st}.json`;
      if (!existsSync(path)) continue;
      const g = JSON.parse(readFileSync(path, "utf8")) as Golden;
      const run = withoutReportOnly(parseRun(st, readFileSync(`${OUT}/run_${st}.json`, "utf8"), "last run output"));
      if (createHash("sha256").update(JSON.stringify(canon(run))).digest("hex") !== g.sha256) throw new Error(`${st}: last output does not match the golden hash`);
      writeSummary(path, st, g, summary(run));
    }
    return;
  }
  if (values.accept) {
    // An experiment (E-NNN in validation/experiments.json) or, for a disclosed fix that is not an experiment (D-256), a
    // decision (D-NNN with its own row in docs/DECISIONS.md; a lane's row such as "D-460 (repro lane) follow-up 3" too).
    if (/^D-\d{3}( \([a-z ]+\))?( follow-up( \d+)?)?$/.test(values.accept)) {
      if (!readFileSync("docs/DECISIONS.md", "utf8").split("\n").some((l) => l.startsWith(`| ${values.accept} |`))) throw new Error(`--accept ${values.accept}: no such decision in docs/DECISIONS.md`);
    } else {
      const log = JSON.parse(readFileSync("validation/experiments.json", "utf8")) as { experiments: { id: string }[] };
      if (!log.experiments.some((e) => e.id === values.accept)) throw new Error(`--accept ${values.accept}: no such experiment in validation/experiments.json`);
    }
  }
  if (mode === "live") { // D-280: the live goldens run on the inputs the freeze pins
    const bad = pinnedProblems();
    if (bad.length) throw new Error(`golden live: refused: a pinned input of the freeze manifest (${FREEZE_MANIFEST}) is missing or differs: ${bad.join("; ")}`);
  }
  mkdirSync(DIR, { recursive: true });
  if (mode === "fixtures") execFileSync("uv", ["run", "--frozen", "python", "-m", "pipeline.run", "--fixtures", "--data-dir", DATA_DIR], { stdio: "ignore" });
  const results: Record<string, Result> = {};
  for (const st of STATES) {
    const t0 = Date.now();
    // D-439: on fixture data cli/run.ts runs the trend alone (the samples hold none of the ledger levers' inputs).
    execFileSync("node", ["cli/run.ts", "--state", st, "--draws", DRAWS, "--sensitivity-draws", SENS_DRAWS, "--out-dir", OUT, "--data-dir", `${DATA_DIR}/processed`, "--sensitivity", "compute"], { stdio: "ignore" });
    const full = parseRun(st, readFileSync(`${OUT}/run_${st}.json`, "utf8"), "run output");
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
    const old = existsSync(path) ? (JSON.parse(readFileSync(path, "utf8")) as Golden) : undefined;
    if (old && old.sha256 === hash) {
      // D-157 format migration: same run hash, so only the stored summary's form changes (values -> hashes).
      if (needsMasking(st, old)) writeSummary(path, st, old, sum);
      results[st] = { status: reportStatus === "CHANGED" ? "REPORT CHANGED" : "match", report: reportStatus, seconds };
      continue;
    }
    const changed = old ? changedFields(st, old.summary, sum) : undefined;
    if (!old || values.accept) {
      writeFileSync(path, JSON.stringify({ state_fips: st, mode, draws: Number(DRAWS), sensitivity_draws: Number(SENS_DRAWS), sha256: hash,
        experiment: values.accept ?? "initial golden (pre-program baseline)", ...summaryFormat(st), summary: storedSummary(st, sum) }, null, 1) + "\n");
      results[st] = { status: old ? `accepted (${values.accept})` : "created", report: reportStatus, ...(changed ? { changed } : {}), seconds };
    } else {
      results[st] = { status: "CHANGED", report: reportStatus, changed, seconds };
    }
  }
  const passed = Object.values(results).filter((r) => r.status !== "CHANGED" && r.status !== "REPORT CHANGED" && r.report !== "CHANGED").length;
  // A check writes its status (with timings) under outputs/ only; the committed status file changes only when goldens
  // are accepted or created, so `make golden-ci` leaves the working tree clean (replication review, finding 16).
  const status = JSON.stringify({ mode, passed, total: STATES.length, states: results }, null, 1) + "\n";
  mkdirSync(OUT, { recursive: true });
  writeFileSync(`${OUT}/status_${mode}.json`, status);
  const committedStatus = `validation/golden/status_${mode}.json`;
  if (values.accept || !existsSync(committedStatus)) writeFileSync(committedStatus, status);
  for (const line of resultLines(results)) console.log(line);
  if (passed < STATES.length) {
    console.error("Golden outputs changed. Log an experiment that explains the change, then: node cli/golden.ts --mode " + mode + " --accept E-NNN");
    process.exit(1);
  }
}

main();
