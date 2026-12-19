// The 3D map (D-437; at /3d-map/ from D-453; the home page again by the front lane, Paul 2026-12-10): every figure it
// shows is read from a committed bundle that the number checks cover; its on-screen text has no codes, banned words or
// dashes for any state, choice and economy; "Full result" carries the state, policy and economy; WebGL failure and
// reduced motion are handled; the load sequence, hover names and heat-topo surface are in place; /3d-map/ and old
// guided-answer links still arrive; no page has a dark version; the build ships the page and no "prototype".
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
import { formatCount } from "../../app/lib/stats.ts"; // D-537: home counts shown to people are rounded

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
      assert.equal(h!.median, `${formatCount(q.p50)} homes`, `${abbr} ${c.id} ${e}`);
      assert.equal(h!.low, formatCount(q.p10));
      assert.equal(h!.high, formatCount(q.p90));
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
  if (mh) assert.ok(h.more.lines.some((l) => /Manufactured homes/.test(l.label) && !l.inHeadline && l.range.includes(formatCount(mh.p50))));
});

test("the state readings are hero.json's baselines, each copied from its run file (R14 checks the same extract)", () => {
  const rows = nationalRows(hero);
  assert.equal(rows.length, 50); // every state and DC except Montana, which is sealed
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
  // D-535: every state the site index lists opens in the workspace (Kansas included); a state with results but no
  // workspace pages (hasPages false) still opens the guided answer
  assert.equal(fullResult("/", "KS", answersFor("KS").choices.find((c) => c.id === "fees")!, "expansion").href, "/workspace/?state=KS&geo=state&policy=fees&economy=expansion");
  assert.equal(fullResult("/", "KS", answersFor("KS").choices.find((c) => c.id === "fees")!, "expansion", false).href, "/guided/?state=KS&choice=fees&economy=expansion");
  assert.equal(fullResult("/", "TX", null, "typical").href, "/national/?show=TX");
  assert.equal(fullResult("/", "US", null, "typical").href, "/national/");
});

test("the heat-topo surface replaces the columns: one smooth relief, its legend says what height and colour mean (front lane)", () => {
  const src = read("app/src/components/hero/FrontDoor.tsx");
  // D-519: in a state the colour is the bill's added homes in each area, never per square mile; the national view says its own
  assert.match(src, /Height and color show the homes \$\{!choice \? "the bill" : choice\.kind === "bill" \? choiceName\(choice\) : `the \$\{choiceName\(choice\)\}`\} would add in each \$\{levelLabel\.one\}: the middle estimate in its reading, not how built-up it is\. Where it adds none or almost none the map stays flat and uncolored\./);
  assert.match(src, /Height and color show each state's current-law path per square mile, smoothed between states\./);
  assert.doesNotMatch(src, /middle estimate per square mile/);
  assert.doesNotMatch(src, /fill-extrusion|columnFootprint|COLUMN_RADIUS_KM|ViewToggle|topDown/, "no towers and no 3D or top-down toggle");
  assert.match(src, /view: null/, "an old view=top link opens the one view and drops it from the address");
  assert.match(src, /type: "color-relief"/);
  assert.match(src, /type: "hillshade"/);
  assert.match(src, /setTerrain\(\{ source: "heat-dem"/);
  const heat = read("app/src/components/hero/heatSurface.ts");
  assert.match(heat, /addProtocol\(HEAT_PROTOCOL/, "the surface's tiles are made in the page (no request leaves it)");
  assert.doesNotMatch(heat, /fetch\(|https?:\/\//, "no network");
  // one scale per state and level, shared by every bill and reform there, so heights compare across choices
  assert.match(src, /g\.scale = Math\.max\(0, \.\.\.choices\.map/);
});

test("load sequence: the United States first with Pennsylvania in the State menu, a two-second hold, then Pennsylvania; shared links do not wait", () => {
  const src = read("app/src/components/hero/FrontDoor.tsx");
  assert.match(src, /const HOME_STATE = "PA";/);
  assert.match(src, /const HOLD_MS = 2000;/);
  assert.match(src, /useState\(\(\) => !readParam\("state"\) && !readParam\("bill"\)\)/, "the hold only without a state or bill in the address");
  assert.match(src, /const menuState = holding && sel === "US" \? HOME_STATE : sel;/);
  assert.match(src, /state: sel === "US" \? null : sel/, "state=PA is written only once the map is in Pennsylvania");
  for (const where of ["const choose = (abbr: string) => { endHold(); autoBill.current = false;", "onChange={(e) => { endHold(); autoBill.current = false; setChoiceId", "onChange={(e) => { endHold(); setEconomy", "onClick={() => { endHold(); setLevel", "const touched = () => { stopDrift(); endHold(); };"]) assert.ok(src.includes(where), where);
});

test("hover: the area under the pointer is outlined and named (state, county, House or Senate district), for the mouse only", () => {
  const src = read("app/src/components/hero/FrontDoor.tsx");
  assert.match(src, /id: "hover-fill"/);
  assert.match(src, /id: "hover-line"/);
  assert.match(src, /id: "state-hover-line"/);
  assert.match(src, /title = areaLabel\(level, raw, id, sel\)/);
  assert.match(src, /membersFor\(membersRec, level, id\)/);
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

test("reduced motion: no drift, flights or rising surface; transitions off", () => {
  const src = read("app/src/components/hero/FrontDoor.tsx");
  assert.match(src, /prefers-reduced-motion: reduce/);
  assert.match(src, /if \(ms <= 0 \|\| reduced\(\)\) \{ fn\(1\)/);
  assert.match(src, /if \(reduced\(\)\) \{ m\.jumpTo/);
  assert.match(src, /if \(!m \|\| reduced\(\) \|\| drift\.current !== null\) return;/);
  assert.match(read("app/src/theme/hero.css"), /@media \(prefers-reduced-motion: reduce\)/);
});

test("the home page is the 3D map again (front lane, Paul 2026-12-10); /guided/ opens the guided answer; /3d-map/ sends its address home", () => {
  const home = read("app/src/entries/home.tsx");
  assert.match(home, /<FrontDoor \/>/);
  assert.match(home, /import "\.\.\/theme\/hero\.css";/);
  assert.match(home, /<Shell siteNav=\{false\}>/, "no site header on the map page");
  assert.match(read("app/index.html"), /src\/entries\/home\.tsx/);
  // a guided-answer link shared while it was the home page (/?state=..&choice=..) opens the guided answer
  assert.match(home, /\.has\("choice"\)/);
  assert.match(home, /location\.replace\(`\$\{BASE\}guided\/\$\{window\.location\.search\}\$\{window\.location\.hash\}`\)/);
  assert.match(read("app/src/entries/guided.tsx"), /<GuidedAnswer \/>/);
  assert.match(read("app/guided/index.html"), /src\/entries\/guided\.tsx/);
  assert.match(read("app/vite.config.ts"), /guided: resolve\(root, "guided\/index.html"\)/);
  // /3d-map/ keeps working: it sends its query and hash to the home page
  const map = read("app/src/entries/map3d.tsx");
  assert.match(map, /location\.replace\(`\$\{import\.meta\.env\.BASE_URL\}\$\{window\.location\.search\}\$\{window\.location\.hash\}`\)/);
  assert.doesNotMatch(map, /FrontDoor|hero\.css/);
  assert.match(read("app/3d-map/index.html"), /src\/entries\/map3d\.tsx/);
  assert.match(read("app/vite.config.ts"), /map3d: resolve\(root, "3d-map\/index.html"\)/);
  const menu = read("app/src/components/siteLinks.ts");
  assert.match(menu, /\["", "3D map"\]/);
  assert.match(menu, /\["guided\/", "Guided answer"\]/);
  // D-561 (UI redesign): the map page carries the shared header (SiteHeader), whose More menu lists the site's pages
  assert.match(read("app/src/components/hero/FrontDoor.tsx"), /<SiteHeader query=/);
  assert.match(read("app/src/components/SiteHeader.tsx"), /new Map<string, string>\(SITE_LINKS\)/);
});

test("light only: no page has a dark version, the map page included (front lane; D-454)", () => {
  const tokens = read("app/src/theme/tokens.css");
  assert.doesNotMatch(tokens, /prefers-color-scheme/, "no token is darkened for any page");
  assert.match(tokens, /color-scheme: light;/);
  assert.ok(!existsSync(join(APP, "src", "theme", "three-d-map-dark.css")), "the map page's dark values are gone");
  for (const f of readdirSync(join(APP, "src", "theme")).filter((f) => f.endsWith(".css"))) assert.doesNotMatch(read(`app/src/theme/${f}`), /prefers-color-scheme:\s*dark/, f);
  for (const f of readdirSync(join(APP, "src", "entries"))) assert.doesNotMatch(read(`app/src/entries/${f}`), /three-d-map-dark/, f);
  assert.doesNotMatch(read("app/src/theme/outputs-doc.css"), /prefers-color-scheme|data-theme/, "the documents have no dark version");
  assert.match(read("app/src/theme/outputs-doc.css"), /color-scheme: light;/);
  assert.doesNotMatch(tokens, /--hero-card-solid/);
  // D-561 (UI redesign): the land is a near-white paper tone, every channel at least 0xf8
  const land = /--hero-map-land: #([0-9a-f]{6});/.exec(tokens)?.[1];
  assert.ok(land && [0, 2, 4].every((i) => parseInt(land.slice(i, i + 2), 16) >= 0xf8), "the map's land is white or near white");
  // hero.css is loaded by the home map page only
  for (const f of readdirSync(join(APP, "src", "entries"))) {
    if (f === "home.tsx") continue;
    assert.doesNotMatch(read(`app/src/entries/${f}`), /hero\.css/, f);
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
  // D-561 (UI redesign): the shared header (SiteHeader) carries the tagline on every page, the map page included
  assert.match(read("app/src/components/SiteHeader.tsx"), /\{TAGLINE\}/);
  assert.match(src, /<SiteHeader query=/);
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

test("zooming out stops at the whole country: no world copies, bounds around North America, a light sky (front lane)", () => {
  const src = read("app/src/components/hero/FrontDoor.tsx");
  assert.match(src, /renderWorldCopies: false,/);
  assert.match(src, /maxBounds: MAX_BOUNDS,/);
  assert.match(src, /m\.setMinZoom\(Math\.max\(0, cam\.zoom - 0\.25\)\)/);
  assert.match(src, /m\.on\("resize", \(\) => limitZoomOut\(m, el\.current\)\);/);
  assert.match(src, /sky: \{ "sky-color": c\.mapBg/);
  assert.match(read("app/src/theme/hero.css"), /^\.hero \{[^}]*background: var\(--hero-map-bg\); \}/m);
});

test("the reading panel has a mount point for the labels lane's KnownFacts, drawn where the confidence pill was", () => {
  const src = read("app/src/components/hero/HeroPanel.tsx");
  assert.match(src, /knownFacts\?: ReactNode/);
  assert.match(src, /<div className="hero-known-facts" data-slot="known-facts">\{knownFacts\}<\/div>/);
});
