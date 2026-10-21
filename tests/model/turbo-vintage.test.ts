import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { layerVintage, originInfoDate } from "../../turbo/src/vintage.ts";
import { layerInputs } from "../../turbo/src/t1-inputs.ts";

// P1 fix 6 (D-245): layer inputs carry publication evidence; an origin is strict only if all were published by then.
test("layer inputs: each has a publication date, evidence, URL and archive", () => {
  const xs = layerInputs();
  assert.deepEqual(xs.map((x) => x.id).sort(), ["builder_split", "fees_pooled", "fhfa_land", "owner_rate", "t1_premiums"]);
  for (const x of xs) { assert.match(x.published, /^\d{4}-\d{2}-\d{2}$/); assert.ok(x.evidence && x.url && x.archive, x.id); }
});

test("vintage label: strict only when every input was published by the information date", () => {
  const xs = [{ id: "a", published: "2019-01-15", evidence: "e", url: "u", archive: "r" }, { id: "b", published: "2024-06-20", evidence: "e", url: "u", archive: "r" }];
  assert.equal(originInfoDate(2018), "2019-06-30");
  assert.deepEqual(layerVintage(originInfoDate(2018), xs), { label: "revised-history diagnostic", late: [{ id: "b", published: "2024-06-20" }] });
  assert.deepEqual(layerVintage("2024-06-20", xs), { label: "strict", late: [] });
  assert.throws(() => layerVintage("2020-01-01", [{ id: "c", published: "", evidence: "e", url: "u", archive: "r" }]), /no publication evidence/);
});

test("T3 and T3b records: every origin and arm is labelled from the current vintage file", () => {
  const f = JSON.parse(readFileSync("validation/turbo/layer_vintage_labels.json", "utf8")) as { experiments: Record<string, { origins: { origin: number; information_date: string; label: string }[]; retrocast_arms: { as_of: string; label: string }[] }> };
  const xs = layerInputs();
  for (const e of Object.values(f.experiments)) {
    for (const o of e.origins) assert.equal(o.label, layerVintage(originInfoDate(o.origin), xs).label);
    for (const a of e.retrocast_arms) assert.equal(a.label, layerVintage(a.as_of, xs).label);
  }
});
