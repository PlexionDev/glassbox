// r6fix (D-557; judging panel round 6): the town page outside Pennsylvania, the plain track-record line folded into the
// label, New Hampshire's district rows, the Workspace state menu, and the tested panel's all-homes caveat.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { heldOutLine, parseEvidence } from "../../app/lib/evidence.ts";
import { townView } from "../../app/lib/town/text.ts";
import { UI } from "../../app/lib/town/ui.ts";
import type { TownFile } from "../../app/lib/town/data.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const SRC = (f: string) => readFileSync(join(ROOT, f), "utf8");
const J = (f: string) => JSON.parse(SRC(f));

test("/town/ outside Pennsylvania answers with no Pennsylvania place and sends the reader to the front page's Find", () => {
  const page = SRC("app/src/components/town/TownPage.tsx");
  assert.match(page, /if \(asked && asked !== "PA"\) return <OtherStateTown abbr=\{asked\} lang=\{lang\} \/>;/);
  assert.match(page, /href=\{`\$\{BASE\}\?state=\$\{abbr\}`\} data-town-front=\{abbr\}/);
  // the other-state view loads no Pennsylvania town file: it is returned before the town data hook runs
  const other = page.slice(page.indexOf("export function OtherStateTown"), page.indexOf("export function TownPage"));
  assert.doesNotMatch(other, /useTownData|pa\/town\.json/);
  assert.match(UI.en.otherStateLine("Texas"), /^Town handouts are for Pennsylvania bills, so this page does not answer for Texas\./);
  assert.doesNotMatch(UI.en.pennsylvaniaOnly, /Pennsylvania towns/);
  for (const t of [UI.en.otherStateLine("Texas"), UI.en.otherStates, UI.es.otherStateLine("Texas")]) assert.doesNotMatch(t, /[\u2013\u2014]/);
});

test("a Pennsylvania town handout's title names its county and the state", () => {
  const file = J("app/public/bundles/pa/town.json") as TownFile;
  const austin = file.towns.find((t) => /^Austin borough$/i.test(t.name))!;
  const v = townView({ file, town: austin, bill: "hb2186", lang: "en", label: null, adu: null, died: null, statewide: null } as Parameters<typeof townView>[0]);
  assert.match(v.title, /^What HB 2186 means for Austin Borough, Potter County, Pennsylvania$/);
});

test("the track-record line is plain words, read live from the record, linked to the test record, and folded into the label", () => {
  const ev = parseEvidence(J("app/public/bundles/evidence.json"));
  const g = ev.calibration.groups.find((x) => /^Held out or blind only/.test(x.label))!;
  const line = heldOutLine(ev)!;
  assert.ok(line.includes(`in ${g.cases} past reforms kept out of the model's tuning`));
  assert.ok(line.includes(`in ${g.beat_no_reform_range} of `));
  assert.ok(line.includes(`the permit range had a lower error score than assuming no effect in ${g.beat_no_reform_range} of `));
  assert.match(line, /Each improvement was below one percent and counts as a tie/);
  const stronger = structuredClone(ev);
  const row = stronger.calibration.rows.find(r => r.held_out && r.reform_range_beat_no_reform_range)!;
  row.range_score = row.no_reform_range_score! * 0.95;
  assert.doesNotMatch(heldOutLine(stronger)!, /Each improvement was below/);
  assert.equal(heldOutLine(null), null);
  assert.doesNotMatch(line, /no-reform range|pooled calibration|forecast blind|reform part of the range/);
  const rc = SRC("app/src/components/workspace/RangeContext.tsx");
  assert.match(rc, /scorecard\/#calibration/);
  assert.match(SRC("app/src/components/EvidenceTables.tsx"), /id="calibration"/);
  // every ADU "likely high" label carries it inside the label, behind "Why?" on a narrow screen; D-561 (UI redesign):
  // the label's own words always show in full, only the track-record line and a folded law wait behind "Why?"
  const rl = SRC("app/src/components/ResultLabel.tsx");
  assert.match(rl, /more \?\?= label\.kind === "likely_high" && label\.mechanism === "adu" \? <HeldOutLine inline \/> : undefined;/);
  assert.match(rl, /\{rest && <span className="result-label-detail"> \{rest\}<\/span>\}/);
  assert.match(rl, /<span className="result-label-rest" id=\{`rl-\$\{id\}`\}>\{more \?/);
  assert.doesNotMatch(SRC("app/src/components/hero/HeroPanel.tsx"), /<HeldOutLine className="hero-held-out" \/>/);
});

test("New Hampshire's district rows say why they are under one home; the figure is unchanged", async () => {
  const { figureWords, ALREADY_LAW_ROW } = await import("../../app/src/components/hero/findWords.ts");
  const src = SRC("app/src/components/hero/findWords.ts");
  assert.match(src, /ALREADY_LAW_ROW = "Already state law here; adds under 1 home"/);
  assert.match(src, /alreadyLaw && f\.q\.p90 < 1 \? `\$\{ALREADY_LAW_ROW\} \(\$\{fig\}\)` : fig/);
  assert.match(SRC("app/src/components/hero/FrontDoor.tsx"), /alreadyLaw=\{choice\?\.already_law \?\? null\}/);
  {
    const areas = { figures: new Map([["1", { q: { p10: 0, p50: 0, p90: 0 } }], ["2", { q: { p10: 1, p50: 3, p90: 9 } }]]) } as never;
    assert.equal(figureWords(areas, "1", true), `${ALREADY_LAW_ROW} (median 0, range 0 to 0)`);
    assert.equal(figureWords(areas, "2", true), "median 3, range 1 to 9");
    assert.equal(figureWords(areas, "1", false), "median 0, range 0 to 0");
  }
  // New Hampshire's ADU result is the credited one, so its rows carry the line
  const nh = J("app/public/bundles/nh/answers.json") as { choices: { mechanism: string; already_law?: string | null }[] };
  assert.match(nh.choices.find((c) => c.mechanism === "adu")!.already_law ?? "", /already has this rule in state law/);
});

test("the Workspace state menu no longer says other states have a national view only", () => {
  const ws = SRC("app/src/components/workspace/Workspace.tsx");
  assert.doesNotMatch(ws, /national view only/);
  assert.match(ws, /grades\?\.not_covered \?\? \[\]/);
});

test("the tested panel carries the record's all-homes caveat above the past-reform rows", () => {
  const r = SRC("app/src/components/workspace/Results.tsx");
  assert.ok(r.indexOf("<AllHomesCaveat />") > 0 && r.indexOf("<AllHomesCaveat />") < r.indexOf('title="Past reforms: the range against what happened"'));
  const ev = J("app/public/bundles/evidence.json");
  assert.match(ev.calibration.important, /all homes permitted/);
});
