// Front lane, the judging panel's five points: the bill-text check one tap from the front page; Find by town or
// county; a reason on districts that show 0; the district map shaded and clickable; the answer first.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { matchPlaces, parseMunis } from "../../app/src/components/hero/findPlaces.ts";
import { zeroReason } from "../../app/src/components/hero/zeroReason.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const read = (p: string) => readFileSync(join(ROOT, p), "utf8");

test("1. Test your bill text: on the front page's control card, opening the workspace's bill-text section for Pennsylvania", () => {
  const fd = read("app/src/components/hero/FrontDoor.tsx");
  assert.match(fd, /href=\{paUploadHref\(BASE, sel === "PA" \? choice\?\.id : null\)\}>Test your bill text<\/a>/);
  assert.match(fd, /<UploadAvailability base=\{BASE\} stateName=\{stateName\} \/>/);
  assert.match(read("app/src/components/BillUpload.tsx"), /workspace\/\?state=PA\$\{bill \?[^\n]*&upload=1/);
  const ws = read("app/src/components/workspace/Workspace.tsx");
  assert.match(ws, /useState\(\(\) => window\.location\.hash === "#test-bill"\)/);
  assert.match(ws, /useState\(uploadOpen \|\| testBill\)/);
  assert.match(ws, /if \(!\(testBill \|\| uploadOpen\) \|\| !ready\) return;/);
  assert.match(ws, /querySelector<HTMLTextAreaElement>\("textarea"\)\?\.focus/);
});

test("2. Find by place: Pittsburgh and Allegheny County return the House and Senate districts the committed funnel index lists", () => {
  const munis = parseMunis(JSON.parse(read("app/public/bundles/pa/funnel_geo/index.json")));
  assert.ok(munis.length > 2500);
  const counties = [{ id: "42003", name: "Allegheny County" }, { id: "42101", name: "Philadelphia County" }];
  const hits = matchPlaces("pittsburgh", counties, munis);
  const city = hits.find((h) => h.name === "Pittsburgh city")!;
  assert.ok(city, "Pittsburgh city is found");
  assert.equal(city.countyName, "Allegheny County");
  const src = munis.find((m) => m.id === "4200361000")!;
  assert.deepEqual(city.house, [...src.house].sort());
  assert.ok(city.house.length > 1 && city.senate.length > 0);
  const county = matchPlaces("allegheny", counties, munis).find((h) => h.kind === "county")!;
  for (const d of city.house) assert.ok(county.house.includes(d), "a county's districts include its towns' districts");
  assert.deepEqual(matchPlaces("pi", counties, munis), [], "three letters or more");
  assert.match(read("app/src/components/hero/HeroDialogs.tsx"), /covering \$\{h\.kind === "municipality"/);
});

test("3. a district at 0 says why, from the funnel's own figures; nothing invented", () => {
  const q = (p10: number, p50: number, p90: number) => ({ p10, p50, p90 });
  assert.match(zeroReason({ reach: "reached", unlocked: { lots: q(0, 0, 0) } }, "HB 2186")!, /^Why 0: the model finds no lots here that HB 2186 makes eligible/);
  assert.match(zeroReason({ reach: "reached", unlocked: { lots: q(10, 40, 90) }, fits: { lots: q(0, 0, 3) } }, "HB 2186")!, /none has room/);
  assert.match(zeroReason({ reach: "reached", unlocked: { lots: q(300, 1313, 2311) }, fits: { lots: q(53, 916, 2060) }, likely_built: { homes: q(0, 0, 9) } }, "HB 2186")!,
    /a median 920 eligible lots here have room, but the share likely to build within five years puts the middle estimate at 0 \(range 0 to 9 homes\)\./);
  assert.equal(zeroReason({ reach: "not_reached" }, "HB 2186"), null, "the card already says Not reached");
  assert.equal(zeroReason(null, "HB 2186"), null);
  // House District 181 (Philadelphia) under HB 2186: the committed file gives lots that fit and a 0 middle
  const o = JSON.parse(read("app/public/bundles/pa/funnel_geo/house/181.json")).bills.hb2186.settings.official;
  assert.match(zeroReason(o, "HB 2186")!, /^Why 0: a median [\d,]+ eligible lots here have room/);
  assert.match(read("app/src/components/hero/FrontDoor.tsx"), /pickedFig\.q\.p50 === 0 && <ZeroReason /);
});

test("4. the district map is shaded with the warm heat ramp, not grey", () => {
  // D-561 (UI redesign): an ordered multicolour ramp replaced the warm one; still never grey, and each step darker
  const t = read("app/src/theme/tokens.css");
  const ramp = [0, 1, 2, 3, 4].map((i) => new RegExp(`--map-ramp-${i}: #([0-9a-f]{6});`).exec(t)?.[1]);
  assert.ok(ramp.every(Boolean), "five ramp steps");
  const rgb = (h: string) => [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16));
  const lum = (h: string) => { const [r, g, b] = rgb(h).map((v) => { const c = v / 255; return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; }); return 0.2126 * r! + 0.7152 * g! + 0.0722 * b!; };
  for (const h of ramp) { const [r, g, b] = rgb(h!); assert.ok(Math.max(r!, g!, b!) - Math.min(r!, g!, b!) >= 24, `#${h} is not grey`); }
  for (let i = 1; i < 5; i++) assert.ok(lum(ramp[i]!) < lum(ramp[i - 1]!), `ramp step ${i} is darker than step ${i - 1}`);
});

test("5. answer first: a first visit lands in Pennsylvania with its first bill chosen; any choice ends that", () => {
  const fd = read("app/src/components/hero/FrontDoor.tsx");
  assert.match(fd, /const autoBill = useRef\(!readParam\("state"\) && !readParam\("bill"\)\);/);
  assert.match(fd, /leadChoice\(answers\.choices\) \?\? answers\.choices\[0\]/); // the ADU bill leads (labels lane)
  assert.match(fd, /const choose = \(abbr: string\) => \{ endHold\(\); autoBill\.current = false;/);
});
