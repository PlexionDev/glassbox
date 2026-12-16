/**
 * Freeze-5 live check of the app (D-411): every screen in every state at desktop and 375 px, in a headless Chromium.
 *
 * What:   Opens each page of the running app (default http://localhost:5181) at 1280 and 375 px wide through the
 *         Chrome DevTools Protocol, opens every <details>, and reports for each page and width: banned words, en or em
 *         dashes, "not available", "coming later" and "interim" anywhere in the page text; decision and experiment
 *         codes and Rules Gate rule numbers anywhere on the page, the sources views included, and in the text a reader meets in a tooltip or a
 *         screen reader (title, aria-label, alt; D-433: the sources views name the record instead of the code);
 *         console errors and uncaught exceptions; and a page
 *         wider than the window; internal planning references (win plan items, work phases, lane names; D-432) anywhere. Writes validation/freeze5/live_check.json; exits 1 on any finding.
 *         The browser is a permissive Chromium build (the one pipeline/briefs.py prints PDFs with), never Google Chrome.
 *         A page with a lever setting (lv= in the address) also fails when it shows no stored run for the setting.
 * Usage:  node tools/f5_live_check.ts [--base http://localhost:5181] [--out validation/freeze5/live_check.json]
 */
import { spawn } from "node:child_process";
import { existsSync, globSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { dirname } from "node:path";
import { parseArgs } from "node:util";
import { BANNED_SOURCES } from "../app/lib/outputs/banned.ts";
import { PLANNING } from "../app/lib/plain.ts";

const { values } = parseArgs({ options: { base: { type: "string", default: "http://localhost:5181" }, out: { type: "string", default: "validation/freeze5/live_check.json" }, only: { type: "string" } } });
const BASE = values.base!;
// local only: the app under test on this machine and the browser's own DevTools port (the outbound guard allows nothing else)
if (!/^http:\/\/(localhost|127\.0\.0\.1)(:\d+)?$/.test(BASE)) throw new Error(`live check: --base must be a local address (got ${BASE})`);

const STATES_ANSWER = [["PA", ["hb2186", "sb1346", "hb2185", "hb2155", "middle", "tod", "fees", "fees_documented"]], ["NH", ["adu", "middle", "parking", "tod", "fees"]],
  ["IN", ["adu", "middle", "parking", "tod", "fees"]], ["KS", ["adu", "middle", "parking", "tod", "fees"]], ["OK", ["adu", "middle", "parking", "tod", "fees"]]] as const;
const WS = [["PA", ["current", "hb2186", "sb1346", "hb2185", "hb2155", "middle", "tod", "fees"]], ["NH", ["current", "adu", "middle"]]] as const;
const GEOS = ["state", "county:42003", "county:42101", "county:42053", "house:057", "senate:012", "municipality:4200300724"];
export const PAGES: string[] = [
  "/", "/guided/", "/3d-map/", "/compare/", "/chamber/", "/map/", "/states/", "/outputs/", "/scorecard/",
  // D-437: the 3D map intro (its own page, /3d-map/, since D-453) at its national view, a state with each kind of result,
  // the flat map it falls back to without WebGL, and every bill and reform of every state with results through the guided answer
  ...STATES_ANSWER.flatMap(([st, cs]) => cs.map((c) => `/3d-map/?state=${st}&bill=${c}`)),
  "/3d-map/?state=PA&bill=hb2186&level=counties&economy=expansion", "/3d-map/?state=PA&bill=sb1346&level=senate&area=001", "/3d-map/?state=PA&bill=hb2185&economy=downturn",
  "/3d-map/?state=TX", "/3d-map/?state=DC", "/3d-map/?state=PA&bill=hb2186&flat=1", "/3d-map/?state=NH&bill=middle&flat=1",
  // D-453: the guided answer is the home page again, with and without a choice
  ...STATES_ANSWER.flatMap(([st, cs]) => [`/?state=${st}&choice=${cs[0]}`]),
  // D-433: the national map, at its default state, a large state and the smallest area (Washington DC)
  "/national/", "/national/?show=TX", "/national/?show=DC",
  ...STATES_ANSWER.flatMap(([st, cs]) => cs.map((c) => `/guided/?state=${st}&choice=${c}`)),
  // D-436: the guided answer's way into the workspace: a choice the workspace does not carry, and an economy carried over
  "/guided/?state=NH&choice=single_stair", "/guided/?state=PA&choice=hb2186&economy=downturn", "/workspace/?state=PA&geo=state&policy=hb2186&economy=downturn",
  ...STATES_ANSWER.map(([st]) => `/chamber/?state=${st}`), ...STATES_ANSWER.map(([st]) => `/map/?state=${st}`), ...STATES_ANSWER.map(([st]) => `/compare/?state=${st}`),
  ...WS.flatMap(([st, ps]) => ps.map((p) => `/workspace/?state=${st}&policy=${p}`)),
  ...GEOS.map((g) => `/workspace/?state=PA&policy=hb2185&geo=${g}`), ...GEOS.map((g) => `/workspace/?state=PA&policy=hb2186&geo=${g}`),
  "/workspace/?state=NH&policy=middle&geo=county:33011",
  // the state pages and their Public budgets panels (D-416: Indiana, New Hampshire, Oklahoma among them), each
  // at current law and at a benchmark
  ...["PA", "NH", "IN", "KS", "OK"].flatMap((st) => [`/states/?state=${st}`, `/states/?state=${st}&budget=middle`]),
  // D-550 follow-up: the state page of every other working state and DC (app/bundles.config.json states; held_back is not
  // in that list), so a panel that throws for one state's bundle is caught
  ...(JSON.parse(readFileSync(new URL("../app/bundles.config.json", import.meta.url), "utf8")) as { states: { abbr: string }[] }).states
    .map((s) => s.abbr).filter((st) => !["PA", "NH", "IN", "KS", "OK"].includes(st)).map((st) => `/states/?state=${st}`),
  "/workspace/?state=NH&policy=fees", "/workspace/?state=NH&policy=adu&geo=county:33015",
  "/workspace/?state=PA&policy=sb1346&geo=house:012&lv=adu_types:detached,by_right:hearing,relief_odds:0.5",
  "/workspace/?state=PA&policy=hb2185&lv=reach_population:statewide,homes_per_lot:3",
  // lever settings with their own funnel and lenses (D-413, D-414): group A (keeps the official Unlocked and Fits),
  // group B (computed at the run's settings), group C (laid over the funnel's inputs), each at the state, a county and
  // a district
  ...["state", "county:42003", "house:057"].flatMap((g) => [
    `/workspace/?state=PA&policy=hb2186&geo=${g}&lv=owner_occupancy:may_require`,
    `/workspace/?state=PA&policy=sb1346&geo=${g}&lv=adu_types:detached,design_standards:local_review,design_premium:0.05`,
    `/workspace/?state=PA&policy=hb2186&geo=${g}&lv=adu_per_lot:2`,
    `/workspace/?state=PA&policy=hb2185&geo=${g}&lv=max_stories:4`,
    `/workspace/?state=PA&policy=hb2186&geo=${g}&lv=adu_reach:excluded`,
    `/workspace/?state=PA&policy=hb2186&geo=${g}&lv=reach_population:10000`,
    `/workspace/?state=PA&policy=hb2185&geo=${g}&lv=opt_out:floor,opt_out_share:0.5`,
    `/workspace/?state=PA&policy=tod&geo=${g}&lv=tod_frequency:30`,
  ]),
];

const SCAN = String.raw`(async () => {
  document.querySelectorAll('details').forEach((d) => { d.open = true; });
  await new Promise((r) => setTimeout(r, 400));
  const BAN = new RegExp(${JSON.stringify(BANNED_SOURCES.map((p) => `(?:${p})`).join("|"))}, 'gi'); // the Rules Gate's one list (tools/rules/config.yaml)
  const GAP = /(not available|coming later|\binterim\b)/gi, DASH = /[–—]/g, CODE = /\b(?:[DE]-\d{2,4}[a-z]?|R1[0-9])\b/g;
  const PLAN = new RegExp(${JSON.stringify(PLANNING.source)}, 'g'); // D-432: internal planning references, anywhere on the page (sources view included)
  // D-433: every sources view opened too (each panel's "Show sources" button), so its text is checked like the rest
  document.querySelectorAll('[data-sources-toggle]:not([data-sources-toggle="all"])').forEach((b) => { if (b.getAttribute('aria-expanded') === 'false' && !b.disabled) b.click(); });
  await new Promise((r) => setTimeout(r, 300));
  const all = [], attrs = [];
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT); let n;
  while ((n = w.nextNode())) { const p = n.parentElement; if (!p || ['SCRIPT', 'STYLE', 'NOSCRIPT'].includes(p.tagName)) continue; all.push(n.textContent); }
  for (const el of document.querySelectorAll('[title], [aria-label], [alt]')) for (const a of ['title', 'aria-label', 'alt']) { const v = el.getAttribute(a); if (v) attrs.push(v); }
  const A = all.join(' ').replace(/\s+/g, ' '), S = (A + ' ' + attrs.join(' ')).replace(/\s+/g, ' ');
  const hits = (re, t) => { const o = []; let m; re.lastIndex = 0; while ((m = re.exec(t)) && o.length < 5) o.push(t.slice(Math.max(0, m.index - 50), m.index + 50)); return o; };
  const NORUN = /No stored full run for this combination/g; // a lever setting the page could not resolve
  return JSON.stringify({ len: A.length, ban: hits(BAN, A), gap: hits(GAP, A), dash: hits(DASH, A), code: hits(CODE, S), plan: hits(PLAN, A), norun: location.search.includes('lv=') ? hits(NORUN, A) : [],
    overflow: document.documentElement.scrollWidth > document.documentElement.clientWidth + 1 ? document.documentElement.scrollWidth : 0,
    wide: (() => { const W = document.documentElement.clientWidth, o = [];
      const clipped = (el) => { for (let p = el.parentElement; p && p !== document.body; p = p.parentElement) { const x = getComputedStyle(p).overflowX; if (x === 'auto' || x === 'hidden' || x === 'scroll') return true; } return false; };
      for (const el of document.querySelectorAll('body *')) { const r = el.getBoundingClientRect(); if (r.right > W + 1 && r.width > 0 && !clipped(el)) o.push(el.tagName + '.' + String(el.className || '').slice(0, 30) + ' R' + Math.round(r.right)); if (o.length >= 5) break; }
      return o; })() });
})()`;

function chromium(): string {
  const hits = globSync(`${homedir()}/Library/Caches/ms-playwright/chromium-*/chrome-mac*/Chromium.app/Contents/MacOS/Chromium`);
  if (!hits.length) throw new Error("live check: no Chromium build found (the one pipeline/briefs.py prints PDFs with)");
  return hits.sort().at(-1)!;
}

async function main() {
  const port = 9300 + Math.floor(Math.random() * 400);
  const dataDir = `/tmp/f5-live-${port}`;
  const proc = spawn(chromium(), ["--headless=new", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--no-first-run", "--no-default-browser-check", `--remote-debugging-port=${port}`, `--user-data-dir=${dataDir}`, "about:blank"], { stdio: "ignore" });
  try {
    let ver: { webSocketDebuggerUrl?: string } = {};
    for (let i = 0; i < 50 && !ver.webSocketDebuggerUrl; i++) { await new Promise((r) => setTimeout(r, 200)); try { ver = await (await fetch(`http://127.0.0.1:${port}/json/version`)).json(); } catch { /* starting */ } }
    const tgt = await (await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: "PUT" })).json() as { webSocketDebuggerUrl: string };
    const ws = new WebSocket(tgt.webSocketDebuggerUrl);
    await new Promise((r) => ws.addEventListener("open", r));
    let id = 0; const pending = new Map<number, (v: any) => void>(); const errors: string[] = [];
    ws.addEventListener("message", (ev) => { const m = JSON.parse(String(ev.data));
      if (m.id && pending.has(m.id)) { pending.get(m.id)!(m); pending.delete(m.id); }
      if (m.method === "Runtime.exceptionThrown") errors.push(`exception: ${m.params.exceptionDetails?.exception?.description ?? m.params.exceptionDetails?.text}`.slice(0, 300));
      if (m.method === "Runtime.consoleAPICalled" && m.params.type === "error") errors.push(`console: ${m.params.args.map((a: any) => a.value ?? a.description ?? "").join(" ")}`.slice(0, 300));
      if (m.method === "Log.entryAdded" && m.params.entry.level === "error") errors.push(`log: ${m.params.entry.text} ${m.params.entry.url ?? ""}`.slice(0, 300)); });
    const send = (method: string, params: object = {}) => new Promise<any>((r) => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
    await send("Runtime.enable"); await send("Log.enable"); await send("Page.enable");
    const pages = values.only ? PAGES.filter((p) => values.only!.split(",").some((o) => p.includes(o))) : PAGES;
    const rows: object[] = [];
    for (const width of [1280, 375]) {
      await send("Emulation.setDeviceMetricsOverride", { width, height: 900, deviceScaleFactor: 1, mobile: width < 768 });
      for (const p of pages) {
        errors.length = 0;
        await send("Page.navigate", { url: BASE + p });
        await new Promise((r) => setTimeout(r, p.startsWith("/3d-map/") ? 9000 : 4500)); // the 3D map's flight and rising columns
        const r = await send("Runtime.evaluate", { expression: SCAN, awaitPromise: true, returnByValue: true });
        const v = JSON.parse(r.result?.result?.value ?? "{}");
        const row = { page: p, width, ...v, errors: [...errors] };
        rows.push(row);
        const bad = (v.ban?.length || v.gap?.length || v.dash?.length || v.code?.length || v.plan?.length || v.norun?.length || v.overflow || errors.length);
        if (bad) console.log(`${width} ${p}: ${JSON.stringify({ ban: v.ban, gap: v.gap, dash: v.dash, code: v.code, plan: v.plan, norun: v.norun, overflow: v.overflow, wide: v.overflow ? v.wide : undefined, errors })}`.slice(0, 900));
      }
    }
    ws.close();
    const failing = rows.filter((x: any) => x.ban?.length || x.gap?.length || x.dash?.length || x.code?.length || x.plan?.length || x.norun?.length || x.overflow || x.errors?.length || !x.len);
    mkdirSync(dirname(values.out!), { recursive: true });
    writeFileSync(values.out!, JSON.stringify({ decision: "D-411", amended: "D-433", base: BASE, widths: [1280, 375], pages: pages.length, checked: rows.length, failing: failing.length, rows }, null, 1) + "\n");
    console.log(`live check: ${rows.length} page views, ${failing.length} with a finding`);
    if (failing.length) process.exitCode = 1;
  } finally { proc.kill(); }
}
if (existsSync) await main();
