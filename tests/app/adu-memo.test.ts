import assert from "node:assert/strict";
import { test } from "node:test";
import { bundles } from "../../app/scripts/build-outputs.ts";
import { briefingMemo, makeCtx } from "../../app/lib/outputs/generate.ts";
import { checkDoc, figuresOf, segsText } from "../../app/lib/outputs/doc.ts";

test("Pennsylvania ADU memos isolate city coverage and cite the ADU track record", () => {
  const geo = { kind: "state", id: null } as const;
  const b = bundles(geo);
  const family = b.economic!.by_family.findIndex(row => row.label === "ADU");
  for (const policy of ["hb2186", "sb1346", "hb2185"] as const) {
    const c = makeCtx(b, { geo, policy, economy: "typical", user: {} });
    const d = briefingMemo(c);
    assert.deepEqual(checkDoc(d, c.r, { yours: false }), []);
    const figures = figuresOf(d).filter(x => x.src === "economic");
    if (policy === "hb2185") {
      assert.equal(figures.length, 0);
      continue;
    }
    assert.equal(d.sources.economic, "app/public/bundles/economic_evidence.json");
    assert.deepEqual(figures.map(x => x.ptr), [
      ...[1, 0, 2].map(i => `/reach/all_types/paired/${i}`),
      `/by_family/${family}/wins`, `/by_family/${family}/n`,
    ]);
    const text = d.blocks.flatMap(block => block.b === "list" ? block.items.map(segsText) :
      block.b === "p" ? [segsText(block.segs)] : []).join(" ");
    assert.match(text, /likely high.*detached single-family house only.*no house-size cap/);
    assert.match(text, /approval deadline off.*statewide over five years.*unknown/);
    assert.match(text, /earlier ADU cases/);
  }
});
