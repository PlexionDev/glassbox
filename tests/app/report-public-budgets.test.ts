import assert from "node:assert/strict";
import { test } from "node:test";
import { bundles } from "../../app/scripts/build-outputs.ts";
import { checkDoc, figuresOf, segsText, type Block } from "../../app/lib/outputs/doc.ts";
import { districtReport, makeCtx, type OutView } from "../../app/lib/outputs/generate.ts";

const state = { kind: "state", id: null } as const;
function report(policy: OutView["policy"], geo: OutView["geo"] = state, economy: OutView["economy"] = "typical") {
  const c = makeCtx(bundles(geo), { geo, policy, economy, user: {} });
  const d = districtReport(c);
  assert.deepEqual(checkDoc(d, c.r, { yours: false }), []);
  const tables = d.blocks.filter((b): b is Extract<Block, { b: "table" }> =>
    b.b === "table" && b.name.startsWith("public-budgets-"));
  const text = d.blocks.flatMap(b => b.b === "p" ? [segsText(b.segs)] : []).join(" ");
  const refs = figuresOf(d).filter(n => n.src === "fiscal" || n.src === "fiscald");
  assert.ok(!refs.some(n => n.ptr.includes("sum_across_levels")));
  return { text, tables, refs };
}

test("The full report keeps recurring local costs and receipts separate from construction revenue", () => {
  const { text, tables } = report("hb2186");
  assert.match(text, /official fiscal note.*does not estimate appropriations/);
  assert.match(text, /Each improvement was below one percent and counts as a tie/);
  for (const name of ["public-budgets-net-new", "public-budgets-gross"]) {
    const t = tables.find(t => t.name === name)!;
    assert.deepEqual(t.head.slice(1), ["Revenue per year ($)", "Service costs per year ($)", "Net per year ($)"]);
    assert.equal(t.rows.length, 4);
    assert.deepEqual(t.rows[0]!.slice(2).map(segsText), ["not counted", "no state net"]);
  }
  for (const [kind, path] of [["annual", "annual_revenue_at_build_out"], ["construction", "one_time_five_year"]]) {
    const t = tables.find(t => t.name === `public-budgets-${kind}-sources`)!;
    const refs = t.rows.flat(2).filter(s => typeof s !== "string" && s.t === "n");
    assert.ok(refs.length);
    for (const n of refs) {
      assert.ok(typeof n !== "string" && n.t === "n" && n.src === "fiscal");
      assert.ok(n.ptr.startsWith(`/scenarios/hb2186/state/${path}/`));
    }
    if (kind === "annual") {
      assert.equal(t.rows.filter(row => segsText(row[1]!) === "Property tax").length, 3);
    } else {
      const fees = t.rows.find(row => segsText(row[1]!).includes("impact fees"))!;
      assert.equal(segsText(fees[2]!), "not worked out");
    }
  }
});

test("Local reports never attach statewide tax components to a district or county", () => {
  for (const geo of [{ kind: "county", id: "42003" }, { kind: "house", id: "029" }, { kind: "senate", id: "037" }] as const) {
    const { text, tables, refs } = report("hb2186", geo, "downturn");
    assert.match(text, /typical economy only/);
    assert.match(text, /Line-by-line amounts and the sensitivities are computed statewide only/);
    assert.ok(tables.some(t => t.name === "public-budgets-one-time"));
    assert.ok(!tables.some(t => t.name.endsWith("-sources")));
    if (geo.kind !== "county") assert.ok(refs.some(n => n.src === "fiscald" && n.ptr.includes("annual_revenue_at_build_out")));
  }
});

test("Current law and reduced fees carry their own fiscal qualifications", () => {
  const current = report("current");
  assert.match(current.text, /new homes under current law/);
  assert.ok(!current.tables.some(t => t.name === "public-budgets-net-new"));
  for (const policy of ["fees", "fees_documented"] as const) {
    const { text, refs } = report(policy);
    assert.match(text, /fees given up on homes/);
    assert.ok(refs.some(n => n.ptr.endsWith("/fees_given_up_on_current_law_homes/p50")));
  }
});
