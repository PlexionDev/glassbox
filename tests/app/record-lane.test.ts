// f7/record: "Who already did this" (precedents), promise and delivery, and the first reading of new housing bills.
// Each committed bundle is its builder's output from committed records; every precedent figure re-reads from its record
// by JSON Pointer; nothing sealed is a source; figures for new bills are Pennsylvania's only; nothing on these pages
// sends anything to anyone; no dash, internal code or banned word (inside other words too) on screen.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { buildPrecedents } from "../../app/scripts/build-precedents.ts";
import { buildPromise } from "../../app/scripts/build-promise.ts";
import { anchorValue, countText, kindOf, parsePrecedents, pointer, precedentsFor, rowText } from "../../app/lib/precedents.ts";
import { deliveryFor, dueFallback, latestRows, monthText, parsePromise, parseScoreLines, type ScoreRow } from "../../app/lib/promise.ts";
import { forList, parseFirstReading, readList, touches, writeList, LIST_KEY, type FirstReadingFile, type ReadBill } from "../../app/lib/firstReading.ts";
import { bannedPatterns, insideWords } from "../../app/lib/outputs/banned.ts";

const ROOT = join(import.meta.dirname, "..", "..");
const read = (p: string) => readFileSync(join(ROOT, p), "utf8");
const json = (p: string) => JSON.parse(read(p)) as unknown;
const BANNED = insideWords(bannedPatterns(read("tools/rules/config.yaml"))).map((p) => new RegExp(p, "i"));
const CODE = /\b[DER]-\d{2,4}[a-z]?\b/;
const SEALED = [/validation\/retrocasts\//, /validation\/fresh_adu/, /validation\/sealed_county_years/, /locked/, /data\/asof\//, /data\/raw_asof\//, /data\/partc_parcels\//, /docs\/generated\/runs\//, /permit-private/];

/** Every string in a value, with its path (keys named as sources, URLs and pointers are not screen text). */
function strings(x: unknown, path = ""): [string, string][] {
  if (typeof x === "string") return [[path, x]];
  if (Array.isArray(x)) return x.flatMap((v, i) => strings(v, `${path}/${i}`));
  if (x && typeof x === "object") return Object.entries(x).flatMap(([k, v]) => strings(v, `${path}/${k}`));
  return [];
}
const NOT_SCREEN = /\/(src|ptr|url|sources|path|sha256|file|feed|id|official_url|run_id|inside_src|by_year_src|lever|scores_file|source_url|about|links_source)(\/|$)/;
function screenClean(label: string, x: unknown) {
  for (const [p, s] of strings(x)) {
    if (NOT_SCREEN.test(p)) continue;
    assert.ok(!/[–—]/.test(s), `${label}${p}: a dash in ${JSON.stringify(s)}`);
    assert.ok(!CODE.test(s), `${label}${p}: an internal code in ${JSON.stringify(s)}`);
    for (const b of BANNED) assert.ok(!b.test(s), `${label}${p}: banned word ${b} in ${JSON.stringify(s)}`);
    // the live check's page-text rule (tools/f5_live_check.ts): words that read as unfinished work
    assert.ok(!/not available|coming later|\binterim\b/i.test(s), `${label}${p}: unfinished-work wording in ${JSON.stringify(s)}`);
  }
}

// ------------------------------------------------------------------ who already did this

const pre = parsePrecedents(json("app/public/bundles/precedents.json"));

test("precedents: the committed bundle is the builder's output from the committed records", () => {
  assert.deepEqual(JSON.parse(JSON.stringify(buildPrecedents())), pre);
});

test("precedents: every figure re-reads from its record file by JSON Pointer, and no source is sealed", () => {
  const docs = Object.fromEntries(Object.entries(pre.sources).map(([k, s]) => [k, json(s.path)]));
  for (const s of Object.values(pre.sources)) for (const r of SEALED) assert.ok(!r.test(s.path), `${s.path} is sealed`);
  const list = json("bills/precedents/precedents.json") as { places: { id: string; before: { parts: Parameters<typeof anchorValue>[1][] } | null; after: { total: Parameters<typeof anchorValue>[1] } }[] };
  for (const p of pre.places) {
    const src = list.places.find((x) => x.id === p.id)!;
    assert.equal(p.after.total.text, countText(Math.round(anchorValue(docs[src.after.total.src], src.after.total))));
    for (const [i, part] of (src.before?.parts ?? []).entries()) assert.equal(p.before!.anchors[i]!.text, countText(Math.round(anchorValue(docs[part.src], part))));
    for (const k of ["p10", "p50", "p90"] as const) assert.equal(p.forecast[k].text, countText(pointer(docs[p.forecast[k].src], p.forecast[k].ptr) as number));
    assert.equal(p.inside, pointer(docs[p.inside_src.src], p.inside_src.ptr));
    for (const a of [p.after.total, p.forecast.p10, ...(p.before?.anchors ?? [])]) assert.ok(!/locked_test_set/.test(a.ptr), `${p.id}: the locked set is never shown`);
  }
});

test("precedents: Montana and the locked set are never listed; every place has a law link or says why not", () => {
  for (const p of pre.places) {
    assert.ok(!/montana|\bMT\b/i.test(`${p.place} ${p.law}`), `${p.id} names Montana`);
    assert.ok(p.links.length > 0 || (p.links_note ?? "").length > 0, `${p.id}: no link and no reason`);
    for (const l of p.links) assert.match(l.url, /^https:\/\//);
  }
  screenClean("precedents", pre);
});

test("precedents: the ADU card lists California 2017 and New Hampshire 2017 with before, after and the forecast on record", () => {
  const adu = precedentsFor(pre, kindOf("adu"));
  assert.deepEqual(adu.map((p) => p.id).sort(), ["ca_adu_2017", "nh_adu_2017"]);
  const nh = adu.find((p) => p.id === "nh_adu_2017")!;
  const t = rowText(nh);
  assert.match(t.before, /About 14 a year before the law/);
  assert.match(t.after, /^31 over 2018 to 2019 \(15 in 2018, 16 in 2019\)\.$/);
  assert.match(t.forecast, /^Forecast range on record: 4 to 39, middle estimate 14\.$/);
  assert.equal(t.verdict, "The actual count was inside the range.");
  assert.equal(rowText(pre.places.find((p) => p.id === "portland_rip_2020")!).verdict, "The actual count was outside the range.");
});

test("precedents: parking lists only bundles, each saying its parking part is not separated; transit and fees say none is on record", () => {
  const parking = precedentsFor(pre, "parking");
  assert.ok(parking.length >= 2);
  for (const p of parking) assert.match(p.kinds.parking ?? "", /not separated/);
  for (const k of ["tod", "fees"] as const) {
    assert.equal(precedentsFor(pre, k).length, 0);
    assert.match(pre.none_note[k], /no comparison is shown/);
  }
  assert.equal(kindOf("lot_size_cap"), "lot_size");
  assert.deepEqual(precedentsFor(pre, "lot_size").map((p) => p.id), ["houston_lot_size_2013"]);
});

test("precedents: the block sits under the guided answer card and under every comparison card", () => {
  assert.match(read("app/src/components/GuidedAnswer.tsx"), /<AnswerCard [^\n]*\/>\n\s*<Precedents mechanism=\{choice\.mechanism\} \/>/);
  assert.match(read("app/src/components/Compare.tsx"), /<Precedents mechanism=\{c\.mechanism\} compact \/>/);
});

// ------------------------------------------------------------------ promise and delivery

const prom = parsePromise(json("app/public/bundles/promise.json"));

test("promise: the committed bundle is the builder's output; one page per enacted law the model carries, none for Pennsylvania or Montana", () => {
  assert.deepEqual(JSON.parse(JSON.stringify(buildPromise())), prom);
  assert.deepEqual(prom.laws.map((l) => l.id).sort(), ["CO-HB25-1273-2025", "FL-SB102-2023", "KS-HB2088-2025", "KS-SB418-2026", "ME-LD1829-2025", "NH-RSA674-80-2025", "NH-SB282-2025", "WY-HB2-2026"]);
  for (const l of prom.laws) {
    assert.ok(!["PA", "MT"].includes(l.state));
    const bl = json(l.part.src);
    assert.deepEqual(pointer(bl, l.part.ptr), l.part.q, `${l.id}: the figure is the one published`);
    assert.deepEqual(pointer(bl, l.path.ptr), l.path.q);
    assert.ok(l.part.q[0] <= l.part.q[1] && l.part.q[1] <= l.part.q[2]);
    const dates = read(l.ledger).split("\n").filter((x) => x.includes(`"docs/generated/runs/${l.state.toLowerCase()}.json"`)).map((x) => (JSON.parse(x) as { date: string }).date).sort();
    assert.equal(l.fixed, dates.at(-1), `${l.id}: the day fixed is the forecast ledger's latest date for the state's run`);
    assert.equal(l.first_fixed, dates[0]);
    const runDoc = json(l.ledger_run_file) as { run_id: string; baseline: { five_year_total: { p10: number; p50: number; p90: number } } };
    assert.equal(runDoc.run_id, l.ledger_run_id, `${l.id}: the ledger run named is the state's run file`);
    const t = runDoc.baseline.five_year_total;
    assert.deepEqual([t.p10, t.p50, t.p90], l.path.q, `${l.id}: both named runs carry the same current-law path`);
    assert.equal((json(l.run_src) as { runs: { current: { run_id: string } } }).runs.current.run_id, l.run_id);
  }
  screenClean("promise", prom.laws.map(({ law, reading, reach, not_validated }) => ({ law, reading, reach, not_validated })));
});

const row = (o: Partial<ScoreRow>): ScoreRow => ({ forecast_id: "ks-current-path", state: "KS", run_id: "r1", quantity: "q", years: [2027, 2031], forecast_q: [1, 2, 3], fixed: "2026-12-12", year: 2027, actual: null, actual_source: null, status: "waiting", due: "2028-06", scored_at: null, terms_sha256: "t", pointer: "/baseline/by_year", ...o });

test("promise: the scoring log's latest line per key wins, and a scored line must carry its actual", () => {
  const rows = [row({}), row({ year: null, pointer: "/baseline/five_year_total", due: "2032-12" }), row({ status: "scored", actual: 9, scored_at: "2028-06-30T00:00:00Z" }), row({ forecast_id: "nh-current-path", state: "NH" })];
  assert.equal(latestRows(rows).length, 3);
  const ks = deliveryFor(rows, "KS");
  assert.deepEqual(ks.map((r) => [r.year, r.status, r.actual]), [[null, "waiting", null], [2027, "scored", 9]]);
  assert.throws(() => parseScoreLines(JSON.stringify(row({ status: "scored" }))), /scored with no actual/);
  assert.equal(monthText("2032-12"), "December 2032");
  assert.match(dueFallback([2027, 2028, 2029, 2030, 2031]), /from 2027 to 2031 .* Nothing has been counted yet\.$/);
});

test("promise: the page says when the figure was fixed, that the law's part cannot be seen alone, and never rescores", () => {
  const src = read("app/src/components/PromisePage.tsx");
  assert.match(src, /after the law passed and before any permits for \{span\} were counted/);
  assert.match(src, /A law's own part cannot be seen in permit counts by itself/);
  assert.match(src, /died at the end of the 2025 to 2026 session; analyzed as a proposal/);
  assert.doesNotMatch(src, /\bscore\(|interval_score|pinball/);
});

// ------------------------------------------------------------------ first reading

const fr = parseFirstReading(json("app/public/bundles/first_reading.json"));
const bill = (o: Partial<ReadBill>): ReadBill => ({ id: "ks-hb1", state: "KS", number: "HB 1", title: "t", plain_title: null, sponsor: null, chamber: "House", status: "s", last_action: null, last_action_date: null, official_url: "https://x.test/", introduced: "2027-01-12", reading_posted: "2027-01-12", text: "none", mapping: null, figures: false, reach: { statewide: true, named: [], house: ["001", "002"], senate: ["001"] }, ...o });

test("first reading: the working states are listed, figures are Pennsylvania's only, and every district list matches the state's districts", () => {
  assert.deepEqual(Object.keys(fr.states).sort(), ["IN", "KS", "NH", "OK", "PA"]);
  for (const [k, s] of Object.entries(fr.states)) {
    assert.equal(s.figures, k === "PA");
    const ds = json(`app/public/bundles/${k.toLowerCase()}/districts/districts.json`) as { chamber: string }[];
    assert.equal(s.house_total, ds.filter((d) => d.chamber === "house").length, `${k} House districts`);
    assert.equal(s.senate_total, ds.filter((d) => d.chamber === "senate").length, `${k} Senate districts`);
  }
  const bad: FirstReadingFile = { ...fr, bills: [bill({ figures: true })] };
  assert.throws(() => parseFirstReading(bad), /Pennsylvania only/);
  screenClean("first reading", fr.states);
});

test("first reading: a statewide bill reaches every district; a bill naming a county reaches only that county's districts", () => {
  const sw = bill({});
  const local = bill({ id: "ks-hb2", reach: { statewide: false, named: ["Douglas County"], house: ["010"], senate: ["002"] } });
  assert.ok(touches(sw, { state: "KS", chamber: "senate", district: "040" }));
  assert.ok(!touches(sw, { state: "PA", chamber: "house", district: "001" }));
  assert.ok(touches(local, { state: "KS", chamber: "house", district: "010" }));
  assert.ok(!touches(local, { state: "KS", chamber: "house", district: "011" }));
  const f: FirstReadingFile = { ...fr, bills: [sw, local] };
  assert.deepEqual(forList(f, [{ state: "KS", chamber: "house", district: "011" }]).map((x) => x.bill.id), ["ks-hb1"]);
});

test("first reading: the list lives in the browser's own storage, and the page and its job send nothing to anyone", () => {
  const mem = new Map<string, string>();
  const store = { getItem: (k: string) => mem.get(k) ?? null, setItem: (k: string, v: string) => void mem.set(k, v) };
  writeList(store, [{ state: "PA", chamber: "senate", district: "009" }]);
  assert.deepEqual(readList(store), [{ state: "PA", chamber: "senate", district: "009" }]);
  assert.ok(mem.has(LIST_KEY));
  mem.set(LIST_KEY, "not json");
  assert.deepEqual(readList(store), []);
  for (const f of ["app/src/components/FirstReading.tsx", "app/lib/firstReading.ts", "bills/first_reading.py"]) {
    const s = read(f);
    assert.doesNotMatch(s, /mailto:|sms:|smtplib|sendBeacon|method:\s*["']POST|twilio|sendgrid|webhook|Notification\(/i, `${f} must not send anything`);
  }
  const feed = read("app/public/feeds/first-reading.xml");
  assert.match(feed, /^<\?xml version="1\.0" encoding="utf-8"\?>\n<feed xmlns="http:\/\/www\.w3\.org\/2005\/Atom">/);
  assert.equal((feed.match(/<entry>/g) ?? []).length, fr.bills.length);
});

test("record lane pages: on screen copy carries no dash, internal code or banned word", () => {
  for (const f of ["app/src/components/Precedents.tsx", "app/src/components/PromisePage.tsx", "app/src/components/FirstReading.tsx", "app/lib/promise.ts", "app/lib/firstReading.ts", "app/lib/precedents.ts"]) {
    const text = read(f).split("\n").filter((l) => !/^\s*(\*|\/\/|\/\*\*|import )/.test(l)).join("\n");
    assert.ok(!/[–—]/.test(text), `${f}: a dash`);
    const quoted = [...text.matchAll(/(["'`>])([^"'`<>{}\n]{12,})\1?/g)].map((m) => m[2]!);
    for (const q of quoted) for (const b of BANNED) assert.ok(!b.test(q), `${f}: banned word ${b} in ${JSON.stringify(q)}`);
  }
});
