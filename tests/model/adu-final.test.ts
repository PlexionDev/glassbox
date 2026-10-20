// D-229 (freeze checklist item 11): the locked ADU set is scored by `make final-accuracy`, only after the freeze tag.
import { strict as assert } from "node:assert";
import { execFileSync, spawnSync } from "node:child_process";
import { existsSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import { aduFinalTestRows, loadAduFinalTest } from "../../cli/adu-lock.ts";
import { FREEZE_TAG, freezeTagAtHead, requireFreezeTag } from "../../cli/freeze-tag.ts";

const spec = loadAduFinalTest();

test("the final-test selection covers exactly the D-082 set: 21 hold-out counties in 2020-2023, every county in 2024-2025", () => {
  assert.equal(spec.counties.length, 21);
  assert.deepEqual(spec.years, [2020, 2021, 2022, 2023]);
  assert.deepEqual(spec.allCountiesYears, [2024, 2025]);
  const tuning = ["Alameda", "Los Angeles", "Sacramento"].filter((c) => !spec.counties.includes(c));
  const rows = [...spec.counties, ...tuning].flatMap((c) => [2018, 2019, 2020, 2021, 2022, 2023, 2024, 2025].map((year) => ({ county_name: `${c} County`, year })));
  const got = new Set(aduFinalTestRows(rows, spec).map((r) => `${r.county_name.replace(/ County$/, "")}|${r.year}`));
  const want = new Set([...spec.counties.flatMap((c) => [2020, 2021, 2022, 2023, 2024, 2025].map((y) => `${c}|${y}`)), ...tuning.flatMap((c) => [2024, 2025].map((y) => `${c}|${y}`))]);
  assert.deepEqual([...got].sort(), [...want].sort());
  for (const k of got) assert.ok(!/\|(2018|2019)$/.test(k), `retired year scored: ${k}`);
});

test("freeze tag: only an annotated model-freeze-<n> on HEAD counts (not a candidate, not a lightweight tag)", () => {
  assert.ok(FREEZE_TAG.test("model-freeze-1"));
  assert.ok(!FREEZE_TAG.test("model-freeze-candidate-1"));
  const dir = mkdtempSync(join(tmpdir(), "freeze-"));
  const git = (...a: string[]) => execFileSync("git", ["-c", "user.name=t", "-c", "user.email=test", ...a], { cwd: dir, encoding: "utf8" });
  git("init", "-q"); writeFileSync(join(dir, "f"), "x"); git("add", "f"); git("commit", "-qm", "c");
  git("tag", "-a", "model-freeze-candidate-1", "-m", "candidate");
  git("tag", "model-freeze-2");
  assert.equal(freezeTagAtHead(dir), null);
  git("tag", "-a", "model-freeze-3", "-m", "freeze");
  assert.equal(freezeTagAtHead(dir), "model-freeze-3");
  assert.equal(requireFreezeTag("t", dir), "model-freeze-3");
  writeFileSync(join(dir, "f"), "changed");
  assert.throws(() => requireFreezeTag("t", dir), /tracked files differ/);
});

test("the one-time ADU scorer refuses before the freeze tag and writes nothing", { skip: freezeTagAtHead() !== null && "HEAD carries a freeze tag" }, () => {
  const out = join(mkdtempSync(join(tmpdir(), "adu-final-")), "adu_final.json");
  const r = spawnSync("node", ["cli/calibrate-sigma.ts", "--final-test", out], { encoding: "utf8" });
  assert.notEqual(r.status, 0);
  assert.match(r.stderr + r.stdout, /refused until the freeze tag exists/);
  assert.equal(existsSync(out), false);
});
