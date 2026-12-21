// D-550 follow-up 3 (coordinator): one figure and one run ID for one bill, in the bill watch list and the stack too.
// A watched bill or a stacked pasted bill whose settings equal a reviewed bill's exactly (sameStoredBill) shows that
// bill's own published figure and run ID, the one in the documents and on the answer card; any other settings keep
// the lever grid's own figure and never a stored bill's.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { joinLevers, type LeversFile, type Settings } from "../../app/lib/levers.ts";
import { mapBill, partsOf, sameStoredBill } from "../../app/lib/billMapper.ts";
import { mappingOf, type BillWatchFile } from "../../app/lib/billWatch.ts";
import { ownResult, publishedResult, type OwnState } from "../../app/lib/ownScenario.ts";
import { stackView } from "../../app/lib/stack.ts";
import type { Geo, WorkspaceFile } from "../../app/lib/workspace.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const PA = join(ROOT, "app", "public", "bundles", "pa");
const J = (p: string) => JSON.parse(readFileSync(p, "utf8"));
const head = J(join(PA, "levers.json"));
const F: LeversFile = joinLevers(head, head.block_files.map((p: string) => J(join(PA, p))));
const W = J(join(PA, "workspace.json")) as WorkspaceFile;
const A = J(join(PA, "answers.json")) as { runs: Record<string, { run_id: string }>; choices: { id: string; conditions: { typical: { five_year: { p10: number; p50: number; p90: number } } } }[] };
const STATE: Geo = { kind: "state", id: null };
const card = (id: string) => { const f = A.choices.find((c) => c.id === id)!.conditions.typical.five_year; return [f.p10, f.p50, f.p90]; };
const src = (p: string) => readFileSync(join(ROOT, "app", "src", "components", p), "utf8");

test("stack: a pasted bill with HB 2186's settings shows HB 2186's published figure and run ID, the answer card's", () => {
  const m = mapBill(readFileSync(join(ROOT, "tests", "fixtures", "bill_mapper", "judge_adu_hb2186_levers.txt"), "utf8"));
  const part = partsOf(m, {}).find((p) => p.base === "adu")!;
  const v = stackView(null, F, ["hb2185"], null, [part], STATE, "Pennsylvania", "Read by the written rules", W);
  const it = v.items.find((x) => x.kind === "mapped")!;
  assert.deepEqual(it.figure!.q, card("hb2186"));
  assert.equal(it.run, A.runs.hb2186!.run_id);
  assert.match(it.how!, new RegExp(`HB 2186's own published run \\(${A.runs.hb2186!.run_id}\\)`));
});

test("stack: SB 1346's settings read SB 1346's published run; other settings keep the grid figure with no published run", () => {
  const sb: OwnState = { base: "adu", user: { adu_reach: "excluded", adu_clock: "on" } as Settings };
  const other: OwnState = { base: "adu", user: { setbacks: "bill_4ft" } as Settings };
  assert.equal(sameStoredBill(other), null);
  const v = stackView(null, F, [], null, [sb, other], STATE, "Pennsylvania", "Read by the written rules", W);
  const [a, b] = v.items.filter((x) => x.kind === "mapped");
  assert.deepEqual(a!.figure!.q, card("sb1346"));
  assert.equal(a!.run, A.runs.sb1346!.run_id);
  assert.equal(b!.run, null);
  assert.equal(b!.how, null);
  assert.deepEqual(b!.figure, ownResult(F, other, STATE, "Pennsylvania").figure);
  // with no published extract the stack keeps the grid figure and shows no run line
  const plain = stackView(null, F, [], null, [sb], STATE, "Pennsylvania", "Read by the written rules");
  assert.equal(plain.items[0]!.how, null);
});

test("bill watch: every watched bill's part shows a reviewed bill's published figure only on an exact match", () => {
  const watch = J(join(ROOT, "app", "public", "bundles", "bill_watch.json")) as BillWatchFile;
  const bills = Object.values(watch.states).flatMap((w) => w.new_bills ?? []);
  let parts = 0, matched = 0;
  for (const b of bills) {
    if (!b.mapping) continue;
    for (const p of partsOf(mappingOf(b.mapping), {})) {
      parts++;
      const same = sameStoredBill(p);
      if (!same) continue;
      // the published figure read is that same policy's, never another bill's; a reviewed bill's equals its answer card
      const r = publishedResult(W, same.policy, same.name, STATE, "Pennsylvania");
      if (!A.runs[same.policy]) continue; // a benchmark (the transit benchmark): no bill card to compare with
      matched++;
      assert.deepEqual(r!.figure!.q, card(same.policy), `${b.number}: ${same.name}`);
      assert.equal(r!.run, A.runs[same.policy]!.run_id);
    }
  }
  assert.ok(parts > 0, "at least one watched bill has mapped parts");
  assert.ok(matched > 0, "at least one watched bill reads a reviewed bill's settings");
});

test("the watch list and the stack receive the published extract from the workspace", () => {
  const ws = src("workspace/Workspace.tsx");
  // The PA watch now lives in a disclosure. Other states must receive neither the PA
  // assumptions nor the PA figures, even when a PA scenario was selected previously.
  assert.equal(ws.match(/<BillWatchList\b/g)?.length, 2);
  assert.match(ws, /\{st === "PA" \? <details[^>]*>\s*<summary>[^<]*<\/summary>\s*<BillWatchList [^>]*state=\{st\} f=\{lv\} published=\{ws\} geo=\{view\.geo\}[^>]*\/>\s*<\/details> : <BillWatchList [^>]*state=\{st\} f=\{null\} published=\{null\} geo=\{view\.geo\}[^>]*\/>\}/);
  assert.match(ws, /<ScenarioStack [^>]*published=\{ws\}/);
  const bw = src("BillWatchList.tsx");
  assert.match(bw, /<MappedBillView [^>]*published=\{published\}/);
  assert.match(bw, /<WatchedRow [^>]*published=\{published\}/);
  assert.match(src("ScenarioStack.tsx"), /stackView\([^)]*, published\)/);
  assert.match(src("ScenarioStack.tsx"), /data-stack-run=/);
});
