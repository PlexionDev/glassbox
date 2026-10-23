// D-280: the freeze manifest pins the rebuilt frequent-bus-stop table; a missing or changed file is reported.
import { strict as assert } from "node:assert";
import { mkdirSync, mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import { createHash } from "node:crypto";
import { FREEZE_MANIFEST, pinnedProblems } from "../../cli/freeze-manifest.ts";

test("the committed manifest pins the frequent-bus-stop table by its full SHA-256", () => {
  const m = JSON.parse(readFileSync(FREEZE_MANIFEST, "utf8"));
  const x = m.pinned_inputs.find((p: { path: string }) => p.path === "data/processed/frequent_bus_stops.parquet");
  assert.match(x.sha256, /^f1d43d250fd260c9[0-9a-f]{48}$/);
  assert.ok(x.release_archive.shards.length && /D-272/.test(x.basis) && /D-278/.test(x.basis));
});

test("a missing or changed pinned file is reported; a matching one is not", () => {
  const root = mkdtempSync(join(tmpdir(), "glassbox-pin-"));
  mkdirSync(join(root, "validation/freeze3"), { recursive: true });
  mkdirSync(join(root, "data"), { recursive: true });
  const body = Buffer.from("pinned");
  writeFileSync(join(root, FREEZE_MANIFEST), JSON.stringify({ pinned_inputs: [{ path: "data/t.bin", sha256: createHash("sha256").update(body).digest("hex") }] }));
  assert.match(pinnedProblems(root)[0]!, /missing/);
  writeFileSync(join(root, "data/t.bin"), "changed");
  assert.match(pinnedProblems(root)[0]!, /not the pinned/);
  writeFileSync(join(root, "data/t.bin"), body);
  assert.deepEqual(pinnedProblems(root), []);
});
