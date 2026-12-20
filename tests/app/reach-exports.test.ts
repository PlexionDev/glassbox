import assert from "node:assert/strict";
import { test } from "node:test";
import { bundles } from "../../app/scripts/build-outputs.ts";
import { checkDoc, docCsvs, segsText } from "../../app/lib/outputs/doc.ts";
import { DOC_KINDS, generate, makeCtx } from "../../app/lib/outputs/generate.ts";
import { areaCsv, policyCsvRows } from "../../app/lib/scope.ts";
import { forecastFor, triple, type Geo } from "../../app/lib/workspace.ts";

test("Workspace exports keep the conditional totals and withhold the assumed increment, with its source", () => {
  const w = bundles({ kind: "state", id: null }).ws;
  for (const geo of [{ kind: "house", id: "170" }, { kind: "senate", id: "003" }, { kind: "county", id: "42101" }] as Geo[]) {
    const f = forecastFor(w, geo, "sb1346", "typical")!;
    const rows = policyCsvRows(w, f, geo, "sb1346", "SB 1346");
    assert.deepEqual(rows[0]!.q, triple(f.withPolicyFive));
    assert.equal(rows[1]!.q, null);
    assert.ok(rows[1]!.src.includes(f.addedFive!.ptr));
    const csv = areaCsv("Local", rows);
    assert.equal(csv.match(/uncertain reach/g)?.length, 2);
    assert.match(csv, /Added homes under SB 1346, five years",,,,/);
    assert.doesNotMatch(csv, /,0,0,0,/);
  }
  for (const geo of [{ kind: "house", id: "029" }, { kind: "state", id: null }] as Geo[]) {
    const f = forecastFor(w, geo, "sb1346", "typical")!;
    const rows = policyCsvRows(w, f, geo, "sb1346", "SB 1346");
    assert.deepEqual(rows[1]!.q, triple(f.addedFive));
    assert.doesNotMatch(areaCsv("Covered", rows), /uncertain reach/);
  }
});

test("The uncertainty survives a detached CSV, a printed report and the draft companion sheet", () => {
  for (const geo of [{ kind: "house", id: "180" }, { kind: "county", id: "42101" }] as Geo[]) {
    const c = makeCtx(bundles(geo), { geo, policy: "sb1346", economy: "typical", user: {} });
    for (const { id } of DOC_KINDS) {
      const d = generate(c, id);
      assert.deepEqual(checkDoc(d, c.r, { yours: false }), []);
      const text = d.blocks.flatMap(b => b.b === "p" ? [segsText(b.segs)] : []).join("\n");
      assert.doesNotMatch(text, /share of the statewide added homes \(medians\):|apply in every county/);
      if (id === "bill") assert.match(text, /Estimated effect over five years.*uncertain reach/);
      for (const { name, csv } of docCsvs(d)) {
        assert.match(csv, /Uncertain reach\. Ask counsel/, id + " " + name);
        if (name === "key-figures.csv" || name === "five-year.csv") {
          assert.match(csv, /With SB 1346 \(area assumed excluded\)/);
          assert.match(csv, /relative to current law",uncertain reach,uncertain reach,uncertain reach/);
          assert.match(csv, /Pennsylvania,"Added homes, relative to current law",\d+,\d+,\d+,/);
        }
      }
    }
  }
});
