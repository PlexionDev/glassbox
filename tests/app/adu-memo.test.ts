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

test("the two affected county memos cite their own matched changes for both ADU bills", () => {
  for (const [id, city, county, expected] of [
    ["42003", "Pittsburgh", "Allegheny County", [29, 99, 315]],
    ["42101", "Philadelphia", "Philadelphia County", [13, 64, 206]],
  ] as const) {
    const geo = { kind: "county", id } as const;
    const b = bundles(geo);
    const economic = b.economic!;
    // Shuffling the rows must change the pointers, never the county or the numbers.
    for (const cities of [economic.reach.cities, [...economic.reach.cities].reverse()]) {
      const index = cities.findIndex(row => row.geoid === id);
      const data = { ...b, economic: { ...economic, reach: { ...economic.reach, cities } } };
      for (const policy of ["hb2186", "sb1346"] as const) {
        const c = makeCtx(data, { geo, policy, economy: "typical", user: {} });
        const d = briefingMemo(c);
        assert.deepEqual(checkDoc(d, c.r, { yours: false }), []);
        assert.equal(d.sources.economic, "app/public/bundles/economic_evidence.json");
        const refs = figuresOf(d).filter(f => f.src === "economic" && f.ptr.startsWith("/reach/cities/"));
        assert.deepEqual(refs.map(f => [f.ptr, f.rule, f.text]), [1, 0, 2].map(i =>
          [`/reach/cities/${index}/paired/${i}`, "int", String(expected[i])]));
        const items = d.blocks.flatMap(block => block.b === "list" ? block.items.map(segsText) : []);
        const local = items.find(item => item.startsWith(`What would covering ${city} change here?`))!;
        assert.match(local, /approval deadline off.*same simulated futures with and without both cities/);
        assert.ok(local.includes(`increase in ${county} is ${expected[1]} ADU permits over five years (${expected[0]} to ${expected[2]} `));
        assert.ok(local.includes(`House estimate already includes ${city}. The Senate estimate excludes it.`));
        assert.match(local, /Ask counsel whether home rule/);
        assert.ok(items.some(t => /statewide over five years.*model excludes both cities when the Senate deadline applies.*effect there is unknown/.test(t)));
      }
    }
  }
});

test("no local paired claim for other areas, policies, economic conditions or custom settings", () => {
  const affected = { kind: "county", id: "42003" } as const;
  const official = { geo: affected, policy: "hb2186", economy: "typical", user: {} } as const;
  for (const view of [
    { ...official, geo: { kind: "county", id: "42001" } },
    { ...official, geo: { kind: "house", id: "180" }, policy: "sb1346" },
    { ...official, geo: { kind: "senate", id: "037" } },
    { ...official, policy: "hb2185" },
    { ...official, economy: "expansion" },
    { ...official, policy: "sb1346", economy: "downturn" },
    { ...official, user: { adu_min_size: 800 } },
  ] as const) {
    const c = makeCtx(bundles(view.geo), view);
    const d = briefingMemo(c);
    assert.deepEqual(checkDoc(d, c.r, { yours: c.yours }), []);
    assert.ok(!figuresOf(d).some(f => f.ptr.startsWith("/reach/cities/")));
  }
});
