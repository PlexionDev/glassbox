import assert from "node:assert/strict";
import { test } from "node:test";
import { checkDoc, figuresOf, segsText } from "../../app/lib/outputs/doc.ts";
import { generate, makeCtx, type OutView } from "../../app/lib/outputs/generate.ts";
import { bundles } from "../../app/scripts/build-outputs.ts";

function checked(policy: OutView["policy"], kind: "report" | "paper", geo: OutView["geo"] = { kind: "house", id: "029" }) {
  const ctx = makeCtx(bundles(geo), { geo, policy, economy: "typical", user: {} });
  const doc = generate(ctx, kind);
  assert.deepEqual(checkDoc(doc, ctx.r, { yours: false }), []);
  const text = doc.blocks.flatMap((b) => b.b === "p" ? [segsText(b.segs)] : b.b === "table" ? [segsText(b.caption)] : []).join("\n");
  return { text, refs: figuresOf(doc), ctx };
}

test("ADU reports qualify statewide sensitivity on the measure actually tested", () => {
  for (const policy of ["hb2186", "sb1346"] as const) for (const kind of ["report", "paper"] as const) {
    const { text, refs, ctx } = checked(policy, kind);
    assert.ok(text.includes(ctx.choice!.sensitivity_measure!.label));
    assert.match(text, /cannot quantify uncertainty in the whole bill/);
    assert.equal(text.includes("omits the bill's municipal exclusions"), policy === "sb1346");
    assert.ok(refs.some((n) => n.src === "ans" && n.ptr === `/choices/${ctx.ci}/sensitivity_measure/p50`));
  }
  assert.doesNotMatch(checked("hb2185", "report").text, /cannot quantify uncertainty in the whole bill/);
});

test("a district's fiscal sample, paired medians and source years stay with the printed tables", () => {
  const { text, refs } = checked("hb2186", "report");
  assert.match(text, /change in each simulation, then take the median/);
  assert.match(text, /subtracts costs from revenue in each simulation/);
  assert.match(text, /district simulations.*can differ from the full housing forecast/);
  assert.ok(refs.some((n) => n.src === "fiscald" && n.ptr === "/parts_source/draws_used"));
  assert.match(text, /ACS .*Census building permits from \d{4} to \d{4}/);
  assert.doesNotMatch(checked("hb2186", "report", { kind: "state", id: null }).text, /sample of .*district simulations/);
});
