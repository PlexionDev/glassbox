/** R17: the test harness really blocks network access. */
import { test } from "node:test";
import assert from "node:assert/strict";
import net from "node:net";

test("fetch and raw sockets are blocked in tests", () => {
  assert.throws(() => fetch("https://example.org"), /Network access is disabled/);
  assert.throws(() => net.connect(443, "example.org"), /Network access is disabled/);
});
