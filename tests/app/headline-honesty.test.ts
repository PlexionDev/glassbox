// Lane f6/headline (second judging round): the headline is as honest as the test record, and no surface contradicts
// another. Guards for:
//   1. the ADU "likely high" label carries the test record's verdict on reform effects (and only while it is true);
//   2. HB 2185 shows one figure with its upper-end label; the other estimates sit in one titled block;
//   3. one statement per fact: the fee check, the transit lean, and the two baseline coverage figures, each labelled;
//   4. the state median's gap to the stated rule is explained beside it (and recomputed here);
//   5. New Hampshire's ADU result says first that ADUs are already state law;
//   6. no internal test-handling words on screen, and no state's card carries another state's text;
//   7. the comparison page offers the offline reproduce route, not make data-live;
//   8. a one-page hearing card per Pennsylvania bill.
import assert from "node:assert/strict";
import { existsSync, readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { OFFLINE_REPRODUCE, TOD_LAND_PRICE, parseAnswers, reproduceLine, type AnswersFile } from "../../app/lib/answers.ts";
import { TRACK_WORDS } from "../../app/lib/knownFacts.ts";
import { LEVER_GROUPS } from "../../app/lib/levers.ts";
import { OTHER_TITLE, otherEstimates } from "../../app/lib/otherEstimates.ts";
import { DOWNTURN_NOTE, plainCodes, publicWords, stateSumNote } from "../../app/lib/plain.ts";
import { REFORM_TEST_LINE, aduLikelyHigh, lockedAdu } from "../../app/lib/resultLabels.ts";

// D-488 follow-up (sigma lane): the test record line, then the earlier-version sentence, end every ADU label
const LABEL_END = `${REFORM_TEST_LINE} This check was scored once on an earlier model version; the current figures were not rescored.`;
import { TOD_NOTE, TOD_SHORT } from "../../app/lib/results.ts";
import { heroAnswer } from "../../app/lib/hero.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const read = (p: string) => readFileSync(join(ROOT, p), "utf8");
const J = (p: string) => JSON.parse(read(p)) as any;
const STATES = ["pa", "nh", "in", "ks", "ok"] as const;
const answers = Object.fromEntries(STATES.map((s) => [s, parseAnswers(J(`app/public/bundles/${s}/answers.json`))])) as Record<string, AnswersFile>;
const strip = (md: string) => md.replace(/<[^>]+>/g, "");

// ---------------------------------------------------------------------------------------------------------------- 1
test("1. the ADU label states the 0.69 and the test record's verdict, and the verdict line is shown only while it is true", () => {
  const sc = J("app/public/bundles/scorecard.json");
  // the line says no reform case forecast before its outcome was known has passed: the scorecard's fresh cases all failed
  assert.equal(sc.fresh_cases.result, "Fail");
  assert.match(sc.fresh_cases.text, /^No fresh reform case has passed yet/);
  const l = lockedAdu(J("app/public/bundles/accuracy.json"));
  assert.ok(aduLikelyHigh(l).includes("0.69 times the estimate") && aduLikelyHigh(l).endsWith(LABEL_END));
  assert.ok(aduLikelyHigh(null).endsWith(LABEL_END));
  // the figure is never scaled by the 0.69: the guided answer's ADU median is the run's
  for (const s of STATES) for (const c of answers[s]!.choices.filter((x) => x.mechanism === "adu")) {
    assert.ok(c.read_first?.includes("0.69 times the estimate") && c.read_first.endsWith(LABEL_END), `${s} ${c.id}`);
    assert.doesNotMatch(c.read_first!, /locked set/);
  }
  assert.ok(read("pipeline/briefs.py").includes(`REFORM_TEST_LINE = "${REFORM_TEST_LINE}"`));
  for (const spec of ["pa-adu", "pa-hb2186", "pa-sb1346"]) for (const stem of ["brief", "full"]) {
    const t = strip(read(`docs/generated/${spec}/${stem}.md`));
    const paras = t.split("\n\n");
    const h = paras.findIndex((p) => p.startsWith("**Relative to current law"));
    assert.ok(h >= 0 && paras[h + 1]!.startsWith("Likely high:") && paras[h + 1]!.includes("0.69 times the estimate") && paras[h + 1]!.includes(LABEL_END), `${spec}/${stem}`);
  }
});

// ---------------------------------------------------------------------------------------------------------------- 2
test("2. HB 2185: one figure with its upper-end label; the other estimates in one titled block", () => {
  for (const stem of ["brief", "full"]) {
    const t = strip(read(`docs/generated/pa-hb2185/${stem}.md`));
    const paras = t.split("\n\n");
    const h = paras.findIndex((p) => p.startsWith("**Relative to current law"));
    assert.ok(paras[h + 1]!.startsWith("Tests show the model runs high for this kind of reform. Treat the figure as an upper end"), stem);
    const block = paras.findIndex((p) => p === `## ${OTHER_TITLE}`);
    assert.ok(block > h, `${stem}: no titled block`);
    // neither other figure appears between the headline and the block
    const before = paras.slice(h + 1, block).join("\n\n");
    assert.doesNotMatch(before, /about 1,500|near 1,300|near 2,100/, stem);
    const after = paras.slice(block, block + 3).join("\n\n");
    assert.match(after, /Re-tuned to measured city outcomes\./);
    assert.match(after, /Census-basis uptake rate\./);
  }
  const hb = answers.pa!.choices.find((c) => c.id === "hb2185")!;
  const o = otherEstimates(hb)!;
  assert.equal(o.title, OTHER_TITLE);
  assert.deepEqual(o.items.map((x) => x.what), ["Re-tuned to measured city outcomes", "Census-basis uptake rate"]);
  // the screens render them only through the block, never as loose paragraphs beside the figure
  for (const f of ["app/src/components/AnswerCard.tsx", "app/src/components/Compare.tsx"]) {
    const src = read(f);
    assert.doesNotMatch(src, /alternative_estimate &&|sensitivity_note &&/, f);
    assert.match(src, /<OtherEstimates /, f);
  }
  const hero = heroAnswer(answers.pa!, hb, "typical")!;
  assert.ok(hero.other && hero.caveats.every((c) => !/near 1,300|about 1,500/.test(c)));
  assert.match(hero.lead, /read as an upper end/);
});

// ---------------------------------------------------------------------------------------------------------------- 3
const SCREEN_DOCS = ["docs/POLICY_SCENARIO_COMPARISON.md", "docs/MODEL_ASSUMPTIONS_OVERVIEW.md"];
const generated = (): string[] => {
  const out: string[] = [];
  const walk = (d: string) => { for (const n of readdirSync(join(ROOT, d))) { const p = `${d}/${n}`; if (statSync(join(ROOT, p)).isDirectory()) walk(p); else if (/\.(md|html)$/.test(n)) out.push(p); } };
  walk("docs/generated");
  return out;
};
test("3a. the fee result: one statement, it fails its check against published studies", () => {
  for (const l of LEVER_GROUPS.filter((x) => /^fee_/.test(x.id))) {
    assert.doesNotMatch(l.evidence ?? "", /consistent with published evidence/, l.id);
  }
  const amount = LEVER_GROUPS.find((x) => x.id === "fee_amount")!;
  assert.match(amount.evidence!, /^fails its check against published studies/);
  const files = ["app/lib/levers.ts", ...STATES.map((s) => `app/public/bundles/${s}/answers.json`), "app/public/bundles/pa/levers.json", ...SCREEN_DOCS, ...generated()];
  for (const f of files) if (existsSync(join(ROOT, f))) assert.ok(!read(f).includes("consistent with published evidence"), f);
});

test("3b. transit: one lean everywhere, net lean unknown", () => {
  assert.match(TOD_NOTE, /^Net lean unknown/);
  assert.match(TOD_SHORT, /^Net lean unknown/);
  assert.doesNotMatch(TOD_LAND_PRICE, /so it likely runs high\.$/);
  const tod = LEVER_GROUPS.find((x) => x.id === "tod_frequency")!;
  assert.match(tod.caveat!, /net lean is unknown/);
  assert.doesNotMatch(tod.caveat!, /TOD results likely run low/);
  for (const f of ["app/lib/results.ts", "app/lib/levers.ts", "app/lib/answers.ts"]) assert.doesNotMatch(read(f), /Likely high: the transit/, f);
  assert.match(strip(read("docs/POLICY_SCENARIO_COMPARISON.md")), /Transit-oriented benchmark \|[^|]*net lean unknown/);
  assert.match(strip(read("docs/MODEL_ASSUMPTIONS_OVERVIEW.md")), /Transit-oriented density benchmark: added homes \|[^|]*net lean unknown/);
});

test("3c. baseline coverage: the tool's figure and the replication record's figure are each labelled with their back-tests", () => {
  const hum = J("validation/humming.json").criteria[0].rows;
  assert.equal(hum[12].level, "state"); assert.match(hum[12].source, /origins 2016, 2018, 2019/);
  assert.equal(hum[22].level, "state"); assert.match(hum[22].source, /all origins 2010-2019/);
  const figs = J("app/public/bundles/display_figures.json").figures;
  assert.equal(figs.state_all_5y.text, `${(hum[12].coverage_80 * 100).toFixed(1)}%`);
  assert.equal(figs.state_all_origins_5y.text, `${(hum[22].coverage_80 * 100).toFixed(1)}%`);
  // the replication record's statewide figure is the all-origins one, and it names the origin-safe one beside it
  const row = read("docs/REPLICATION.md").split("\n").find((l) => l.startsWith("| Coverage of the range"))!;
  assert.ok(row.includes(`/ ${hum[22].coverage_80.toFixed(3)} |`) && row.includes("all eight origins 2010 to 2019") && row.includes(`statewide ${hum[12].coverage_80.toFixed(3)}`), row);
  // the tool shows both, each with what it counts
  for (const k of ["baseline_state", "reform_range"] as const) {
    assert.ok(TRACK_WORDS[k].includes("{all}") && TRACK_WORDS[k].includes("{wide}"), k);
    assert.match(TRACK_WORDS[k], /only what was known at each start/);
    assert.match(TRACK_WORDS[k], /some ranges used later outcomes/);
  }
});

// ---------------------------------------------------------------------------------------------------------------- 4
test("4. the state median's gap to the stated rule is explained, and the explanation's size holds", () => {
  const q = J("validation/repro/quantiles/pa.json").figures;
  const state = q["/baseline/five_year_total"];
  const median = state.values[state.quantiles.indexOf("p50")];
  const c = q["/baseline/counties/*/five_year_total"];
  const sumMedians = c.values.reduce((a: number, r: number[]) => a + r[c.quantiles.indexOf("p50")]!, 0);
  const h = J("app/public/bundles/pa/history.json");
  const tot = (y: number) => Object.values(h.state as Record<string, number[]>).reduce((a, v) => a + v[h.years.indexOf(y)]!, 0);
  const fiveAvg = (5 * (tot(2023) + tot(2024) + tot(2025))) / 3;
  // "about a tenth" above both
  for (const base of [sumMedians, fiveAvg]) assert.ok(median / base > 1.07 && median / base < 1.13, String(median / base));
  assert.match(stateSumNote("PA"), /about a tenth/);
  assert.doesNotMatch(stateSumNote("KS"), /Pennsylvania/);
  const doc = strip(read("docs/MODEL_AND_ASSUMPTIONS.md"));
  assert.ok(doc.includes(`${median.toLocaleString("en-US")} homes over five years, against ${sumMedians.toLocaleString("en-US")} for the sum of the county medians and ${Math.round(fiveAvg).toLocaleString("en-US")}`));
  for (const f of ["app/src/components/AnswerCard.tsx", "app/src/components/BaselineLawsPanel.tsx"]) assert.match(read(f), /stateSumNote\(/, f);
});

// ---------------------------------------------------------------------------------------------------------------- 5
test("5. New Hampshire's ADU result says first that ADUs are already state law", () => {
  const adu = answers.nh!.choices.find((c) => c.mechanism === "adu" && c.kind === "reform")!;
  assert.match(adu.already_law ?? "", /^Read this first: New Hampshire already has this rule in state law \(RSA 674:71 to 674:73\)/);
  for (const s of STATES) for (const c of answers[s]!.choices) if (!(s === "nh" && c.id === adu.id)) assert.ok(!c.already_law, `${s} ${c.id}`);
  const card = read("app/src/components/AnswerCard.tsx");
  assert.ok(card.indexOf("choice.already_law &&") < card.indexOf("<ResultLabel label={resultLabel(choice, adu)} />"));
  assert.ok(heroAnswer(answers.nh!, adu, "typical")!.already);
});

// ---------------------------------------------------------------------------------------------------------------- 6
const INTERNAL = /\bsealed\b|touched sealed|held back as a sealed|product freeze|\blocked set\b|\blocked test set\b/i;
test("6a. no internal test-handling words on screen", () => {
  assert.doesNotMatch(DOWNTURN_NOTE, INTERNAL);
  assert.ok(read("pipeline/briefs.py").includes(`DOWNTURN_NOTE = "${DOWNTURN_NOTE}"`));
  // every shipped bundle a page reads text from, as stored
  const bundles = ["index.json", "hero.json", "scorecard.json", "display_figures.json", "accuracy.json", ...STATES.map((s) => `${s}/answers.json`), ...STATES.filter((s) => existsSync(join(ROOT, `app/public/bundles/${s}/baseline_laws.json`))).map((s) => `${s}/baseline_laws.json`)];
  for (const b of bundles) {
    const raw = read(`app/public/bundles/${b}`);
    // accuracy.json copies the committed calibration card verbatim (a record); its words reach the screen through plainCodes
    const shown = b === "accuracy.json" ? publicWords(raw) : raw;
    assert.doesNotMatch(shown, INTERNAL, b);
  }
  // provenance texts reach the screen through plainCodes, which puts them in public words
  const prov = J("app/public/bundles/provenance.json");
  const walk = (x: unknown): void => { if (typeof x === "string") { if (/\bsealed\b/i.test(x)) assert.doesNotMatch(plainCodes(x), INTERNAL, x); } else if (x && typeof x === "object") for (const v of Object.values(x)) walk(v); };
  walk(prov.assumptions ?? prov);
  const cfg = J("app/bundles.config.json");
  for (const h of cfg.held_back ?? []) assert.doesNotMatch(h.label, INTERNAL, h.label);
  // the documents a reader prints
  for (const f of [...SCREEN_DOCS, ...generated()]) assert.doesNotMatch(strip(read(f)), /touched sealed test data|held back as a sealed test|a locked set, scored once/, f);
});

const STATE_NAMES = ["Alabama", "Alaska", "Arizona", "Arkansas", "California", "Colorado", "Connecticut", "Delaware", "Florida", "Georgia", "Hawaii", "Idaho", "Illinois", "Indiana", "Iowa", "Kansas", "Kentucky", "Louisiana", "Maine", "Maryland", "Massachusetts", "Michigan", "Minnesota", "Mississippi", "Missouri", "Montana", "Nebraska", "Nevada", "New Hampshire", "New Jersey", "New Mexico", "New York", "North Carolina", "North Dakota", "Ohio", "Oklahoma", "Oregon", "Pennsylvania", "Rhode Island", "South Carolina", "South Dakota", "Tennessee", "Texas", "Utah", "Vermont", "Virginia", "Washington", "West Virginia", "Wisconsin", "Wyoming"];
test("6b. each state's result cards carry only that state's own text", () => {
  // the free-text lines a card shows beside its own figure (evidence citations of past reforms elsewhere are not card text)
  const fields = ["sensitivity_note", "alternative_estimate", "already_law", "headline_caution", "read_first", "reach_note"] as const;
  for (const s of STATES) {
    const a = answers[s]!;
    const others = STATE_NAMES.filter((n) => n !== a.state);
    for (const c of a.choices) for (const f of fields) {
      const t = c[f];
      if (!t) continue;
      for (const n of others) assert.ok(!new RegExp(`\\b${n}\\b`).test(t), `${a.state} ${c.id} ${f} names ${n}: ${t.slice(0, 120)}`);
      if (a.state !== "Pennsylvania") assert.doesNotMatch(t, /\bPA\b|HB 2185|HB 2186|SB 1346|Philadelphia|Pittsburgh/, `${a.state} ${c.id} ${f}`);
    }
    // the Census-basis check was run on Pennsylvania and New Hampshire only: other states' cards carry no note
    if (!["Pennsylvania", "New Hampshire"].includes(a.state)) for (const c of a.choices) assert.equal(c.sensitivity_note ?? null, null, `${a.state} ${c.id}`);
  }
});

// ---------------------------------------------------------------------------------------------------------------- 7
test("7. the comparison page offers the offline reproduce route, never make data-live", () => {
  for (const s of STATES) {
    const a = answers[s]!;
    for (const c of a.choices) {
      const line = reproduceLine(a.runs[c.run]!, a.state_fips);
      assert.doesNotMatch(line, /make data-live/, `${s} ${c.id}`);
      if (["42", "33"].includes(a.state_fips)) assert.ok(line.includes(OFFLINE_REPRODUCE), line);
      else assert.match(line, /no offline route yet/, line);
    }
  }
  assert.ok(read("docs/REPLICATION.md").includes(`\`${OFFLINE_REPRODUCE}\``));
  // the briefs keep the run's recorded command as provenance, labelled, with the offline route beside it
  assert.ok(read("pipeline/briefs.py").includes(`OFFLINE_REPRODUCE = "${OFFLINE_REPRODUCE}"`));
  for (const f of generated().filter((x) => /\/(brief|full)\.md$/.test(x))) {
    const t = strip(read(f)).replace(/&amp;/g, "&");
    if (!t.includes("make data-live")) continue;
    assert.match(t, /The command that made this run \(run /, f);
    assert.ok(t.includes(`To reproduce offline: ${OFFLINE_REPRODUCE} (docs/REPLICATION.md).`) || t.includes("There is no offline route for this state yet."), f);
    assert.doesNotMatch(t, /Reproduce: run /, f);
  }
  assert.match(read("app/src/components/Compare.tsx"), /reproduceLine\(answers\.runs\[c\.run\]!, answers\.state_fips\)/);
});

// ---------------------------------------------------------------------------------------------------------------- 8
test("8. a hearing card per Pennsylvania bill: one figure with its label, what it means, what it leaves out", () => {
  for (const bill of ["hb2186", "sb1346", "hb2185", "hb2155"]) {
    const t = strip(read(`docs/generated/hearing-cards/${bill}.md`));
    const h = ["## One figure safe to repeat", "## What it means", "## What it leaves out"].map((x) => t.indexOf(x));
    assert.ok(h.every((i) => i > 0) && h[0]! < h[1]! && h[1]! < h[2]!, bill);
    const fig = t.slice(h[0]!, h[1]!);
    assert.match(fig, /\*\*About [\d,]+ more homes permitted in Pennsylvania/);
    assert.match(fig, /in four of every five of the model's simulated futures/);
    assert.match(fig, bill === "hb2185" ? /Treat the figure as an upper end/ : bill === "hb2155" ? /no past reform to test against/ : /0\.69 times the estimate/);
    // one sentence each
    for (const [a, b] of [[h[1]!, h[2]!], [h[2]!, t.indexOf("Every figure traces")]] as const) {
      const body = t.slice(a, b).split("\n\n").slice(1).join(" ").trim();
      assert.equal(body.split(/(?<=[.!?])\s+(?=[A-Z])/).length, 1, `${bill}: ${body}`);
    }
    // printable on one page, where printed
    const pdf = join(ROOT, `docs/generated/hearing-cards/${bill}.pdf`);
    if (existsSync(pdf)) assert.equal((readFileSync(pdf, "latin1").match(/\/Type\s*\/Page\b/g) ?? []).length, 1, `${bill}.pdf pages`);
  }
});

// -------------------------------------------------------------------------------------------------- Paul's ruling 5
test("no dead Pennsylvania bill is called pending in its definition or the run's own words", () => {
  for (const n of readdirSync(join(ROOT, "bills/definitions"))) {
    const t = read(`bills/definitions/${n}`);
    assert.doesNotMatch(t, /\bbill is pending\b|\bpending bill\b/i, n);
  }
  const sb = strip(read("docs/generated/pa-sb1346/full.md"));
  assert.match(sb, /\(E-080; the bill died at the end of the 2025 to 2026 session; analyzed as a proposal\)|\(the bill died at the end of the 2025 to 2026 session; analyzed as a proposal\)/);
});
