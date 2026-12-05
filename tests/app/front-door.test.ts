// The 3D map intro (D-437; at /3d-map/ since D-453, when the guided answer went back to being the home page): every
// figure it shows is read from a committed bundle that the number checks cover; its on-screen text has no codes, banned
// words or dashes for any state, choice and economy; "Full result" carries the state, policy and economy; WebGL failure
// and reduced motion are handled; the home page is the guided answer again and links shared while the map was home
// still open the map; its dark colours stay on its own page; the build ships the page and no "prototype".
import assert from "node:assert/strict";
import { existsSync, readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { ECONOMIES, parseAnswers, type AnswersFile } from "../../app/lib/answers.ts";
import { loadBundle } from "../../app/lib/loader.ts";
import { BANNED_SOURCES } from "../../app/lib/outputs/banned.ts";
import { ONE_SIGNED, areaSet, coverageLine, fullResult, heroAnswer, levelsFor, sharedScaleText, type HeroBundle } from "../../app/lib/hero.ts";
import { STATES_WITH_PAGES, nationalRows } from "../../app/lib/national.ts";
import { PLANNING } from "../../app/lib/plain.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const APP = join(ROOT, "app");
const read = (p: string) => readFileSync(join(ROOT, p), "utf8");
const json = (p: string) => JSON.parse(read(p));
const hero = json("app/public/bundles/hero.json") as HeroBundle;
const answersFor = (abbr: string): AnswersFile => parseAnswers(json(`app/public/bundles/${abbr.toLowerCase()}/answers.json`));
const bundleFor = (abbr: string) => loadBundle({ json: async (p: string) => JSON.parse(read(`app/public/bundles/${abbr.toLowerCase()}/districts/${p}`)) });
const banned = BANNED_SOURCES.map((b) => new RegExp(b, "i"));
const CODE = /\b[DER]-\d{2,3}\b|\bR1\d\b/;

function clean(t: string, where: string) {
  assert.doesNotMatch(t, /[–—]/, `dash in ${where}: ${t}`);
  assert.doesNotMatch(t, CODE, `code in ${where}: ${t}`);
  assert.doesNotMatch(t, PLANNING, `planning reference in ${where}: ${t}`);
  for (const b of banned) assert.doesNotMatch(t, b, `banned word in ${where}: ${t}`);
}

test("every state with results: each bill and reform's card, more section and area notes read clean, for every economy", async () => {
  for (const abbr of STATES_WITH_PAGES) {
    const a = answersFor(abbr);
    const b = await bundleFor(abbr).catch(() => null);
    const levels = levelsFor(abbr, abbr === "PA" || !!b?.geometry?.features.length);
    for (const c of a.choices) for (const e of ECONOMIES) {
      const h = heroAnswer(a, c, e);
      if (!c.conditions[e]) { assert.equal(h, null); continue; }
      const q = c.conditions[e]!.five_year;
      // the headline figures are the bundle's, unchanged
      assert.equal(h!.median, `${q.p50.toLocaleString("en-US")} homes`, `${abbr} ${c.id} ${e}`);
      assert.equal(h!.low, q.p10.toLocaleString("en-US"));
      assert.equal(h!.high, q.p90.toLocaleString("en-US"));
      const where = `${abbr} ${c.id} ${e}`;
      for (const t of [h!.context, h!.lead, h!.tail, h!.compared, h!.economy, h!.driver ?? "", ...h!.caveats, h!.more.lenses ?? "", h!.more.bottleneck ?? "", h!.more.literature?.text ?? "",
        ...h!.more.lines.flatMap((l) => [l.label, l.range, l.note])]) clean(t, where);
      // separate lines are never part of the headline unless the run says so; manufactured homes never are
      for (const l of h!.more.lines.filter((x) => /Manufactured/.test(x.label))) assert.equal(l.inHeadline, false);
      for (const l of levels) clean(areaSet(a, c, e, l, b, hero, new Map()).gap ?? "", `${where} ${l}`);
    }
  }
});

test("rents and values: the literature caveat is the guided answer's own sentence", () => {
  assert.ok(read("app/src/components/AnswerCard.tsx").includes(ONE_SIGNED));
  const a = answersFor("PA");
  const h = heroAnswer(a, a.choices.find((c) => c.id === "hb2185")!, "typical")!;
  assert.equal(h.more.literature?.oneSigned, true);
  const mh = a.context.manufactured_placed_five_year;
  if (mh) assert.ok(h.more.lines.some((l) => /Manufactured homes/.test(l.label) && !l.inHeadline && l.range.includes(mh.p50.toLocaleString("en-US"))));
});

test("the state readings are hero.json's baselines, each copied from its run file (R14 checks the same extract)", () => {
  const rows = nationalRows(hero);
  assert.equal(rows.length, 51);
  for (const r of rows.filter((x) => existsSync(join(ROOT, x.path)))) {
    const run = json(r.path);
    const at = r.pointer.split("/").slice(1).reduce((o: Record<string, unknown>, k: string) => o[k] as Record<string, unknown>, run) as unknown as { p10: number; p50: number; p90: number };
    assert.deepEqual([at.p10, at.p50, at.p90], [r.p10, r.p50, r.p90], r.abbr);
  }
  assert.match(read("tools/brief_check.py"), /HERO_EXTRACT = "app\/public\/bundles\/hero.json"/);
});

test("Full result: the workspace with state, policy and economy where it carries them; the guided answer or national map otherwise", () => {
  assert.equal(fullResult("/", "PA", answersFor("PA").choices.find((c) => c.id === "hb2186")!, "downturn").href, "/workspace/?state=PA&geo=state&policy=hb2186&economy=downturn");
  assert.equal(fullResult("/", "NH", answersFor("NH").choices.find((c) => c.id === "adu")!, "typical").href, "/workspace/?state=NH&geo=state&policy=adu");
  assert.equal(fullResult("/", "PA", null, "typical").href, "/workspace/?state=PA&geo=state");
  assert.equal(fullResult("/", "NH", answersFor("NH").choices.find((c) => c.id === "single_stair")!, "typical").href, "/guided/?state=NH&choice=single_stair");
  assert.equal(fullResult("/", "KS", answersFor("KS").choices.find((c) => c.id === "fees")!, "expansion").href, "/guided/?state=KS&choice=fees&economy=expansion");
  assert.equal(fullResult("/", "TX", null, "typical").href, "/national/?show=TX");
  assert.equal(fullResult("/", "US", null, "typical").href, "/national/");
});

test("the legend names the tallest column drawn, not another choice's", () => {
  const t = sharedScaleText(144, 37, "median added homes per House district");
  assert.match(t, /tallest column drawn now is 37 homes/);
  assert.match(t, /same for every bill and reform/);
  const src = read("app/src/components/hero/FrontDoor.tsx");
  assert.match(src, /sharedScaleText\(sets\.max\[level\], drawnMax/);
  assert.match(src, /drawable && drawnMax > 0/, "no scale text when nothing is drawn");
});

test("WebGL missing, refused or lost: the flat national map is drawn in place, automatically", () => {
  const src = read("app/src/components/hero/FrontDoor.tsx");
  assert.match(src, /getContext\("webgl2"\) \?\? c\.getContext\("webgl"\)/);
  assert.match(src, /webglcontextlost/);
  assert.match(src, /catch \(e\) \{\s*setFlat\(/, "a Map constructor failure switches to the flat map");
  assert.match(src, /START_TIMEOUT_MS/);
  assert.match(src, /<NationalMap key=\{sel\} \/>/);
  assert.match(src, /readParam\("flat"\) === "1"/);
});

test("reduced motion: no drift, flights or rising columns; transitions off", () => {
  const src = read("app/src/components/hero/FrontDoor.tsx");
  assert.match(src, /prefers-reduced-motion: reduce/);
  assert.match(src, /if \(ms <= 0 \|\| reduced\(\)\) \{ fn\(1\)/);
  assert.match(src, /if \(reduced\(\)\) \{ m\.jumpTo/);
  assert.match(src, /if \(!m \|\| reduced\(\) \|\| drift\.current !== null\) return;/);
  assert.match(read("app/src/theme/hero.css"), /@media \(prefers-reduced-motion: reduce\)/);
});

test("the home page is the guided answer again (D-453); /guided/ still opens it; the 3D map has its own page and menu entry", () => {
  const home = read("app/src/entries/home.tsx");
  assert.match(home, /<GuidedAnswer \/>/);
  assert.doesNotMatch(home, /FrontDoor|hero\.css/);
  assert.match(read("app/index.html"), /src\/entries\/home\.tsx/);
  // links shared while the map was the home page (/?state=..&bill=..) open the map's own page with their address
  assert.match(home, /\["bill", "level", "area", "flat", "view"\]/);
  assert.match(home, /location\.replace\(`\$\{BASE\}3d-map\/\$\{window\.location\.search\}/);
  assert.match(home, /!q\.has\("choice"\)/, "a guided-answer link is never sent away");
  assert.match(read("app/src/entries/guided.tsx"), /<GuidedAnswer \/>/);
  assert.match(read("app/guided/index.html"), /src\/entries\/guided\.tsx/);
  assert.match(read("app/vite.config.ts"), /guided: resolve\(root, "guided\/index.html"\)/);
  const map = read("app/src/entries/map3d.tsx");
  assert.match(map, /<FrontDoor \/>/);
  assert.match(map, /import "\.\.\/theme\/hero\.css";/);
  assert.match(read("app/3d-map/index.html"), /src\/entries\/map3d\.tsx/);
  assert.match(read("app/vite.config.ts"), /map3d: resolve\(root, "3d-map\/index.html"\)/);
  const menu = read("app/src/components/siteLinks.ts");
  assert.match(menu, /\["", "Guided answer"\]/);
  assert.match(menu, /\["3d-map\/", "3D map"\]/);
});

test("the 3D map's dark colours stay on its own page; the shared tokens keep the original light look (D-453)", () => {
  const tokens = read("app/src/theme/tokens.css");
  // D-454: the shared tokens have no dark block at all (the light site is always light); the 3D map's dark values for
  // them are in three-d-map-dark.css, loaded by that page alone
  assert.doesNotMatch(tokens, /prefers-color-scheme/, "no token is darkened for every page");
  assert.match(tokens, /color-scheme: light;/);
  assert.match(read("app/src/theme/three-d-map-dark.css"), /@media \(prefers-color-scheme: dark\)/);
  assert.match(read("app/src/entries/map3d.tsx"), /import "\.\.\/theme\/three-d-map-dark\.css";/);
  assert.doesNotMatch(read("app/src/theme/outputs-doc.css"), /prefers-color-scheme|data-theme/, "the documents have no dark version");
  assert.match(read("app/src/theme/outputs-doc.css"), /color-scheme: light;/);
  assert.doesNotMatch(tokens, /--hero-card-solid/);
  assert.match(tokens, /--hero-terrain-dim: 1;/, "the map still reads its light terrain setting");
  const hero = read("app/src/theme/hero.css");
  assert.match(hero, /@media \(prefers-color-scheme: dark\) \{\n  :root \{[^}]*--hero-card: rgba\(18, 27, 41, 0\.94\);/);
  // hero.css is loaded by the 3D map page only
  for (const f of readdirSync(join(APP, "src", "entries"))) {
    if (f === "map3d.tsx") continue;
    assert.doesNotMatch(read(`app/src/entries/${f}`), /hero\.css|three-d-map-dark\.css/, f);
  }
  assert.doesNotMatch(read("app/src/theme/workspace.css") + read("app/src/theme/theme.css"), /hero\.css/);
});

test("no prototype ships: no route, title, entry or component name", () => {
  assert.ok(!existsSync(join(APP, "hero-prototype")), "app/hero-prototype is gone");
  assert.ok(!existsSync(join(APP, "src", "entries", "hero.tsx")));
  assert.doesNotMatch(read("app/vite.config.ts"), /hero-prototype\/index/);
  for (const f of ["app/index.html", "app/guided/index.html", "app/3d-map/index.html", "app/src/entries/home.tsx", "app/src/entries/map3d.tsx", ...readdirSync(join(APP, "src", "components", "hero")).map((f) => `app/src/components/hero/${f}`)]) {
    const s = read(f);
    assert.doesNotMatch(s.replace(/docs\/HERO-PROTOTYPE[\w-]*\.md/g, ""), /prototype/i, f);
  }
  assert.ok(!existsSync(join(APP, "public", "hero", "hero-final.png")), "the static frame image (numbers baked into a picture, unchecked) is not shipped");
});

test("tagline, level reason, scoped lenses and budgets, combined bills: present and clean", () => {
  const src = read("app/src/components/hero/FrontDoor.tsx");
  const tag = /export const TAGLINE = "([^"]+)"/.exec(read("app/src/components/tagline.ts"))?.[1] ?? "";
  assert.equal(tag, "Policy in plain sight"); // Paul's choice
  assert.match(src, /\{TAGLINE\}/);
  assert.doesNotMatch(read("app/src/components/Shell.tsx"), /TAGLINE|site-tagline/, "the light site header shows the name alone, as before D-437 (D-453)");
  clean(tag, "tagline");
  assert.match(src, /Showing House districts, the areas legislators represent/);
  assert.match(src, /has no \$\{LEVELS\.find\(\(l\) => l\.id === levelAsked\)!\.one\} figures in the committed outputs/);
  const more = read("app/src/components/hero/HeroMore.tsx");
  assert.match(more, /lenses\/\$\{s\.kind\}\//, "area lens files");
  assert.match(more, /the statewide lenses are shown/, "next level up, labelled");
  assert.match(more, /<FiscalPanel /);
  assert.match(read("app/src/components/hero/HeroCombine.tsx"), /<CombinedPanel f=\{f\} combo=\{combo\} economy=\{economy\} \/>/);
  for (const f of ["HeroMore.tsx", "HeroCombine.tsx", "FrontDoor.tsx", "HeroPanel.tsx"]) {
    const s = read(`app/src/components/hero/${f}`);
    for (const m of s.matchAll(/>([^<>{}]{12,})</g)) clean(m[1]!, f);
  }
});

test("the coverage line is the test record's measured figure, not a fixed promise; the median is the middle estimate", () => {
  const sc = json("app/public/bundles/scorecard.json");
  const line = coverageLine(sc)!;
  const t = sc.tests.find((x: { figures: { parts: { ptr: string }[] }[] }) => x.figures.some((f) => f.parts.some((p) => p.ptr === "/county/arms/freeze3/coverage80")));
  const inside = t.figures.flatMap((f: { parts: { ptr: string; text: string }[] }) => f.parts).find((p: { ptr: string }) => p.ptr === "/county/arms/freeze3/coverage80").text;
  assert.ok(line.includes(inside), line);
  clean(line, "coverage line");
  const panel = read("app/src/components/hero/HeroPanel.tsx");
  assert.doesNotMatch(panel, /Most likely|most likely/);
  assert.match(panel, /Middle estimate/);
  assert.doesNotMatch(read("app/src/components/hero/FrontDoor.tsx"), /hero-final|poster/i, "no static picture of figures on the front door");
});
