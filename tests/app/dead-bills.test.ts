/**
 * Why: Paul's ruling of 2026-12-10: the four Pennsylvania bills died at the end of the 2025 to 2026 session, so every
 *      screen says exactly "died at the end of the 2025 to 2026 session; analyzed as a proposal", and no dead bill is
 *      ever called pending. A last action may still be shown, but only as a dated fact from before the session ended.
 * What: searches every app bundle and every app source file for text about HB 2186, SB 1346, HB 2185 or HB 2155 that
 *       calls it pending, in committee or awaiting action, or that shows a committee referral or other last action as
 *       its current status; checks the policy view's status line and the outputs' status block put the died line first.
 */
import assert from "node:assert/strict";
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { parse } from "yaml";
import { encodedLine, type BillWatchFile } from "../../app/lib/billWatch.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const PUB = join(ROOT, "app", "public", "bundles");
const DIED = "died at the end of the 2025 to 2026 session; analyzed as a proposal";
const DEAD = { hb2186: "HB 2186", sb1346: "SB 1346", hb2185: "HB 2185", hb2155: "HB 2155" } as const;
const BILL = /\b(?:HB|SB|House Bill|Senate Bill)\s*(?:No\.\s*)?(?:2186|1346|2185|2155)\b|\b(?:hb2186|sb1346|hb2185|hb2155)\b/i;
/** Words that present a bill as still alive. */
const ALIVE = /\bpending\b|\bin committee\b|\bawaiting\b|\bstill (?:in|before)\b|\bin the Senate\)|\bpassed the House, in the Senate\b/i;
/** A legislative action written as a status: a committee referral, a reading, a tabling, a "Last action:" line. */
const ACTION = /\b[Rr]eferred to (?:the )?(?:House |Senate )?[A-Z]|\bLaid on the table\b|\bFirst consideration\b|\bLast action:/;
/** Fields that hold the dated record itself; the screens show them only after the died line (checked below). */
const RECORD_KEYS = new Set(["last_action", "history"]);

function files(dir: string, ext: RegExp, out: string[] = []): string[] {
  for (const n of readdirSync(dir)) {
    const p = join(dir, n);
    if (statSync(p).isDirectory()) files(p, ext, out);
    else if (ext.test(n)) out.push(p);
  }
  return out;
}

function walk(x: unknown, path: string, about: boolean, key: string, hits: string[]): void {
  if (Array.isArray(x)) { x.forEach((v, i) => walk(v, `${path}[${i}]`, about, key, hits)); return; }
  if (x && typeof x === "object") {
    const o = x as Record<string, unknown>;
    const here = about || Object.entries(o).some(([k, v]) => BILL.test(k) || (typeof v === "string" && BILL.test(v)));
    for (const [k, v] of Object.entries(o)) walk(v, `${path}.${k}`, here || BILL.test(k), k, hits);
    return;
  }
  if (typeof x !== "string" || !(about || BILL.test(x))) return;
  // a law-package check's own state ("pass", "flag for counsel", "pending"), not the bill's status
  if (key === "status" && /\.checks\[\d+\]\.status$/.test(path)) return;
  if (ALIVE.test(x)) hits.push(`${path}: ${x.slice(0, 140)}`);
  else if (ACTION.test(x) && !RECORD_KEYS.has(key) && !/Last action before the session ended/.test(x)) hits.push(`${path}: ${x.slice(0, 140)}`);
}

test("no app bundle calls a dead Pennsylvania bill pending or shows its last action as its status", () => {
  const hits: string[] = [];
  for (const f of files(PUB, /\.json$/)) {
    const raw = readFileSync(f, "utf8");
    if (!BILL.test(raw)) continue;
    walk(JSON.parse(raw) as unknown, f.slice(ROOT.length + 1), false, "", hits);
  }
  assert.deepEqual(hits, []);
});

test("no app source file calls a dead Pennsylvania bill pending or in committee", () => {
  const near = /\b(?:HB|SB) (?:2186|1346|2185|2155)\b[^\n]{0,120}?(?:\bpending\b|\bin committee\b|\bawaiting\b)|(?:\bpending\b|\bin committee\b)[^\n]{0,40}?\b(?:HB|SB) (?:2186|1346|2185|2155)\b/i;
  const hits = [...files(join(ROOT, "app", "src"), /\.tsx?$/), ...files(join(ROOT, "app", "lib"), /\.ts$/), join(ROOT, "app", "bundles.config.json")]
    .flatMap((f) => readFileSync(f, "utf8").split("\n").map((l, i) => ({ f, l, i })))
    .filter(({ l }) => near.test(l) && !/never (?:called )?pending|is never called pending/i.test(l))
    .map(({ f, l, i }) => `${f.slice(ROOT.length + 1)}:${i + 1}: ${l.trim().slice(0, 140)}`);
  assert.deepEqual(hits, []);
});

test("each dead bill carries Paul's words in the bill files, the bill watch and the law package", () => {
  const watch = JSON.parse(readFileSync(join(PUB, "bill_watch.json"), "utf8")) as BillWatchFile;
  const pa = JSON.parse(readFileSync(join(PUB, "pa", "bills.json"), "utf8")) as { bill_status: Record<string, { outcome?: string }> };
  for (const [id, name] of Object.entries(DEAD)) {
    const rules = parse(readFileSync(join(ROOT, "bills", "rules", `${id}.yaml`), "utf8")) as { status: { outcome: string } };
    const def = JSON.parse(readFileSync(join(ROOT, "bills", "definitions", `${id}.json`), "utf8")) as { status: { outcome: string } };
    assert.equal(rules.status.outcome, DIED, `${id} rules`);
    assert.equal(def.status.outcome, DIED, `${id} definition`);
    assert.equal(watch.states.PA!.encoded.find((e) => e.bill === id)?.outcome, DIED, `${id} bill watch`);
    if (pa.bill_status[name]) assert.equal(pa.bill_status[name]!.outcome, DIED, `${name} bills.json`);
  }
});

test("the policy view's status line says the bill died first; the last action follows only as a fact from before the session ended", () => {
  const watch = JSON.parse(readFileSync(join(PUB, "bill_watch.json"), "utf8")) as BillWatchFile;
  for (const [id, name] of Object.entries(DEAD)) {
    const line = encodedLine(watch, "PA", id)!.line;
    assert.ok(line.startsWith(`${name} ${DIED}. Last action before the session ended: `), line);
    assert.doesNotMatch(line, /pending|Last action:/i);
  }
  // a bill with no outcome keeps the plain last-action line
  const alive = structuredClone(watch);
  alive.states.PA!.encoded[0]!.outcome = null;
  assert.match(encodedLine(alive, "PA", alive.states.PA!.encoded[0]!.bill)!.line, /^Last action: /);
  // the policy view renders that line; the outputs pages read the outcome first
  const ws = readFileSync(join(ROOT, "app", "src", "components", "workspace", "Workspace.tsx"), "utf8");
  assert.match(ws, /<EncodedBillStatus watch=\{watch\} state=\{st\} bill=\{view\.policy\} \/>/);
  assert.match(readFileSync(join(ROOT, "app", "src", "components", "BillWatchList.tsx"), "utf8"), /const e = encodedLine\(watch, state, bill\);[\s\S]*?\{e\.line\}/);
  assert.match(readFileSync(join(ROOT, "app", "lib", "outputs", "generate.ts"), "utf8"), /if \(st\.outcome\) return \[p\("Status: ", c\.r\.q\("bills", `\$\{bp\}\/outcome`\)/);
});
