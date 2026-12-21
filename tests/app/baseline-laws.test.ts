/** D-439: the "what's already in the baseline" bundle builder (app/scripts/build-baseline-laws.ts) on a synthetic run. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { buildBaselineLaws } from "../../app/scripts/build-baseline-laws.ts";
import { parseBaselineLaws } from "../../app/lib/baselineLaws.ts";

const reg = JSON.parse(readFileSync("bills/ledger/benchmark_register.json", "utf8"));
const ledgerText = readFileSync("bills/ledger/ks.json", "utf8");
const ledger = JSON.parse(ledgerText);
const r = (m: number) => ({ p10: m - 1, p50: m, p90: m + 1 });
const run = (withBlock: boolean) => ({ path: "x", sha256: "y", doc: { run_id: "r", baseline: { five_year_total: r(100) },
  ...(withBlock ? { baseline_laws: { ledger_sha256: createHash("sha256").update(ledgerText).digest("hex"), trend: { five_year_total: r(90) },
    laws: ledger.applied.map((id: string, i: number) => ({ id, five_year_total: r(4 + i) })) } } : {}) } });

test("parts cite the run's baseline_laws block; every ledger law is listed with where it sits", () => {
  const b = parseBaselineLaws(buildBaselineLaws("KS", "20", run(true), ledger, ledgerText, reg));
  assert.deepEqual(b.trend.five_year.q, [89, 90, 91]);
  assert.equal(b.laws.length, ledger.laws.length);
  const inside = b.laws.filter((l) => l.part);
  assert.deepEqual(inside.map((l) => l.part!.ptr), ["/baseline_laws/laws/0/five_year_total", "/baseline_laws/laws/1/five_year_total"]);
  assert.ok(b.laws.filter((l) => !l.part).every((l) => /own line|permit history/.test(l.placement)));
  assert.match(b.not_validated, /not been checked against observed permits/);
  assert.equal(Object.keys(b.benchmarks).length, 5);
});

test("a run without the law parts, or with another ledger, is refused", () => {
  assert.throws(() => buildBaselineLaws("KS", "20", run(false), ledger, ledgerText, reg), /no baseline_laws block/);
  const other = run(true); (other.doc as any).baseline_laws.ledger_sha256 = "0";
  assert.throws(() => buildBaselineLaws("KS", "20", other, ledger, ledgerText, reg), /is not bills\/ledger/);
});

test("New Hampshire's ADU benchmark reads as already state law with its citation", () => {
  const t = readFileSync("bills/ledger/nh.json", "utf8"), l = JSON.parse(t);
  const doc = { run_id: "r", baseline: { five_year_total: r(100) }, baseline_laws: { ledger_sha256: createHash("sha256").update(t).digest("hex"), trend: { five_year_total: r(90) },
    laws: l.applied.map((id: string) => ({ id, five_year_total: r(5) })) } };
  const b = buildBaselineLaws("NH", "33", { doc, path: "x", sha256: "y" }, l, t, reg);
  assert.equal(b.benchmarks.adu.label, "Already state law: RSA 674:71 to 674:73");
});

test("no decision or experiment code reaches the panel's sentences (the live check found Kansas HB 2088's reading ending in a code)", async () => {
  const { hasCode } = await import("../../app/lib/plain.ts");
  const b = buildBaselineLaws("KS", "20", run(true), ledger, ledgerText, reg);
  assert.ok(ledger.laws.some((l: { reading: string }) => hasCode(l.reading)), "the ledger keeps its codes");
  const { readdirSync, existsSync } = await import("node:fs");
  const shipped = readdirSync("app/public/bundles").map((d) => `app/public/bundles/${d}/baseline_laws.json`).filter((p) => existsSync(p));
  assert.ok(shipped.length > 20, `bundles checked: ${shipped.length}`);
  for (const x of [b, ...shipped.map((p) => parseBaselineLaws(JSON.parse(readFileSync(p, "utf8"))))]) {
    const shown = [x.rule, x.not_validated, x.path.label, x.trend.label, ...x.laws.flatMap((l: any) => [l.law, l.citation, l.reach, l.reading, l.placement, l.reason ?? ""]),
      ...Object.values(x.benchmarks).flatMap((r: any) => [r.label, r.note ?? "", ...[r.differs].flat()])];
    for (const s of shown) assert.ok(!hasCode(s) && !/\bsealed\b/.test(s), `${x.state}: ${s}`);
  }
});
