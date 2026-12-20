import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { stateGroups, stateOption, type MenuState } from "../../app/lib/stateMenu.ts";

const { states, not_covered } = JSON.parse(readFileSync(new URL("../../app/public/bundles/index.json", import.meta.url), "utf8")) as { states: MenuState[]; not_covered: MenuState[] };

test("Featured examples are distinct and the other states are alphabetical, independent of results", () => {
  const { featured, other } = stateGroups(states.slice().reverse());
  assert.deepEqual(featured.map(x => x.abbr), ["PA", "KS", "WA"]);
  assert.deepEqual(other, other.slice().sort((a,b) => a.name.localeCompare(b.name, "en")));
  assert.equal(new Set([...featured, ...other].map(s => s.abbr)).size, states.length);
  assert.equal(other.length + featured.length, 50);
  assert.equal(other.some(s => s.abbr === "MT"), false);
  assert.equal(stateGroups([...states, ...not_covered]).other.filter(s => s.abbr === "MT").length, 1);
  assert.deepEqual(stateGroups([]), {featured: [], other: []});
});

test("Every count names its denominator and measures data separately from reform availability", () => {
  const labels = Object.fromEntries(states.map(s => [s.abbr, stateOption(s)]));
  assert.equal(labels.PA, "Pennsylvania · Local data 5/5 · Reforms 5/5");
  assert.equal(labels.KS, "Kansas · Local data 2/5 · Reforms 5/5");
  assert.equal(labels.WA, "Washington · Local data 3/5 · Reforms 5/5");
  assert.match(labels.TX!, /Local data 0\/5 · Reforms 5\/5/);
  assert.match(labels.OH!, /Reforms 4\/5/);
  for (const s of states) {
    const layers = s.grade!.layers.filter(l => l.counted && l.status !== "n/a");
    assert.ok(labels[s.abbr]!.includes("Local data " + (layers.length - s.grade!.missing) + "/" + layers.length));
    assert.match(labels[s.abbr]!, /Reforms [45]\/5$/);
  }
  assert.equal(stateOption({abbr:"KS",name:"Kansas"}), "Kansas");
});
