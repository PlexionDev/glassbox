import { strict as assert } from "node:assert";
import { test } from "node:test";
import { assertSupported, validate } from "../src/jsonschema.ts";

test("validator: types, enums, patterns, required, additionalProperties, oneOf, $ref", () => {
  const s = { type: "object", additionalProperties: false, required: ["a"], properties: {
    a: { type: "string", pattern: "^x+$" }, b: { enum: [1, 2] }, c: { $ref: "#/$defs/n" },
    d: { oneOf: [{ type: "integer" }, { type: "string" }] }, e: { type: "array", minItems: 1, items: { type: "number", minimum: 0 } } },
    $defs: { n: { type: "integer", minimum: 3 } } };
  assert.deepEqual(validate(s, { a: "xx", b: 2, c: 3, d: 1, e: [0, 1.5] }), []);
  const errs = validate(s, { a: "y", b: 3, c: 2.5, d: 1.5, e: [], z: 1 });
  for (const want of ["/a: does not match", "/b: must be one of", "/c: expected integer", "/d: must match exactly one", "/e: fewer than 1", "unexpected property z"]) {
    assert.ok(errs.some((e) => e.includes(want)), `${want} in ${errs.join("; ")}`);
  }
  assert.ok(validate(s, {}).some((e) => e.includes("missing required a")));
});

test("validator: prototype keys are neither properties nor satisfy required", () => {
  const s = { type: "object", additionalProperties: false, required: ["toString"], properties: { a: { type: "string" } } };
  const errs = validate(s, JSON.parse('{"constructor": 5, "__proto__": 5}'));
  assert.ok(errs.some((e) => e.includes("missing required toString")));
  assert.ok(errs.some((e) => e.includes("unexpected property constructor")) && errs.some((e) => e.includes("unexpected property __proto__")));
});

test("validator: an unsupported keyword anywhere in a schema throws", () => {
  assert.throws(() => assertSupported({ properties: { a: { format: "date" } } }), /format/);
  assert.throws(() => validate({ type: "object", properties: { a: { maxLength: 2 } } }, {}), /maxLength/);
  assert.throws(() => assertSupported({ $ref: "#/$defs/a", type: "string", $defs: { a: {} } }), /beside \$ref/);
});
