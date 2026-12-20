// D-537 (senator, house member): presenter mode shows one result per screen with the cards' own labels and range words,
// the member's district figure where the district bundle has one, keyboard and clicker navigation, and an outline of the
// chamber's districts with the member's district picked out. Checked here against every shipped state's bundles.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { parseAnswers, type AnswersFile } from "../../app/lib/answers.ts";
import { keyAction, orderedChoices, outline, slidesFor, step, type DistrictDraws, type ResultSlide, type Shapes } from "../../app/lib/presenter.ts";
import { formatCount, ROUNDING_RULE } from "../../app/lib/stats.ts";
import { RANGE_CHANCE } from "../../app/lib/knownFacts.ts";
import { RESULT_LABELS, isDemoted } from "../../app/lib/resultLabels.ts";

const APP = join(import.meta.dirname, "..", "..", "app");
const PUB = join(APP, "public", "bundles");
const STATES = ["pa", "nh", "in", "ks", "ok"];
const J = <T,>(p: string): T => JSON.parse(readFileSync(join(PUB, p), "utf8")) as T;
const answers = (s: string): AnswersFile => parseAnswers(J(`${s}/answers.json`));

test("one result per screen, lead first, the cards' labels and range words, the district figure where published", () => {
  for (const s of STATES) {
    const a = answers(s);
    const draws = J<DistrictDraws>(`${s}/districts/draws.json`);
    const rows = J<{ district: string; chamber: "house" | "senate"; name: string }[]>(`${s}/districts/districts.json`);
    const row = rows.find((r) => r.chamber === "house")!;
    const order = orderedChoices(a);
    assert.ok(order[0] && !isDemoted(order[0]), `${s}: a scenario never leads`);
    const slides = slidesFor({ answers: a, picks: order.map((c) => c.id), draws, district: { chamber: "house", id: row.district, name: row.name, member: "A Member" }, adu: null, died: () => null });
    assert.equal(slides[0]!.kind, "title");
    assert.equal(slides.at(-1)!.kind, "close");
    const results = slides.filter((x): x is ResultSlide => x.kind === "result");
    assert.deepEqual(results.map((r) => r.id), order.map((c) => c.id));
    for (const r of results) {
      const c = a.choices.find((x) => x.id === r.id)!;
      const q = c.conditions.typical!.five_year;
      assert.equal(r.big, `About ${formatCount(q.p50)} more homes`);
      assert.equal(r.range, `Between ${formatCount(q.p10)} and ${formatCount(q.p90)} ${RANGE_CHANCE}.`);
      if (isDemoted(c)) assert.equal(r.label?.text, RESULT_LABELS[c.mechanism as keyof typeof RESULT_LABELS]);
      if (c.mechanism === "adu") assert.equal(r.label?.kind, "likely_high");
      const dq = draws.districts.house?.[row.district]?.[c.id];
      if (dq) assert.equal(r.district?.range, `Between ${formatCount(dq.p10)} and ${formatCount(dq.p90)} ${RANGE_CHANCE}.`);
      else assert.ok(r.districtNote && !r.district, `${s} ${c.id}: says no district figure is published`);
      assert.doesNotMatch(JSON.stringify(r), /[–—]|\b(engine|predict|algorithm|smart|guarantee)/i);
    }
    const close = slides.at(-1)!;
    assert.ok(close.kind === "close" && close.lines.includes(ROUNDING_RULE));
  }
});

test("only the picked results are shown, in lead order", () => {
  const a = answers("pa");
  const slides = slidesFor({ answers: a, picks: ["tod", "hb2186"], draws: null, district: null, adu: null, died: (id) => (id === "hb2186" ? "Died at the end of the 2025 to 2026 session; analyzed as a proposal." : null) });
  const r = slides.filter((x): x is ResultSlide => x.kind === "result");
  assert.deepEqual(r.map((x) => x.id), ["hb2186", "tod"]);
  assert.equal(r[0]!.died, "Died at the end of the 2025 to 2026 session; analyzed as a proposal.");
  assert.equal(r[0]!.districtNote, null, "no district picked: statewide only, no note");
});

test("keyboard and presentation clicker keys", () => {
  for (const k of ["ArrowRight", "ArrowDown", "PageDown", " ", "Enter"]) assert.equal(keyAction(k), "next", k);
  for (const k of ["ArrowLeft", "ArrowUp", "PageUp", "Backspace"]) assert.equal(keyAction(k), "prev", k);
  assert.equal(keyAction("Home"), "first"); assert.equal(keyAction("End"), "last");
  assert.equal(keyAction("Escape"), "exit"); assert.equal(keyAction("F5"), "fullscreen"); assert.equal(keyAction("x"), null);
  assert.equal(step(0, 4, "prev"), 0); assert.equal(step(3, 4, "next"), 3); assert.equal(step(1, 4, "next"), 2); assert.equal(step(2, 4, "first"), 0); assert.equal(step(0, 4, "last"), 3);
});

test("the district outline draws every district of the chamber, the member's among them", () => {
  const shapes = J<Shapes>("pa/districts/shapes.json");
  const o = outline(shapes, "senate");
  assert.equal(o.paths.length, 50);
  assert.ok(o.paths.some((p) => p.id === "037"));
  assert.ok(o.h > 0 && o.paths.every((p) => p.d.startsWith("M") && !p.d.includes("NaN")));
});

test("the pages are built, linked and styled in the theme layer", () => {
  const vite = readFileSync(join(APP, "vite.config.ts"), "utf8");
  assert.match(vite, /check: resolve\(root, "check\/index.html"\)/);
  assert.match(vite, /present: resolve\(root, "present\/index.html"\)/);
  const links = readFileSync(join(APP, "src", "components", "siteLinks.ts"), "utf8");
  assert.match(links, /\["check\/", "Verify a claim"\]/);
  const header = readFileSync(join(APP, "src", "components", "SiteHeader.tsx"), "utf8");
  assert.match(header, /<a\b[^>]*href=\{BASE \+ "check\/" \+ query\}[^>]*>[\s\S]*?Verify a claim\s*<\/a>/);
  assert.match(links, /\["present\/", "Presenter mode"\]/);
  const css = readFileSync(join(APP, "src", "theme", "check-present.css"), "utf8");
  assert.doesNotMatch(css, /#[0-9a-f]{3,8}\b|prefers-color-scheme: dark/i, "tokens only, light theme");
});
