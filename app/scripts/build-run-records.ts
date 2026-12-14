/**
 * The app's own run files' reproduce blocks, committed (D-443): validation/app_run_records.json.
 *
 * What: the runs the app's bundles were built from live under outputs/, which is generated output and is not committed
 *       (git-ignored; Rules Gate R4), whatever a file's size. Each is recorded here by its SHA-256, with the command that
 *       rebuilds it; its committed quantiles (validation/repro/quantiles, tools/repro_quantiles.py) are what a rerun must
 *       match. For every run a bundle names (the answer
 *       bundles' runs, the state pages' runs, the funnel's run, the area bundle's runs), this finds its run file under
 *       outputs/app-runs/ or outputs/funnel_geo/runs/ by run ID, checks the file's SHA-256 against the hash the bundle
 *       already records for that run, and copies, only when they match, the path, size, SHA-256 and the file's own
 *       reproduce block (command, model code, assumption versions, data mode, data versions). A run whose file is not in
 *       this checkout keeps its committed entry when that entry's SHA-256 is still the one its bundle records. A run with
 *       no file or no matching hash is listed under `not_found` with the reason. Nothing is computed.
 * Run:  node app/scripts/build-run-records.ts            (writes the record; needs outputs/)
 *       node app/scripts/build-run-records.ts --check    (fails when the record differs from the run files present)
 */
import { createHash } from "node:crypto";
import { existsSync, readdirSync, readFileSync, statSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = join(fileURLToPath(new URL(".", import.meta.url)), "..", "..");
export const RUN_RECORDS = "validation/app_run_records.json";
const J = (p: string) => JSON.parse(readFileSync(join(ROOT, p), "utf8")) as Record<string, unknown>;

interface Wanted { run_id: string; sha256: string; where: string }
export interface RunRecordFile {
  about: string;
  runs: { run_id: string; path: string; bytes: number; sha256: string; named_by: string[]; reproduce: Record<string, unknown> }[];
  not_found: { run_id: string; named_by: string[]; reason: string }[];
}

/** Every run a bundle names, with the SHA-256 the bundle records for its file. */
export function wantedRuns(): Wanted[] {
  const out: Wanted[] = [];
  const idx = J("app/public/bundles/index.json") as { states: { abbr: string }[] };
  for (const { abbr } of idx.states) {
    const st = abbr.toLowerCase();
    const a = `app/public/bundles/${st}/answers.json`;
    if (existsSync(join(ROOT, a))) for (const [k, r] of Object.entries((J(a) as { runs: Record<string, { run_id: string; run_json_sha256: string }> }).runs)) out.push({ run_id: r.run_id, sha256: r.run_json_sha256, where: `bundles/${st}/answers.json#/runs/${k}` });
    const sp = `app/public/bundles/${st}/state_panel.json`;
    if (existsSync(join(ROOT, sp))) for (const [k, r] of Object.entries((J(sp) as { runs: Record<string, { run_id: string; sha256: string }> }).runs)) out.push({ run_id: r.run_id, sha256: r.sha256, where: `bundles/${st}/state_panel.json#/runs/${k}` });
  }
  for (const [k, r] of Object.entries((J("app/public/bundles/pa/workspace.json") as { runs: Record<string, { run_id: string; sha256: string }> }).runs)) out.push({ run_id: r.run_id, sha256: r.sha256, where: `bundles/pa/workspace.json#/runs/${k}` });
  const fg = (J("app/public/bundles/pa/funnel_geo/index.json") as { run: { run_id: string; sha256: string } }).run;
  out.push({ run_id: fg.run_id, sha256: fg.sha256, where: "bundles/pa/funnel_geo/index.json#/run" });
  return out;
}

function runFiles(): string[] {
  const out: string[] = [];
  for (const base of ["outputs/app-runs", "outputs/funnel_geo/runs"]) {
    const dir = join(ROOT, base);
    if (!existsSync(dir)) continue;
    for (const d of readdirSync(dir).sort()) {
      const sub = join(dir, d);
      if (!statSync(sub).isDirectory()) continue;
      for (const f of readdirSync(sub).sort()) if (/^run_\d+\.json$/.test(f)) out.push(`${base}/${d}/${f}`);
    }
  }
  return out;
}

export function buildRunRecords(): RunRecordFile {
  const wanted = wantedRuns();
  const ids = [...new Set(wanted.map((w) => w.run_id))].sort();
  const byId = new Map<string, { path: string; text: Buffer }[]>();
  for (const f of runFiles()) {
    const text = readFileSync(join(ROOT, f));
    const m = /"run_id"\s*:\s*"([0-9a-f]{12})"/.exec(text.subarray(0, 4096).toString("utf8")) ?? /"run_id"\s*:\s*"([0-9a-f]{12})"/.exec(text.toString("utf8"));
    if (m && ids.includes(m[1]!)) byId.set(m[1]!, [...(byId.get(m[1]!) ?? []), { path: f, text }]);
  }
  // a checkout without some run files (a worktree holding only its own lane's runs) keeps the committed entry of a run
  // whose file is absent here, as long as its SHA-256 is still the one its bundle records (copied, never recomputed)
  const committed = existsSync(join(ROOT, RUN_RECORDS)) ? (J(RUN_RECORDS) as unknown as RunRecordFile).runs : [];
  const runs: RunRecordFile["runs"] = [], notFound: RunRecordFile["not_found"] = [];
  for (const id of ids) {
    const named = wanted.filter((w) => w.run_id === id);
    const hashes = new Set(named.map((w) => w.sha256).filter(Boolean));
    const hit = (byId.get(id) ?? []).map((c) => ({ ...c, sha: createHash("sha256").update(c.text).digest("hex") })).find((c) => hashes.has(c.sha));
    const kept = !hit && !byId.has(id) ? committed.find((r) => r.run_id === id && hashes.has(r.sha256) && !existsSync(join(ROOT, r.path))) : undefined;
    if (kept) { runs.push({ ...kept, named_by: named.map((w) => w.where) }); continue; }
    if (!hit) {
      notFound.push({ run_id: id, named_by: named.map((w) => w.where), reason: byId.has(id) ? "a run file with this run ID exists, but its SHA-256 matches no hash a bundle records" : "no run file with this run ID under outputs/" });
      continue;
    }
    const doc = JSON.parse(hit.text.toString("utf8")) as { reproduce?: Record<string, unknown> };
    const r = doc.reproduce ?? {};
    const keep = Object.fromEntries(["command", "model_code_sha256", "assumptions_versions", "data_mode", "data_versions"].filter((k) => k in r).map((k) => [k, r[k]]));
    runs.push({ run_id: id, path: hit.path, bytes: hit.text.length, sha256: hit.sha, named_by: named.map((w) => w.where), reproduce: keep });
  }
  return {
    about: "The app's run files' reproduce blocks (app/scripts/build-run-records.ts, D-443). Run files under outputs/ are generated output and are not committed; each is recorded by its path, size, SHA-256 (matching the hash its bundle records) and its own reproduce block, whose command rebuilds it, and its committed quantiles in validation/repro/quantiles are what a rerun must match.",
    runs, not_found: notFound,
  };
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  const text = JSON.stringify(buildRunRecords(), null, 1) + "\n";
  const out = join(ROOT, RUN_RECORDS);
  if (process.argv.includes("--check")) {
    if ((existsSync(out) ? readFileSync(out, "utf8") : "") !== text) { console.error(`${RUN_RECORDS} differs from the run files under outputs/`); process.exit(1); }
    console.log(`${RUN_RECORDS} is current`);
  } else { writeFileSync(out, text); console.log(`wrote ${RUN_RECORDS} (${text.length} bytes)`); }
}
