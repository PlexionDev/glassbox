// Match the actual published input, never derive one geography from another.
import { test } from "node:test";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import assert from "node:assert/strict";
import { parseAnswers, ECONOMIES } from "../../app/lib/answers.ts";
import { areaSet, type HeroBundle } from "../../app/lib/hero.ts";
import { loadBundle } from "../../app/lib/loader.ts";
import { hearingBrief, shareCard, reporterQuestions } from "../../app/lib/handOn.ts";
import { slidesFor } from "../../app/lib/presenter.ts";
import { publishedDistrict } from "../../app/lib/publishedDistrict.ts";
import { type WorkspaceFile } from "../../app/lib/workspace.ts";
import { figureWords } from "../../app/src/components/hero/findWords.ts";

const read = (f: string) => JSON.parse(readFileSync(join(import.meta.dirname, "../../app/public/bundles", f), "utf8"));
const a = parseAnswers(read("pa/answers.json"));
const ws: WorkspaceFile = read("pa/workspace.json");
const hero: HeroBundle = read("hero.json");
const b = await loadBundle({ json: async (p: string) => read("pa/districts/" + p) });
const choice = (id: string) => a.choices.find(c => c.id === id)!;

test("Every available Pennsylvania map district agrees with the published Workspace series by bill and economy", () => {
  for (const c of a.choices) for (const level of ["house", "senate"] as const) for (const e of ECONOMIES) {
    const set = areaSet(a, c, e, level, b, hero, new Map(), ws);
    for (const [id, unit] of Object.entries(ws.districts[level])) {
      const p = unit.policy[c.id]!;
      const source = p.added_five_year[e];
      const row = set.figures.get(id);
      if (!source) { assert.equal(row, undefined); continue; }
      assert.ok(row, [level, id, c.id, e].join("/"));
      assert.ok(set.source.includes(ws.runs[source.run]!.run_id));
      if (p.reached === false) {
        assert.equal(row.q, null);
        assert.equal(row.uncertainReach, c.id === "sb1346");
      } else {
        assert.deepEqual([row.q?.p10, row.q?.p50, row.q?.p90], source.q);
      }
    }
  }
});

test("An old release or different forecast period cannot supply missing district figures", () => {
  const c = choice("hb2185");
  const at = (w: WorkspaceFile) => publishedDistrict(w, a, c, "expansion", "house", "029");
  assert.equal(at({ ...ws, forecast_years: ws.forecast_years.slice(1) }), null);
  const run = ws.runs[c.run]!;
  for (const change of [{ sha256: "different" }, { run_id: "different" }]) {
    assert.equal(at({ ...ws, runs: { ...ws.runs, [c.run]: { ...run, ...change } } }), null);
  }
  assert.deepEqual(at(ws)?.q, { p10: 32, p50: 57, p90: 89 });
  assert.equal(publishedDistrict(ws, a, c, "downturn", "house", "029"), null);
});

test("An uncertain legal exclusion stays uncertain in search, hearing briefs, share cards and answers to reporters", () => {
  const c = choice("sb1346");
  for (const [level, id] of [["house", "170"], ["counties", "42101"]] as const) {
    const set = areaSet(a, c, "typical", level, b, hero, new Map(), ws);
    const row = set.figures.get(id)!;
    assert.ok(row.uncertainReach);
    assert.match(figureWords(set, id), /uncertain reach/);
    const input = { answers: a, choice: c, economy: "typical" as const, adu: null, link: null,
      made: new Date("2026-12-19"), area: { ...row, level, members: [] } };
    for (const render of [shareCard, hearingBrief]) {
      const page = render(input)!;
      assert.equal(page.brief!.values, null);
      const text = page.blocks.map(x => x.text).join(" ");
      assert.match(text, /uncertain reach/);
      assert.doesNotMatch(text, /Not reached by|Between 0 and 0/);
    }
    assert.match(reporterQuestions(input)[0]!.a, /uncertain/);
  }
});

test("Presenter uses the same economy and district, and withholds unsupported district ranges", () => {
  const slide = (id: string, bill: string, economy: "expansion" | "typical" | "downturn") => {
    const s = slidesFor({ answers: a, workspace: ws, draws: read("pa/districts/draws.json"), economy,
      picks: [bill], district: { chamber: "house", id, name: "House District " + Number(id) },
      adu: null, died: () => null })[1]!;
    assert.ok(s.kind === "result");
    assert.ok(s.what.includes(economy));
    return s;
  };
  assert.match(slide("029", "hb2185", "expansion").district!.big, /57 more homes/);
  assert.equal(slide("029", "hb2185", "downturn").district, null);
  assert.equal(slide("029", "hb2186", "downturn").district, null);
  const uncertain = slide("170", "sb1346", "typical");
  assert.match(uncertain.districtNote!, /uncertain reach/);
  assert.equal(uncertain.district, null);
});
