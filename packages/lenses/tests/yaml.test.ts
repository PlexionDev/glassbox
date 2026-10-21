// The YAML subset reader (src/yaml.ts): what it reads, and what it refuses rather than misreading.

import { strict as assert } from "node:assert";
import { test } from "node:test";
import { parseYaml } from "../src/yaml.ts";

test("reads the subset the register uses", () => {
  const text = [
    "# comment", "version: v1", "list:", "  - id: a # trailing comment", "    n: -1.5", '    q: "say \\"hi\\" # kept"', "    s: 'it''s'",
    "    f: >-", "      one two", "      three", "", "      four", "    l: |", "      x", "      y", "    flow: [1, \"a,b\", c]",
    "    nested: {kind: categorical, green: [closed], red: [open, \"partly open\"]}", "    empty:", "  - plain", "same_indent:", "- 1", "- true", "nothing: ~",
  ].join("\n");
  assert.deepEqual(parseYaml(text), {
    version: "v1",
    list: [{ id: "a", n: -1.5, q: 'say "hi" # kept', s: "it's", f: "one two three\nfour", l: "x\ny\n", flow: [1, "a,b", "c"],
      nested: { kind: "categorical", green: ["closed"], red: ["open", "partly open"] }, empty: null }, "plain"],
    same_indent: [1, true], nothing: null,
  });
});

test("refuses constructs it does not read", () => {
  for (const bad of ["a: &x 1", "a: *x", "a: !!str 1", "---\na: 1", "a: 1\na: 2", "a:\n\tb: 1", "a: [1, 2", "a: {b: 1} x", "a: b: c", "a: >+\n  x", "a: >\n  x\n    y",
    "a: yes", "a: No", "a: on", "a: True", "a: Null", "a: 1e5", "a: 1.0e5", "a: 1_000", "a: 08", "a: 0x1F", "a: .inf", "a: 1:2", "a: 2026-10-20", "a: .5", "a: +1", "a:\n  - - x"])
    assert.throws(() => parseYaml(bad), Error, JSON.stringify(bad));
});
