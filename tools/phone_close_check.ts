/**
 * Phone close check (judging panel, round 7, house member: the rehearsal passed the hearing brief button on its top edge,
 * with 4 px of it on screen). On a 390 by 664 phone, the front page with each Pennsylvania bill chosen must show the
 * "Hearing brief (PDF)" button whole on the first screen: its BOTTOM edge at or above the window's bottom, its top at or
 * below the window's top. Each bill is opened two ways: by a shared link (/?state=PA&bill=<id>) and by choosing it in the
 * Bill or reform list after opening Pennsylvania, each measured once the page has settled.
 *
 * Usage:  node tools/phone_close_check.ts --base http://localhost:<port> [--out outputs/phone_close_check.json]
 *         Exits 1 when any view fails. Local addresses only; the browser is the Chromium build f5_live_check uses.
 */
import { spawn } from "node:child_process";
import { globSync, mkdirSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { dirname } from "node:path";
import { parseArgs } from "node:util";

const { values } = parseArgs({ options: { base: { type: "string", default: "http://localhost:5181" }, out: { type: "string", default: "outputs/phone_close_check.json" } } });
const BASE = values.base!;
if (!/^http:\/\/(localhost|127\.0\.0\.1)(:\d+)?$/.test(BASE)) throw new Error(`phone close check: --base must be a local address (got ${BASE})`);
export const PHONE = { width: 390, height: 664 } as const;
export const BILLS = ["hb2186", "sb1346", "hb2185", "hb2155"] as const;
export const BRIEF = "Hearing brief (PDF)";

/** The measurement, in the page: the button's edges against the window, and whether it is whole on screen. */
export const MEASURE = String.raw`(() => {
  const b = [...document.querySelectorAll('button')].find((x) => x.textContent.trim() === ${JSON.stringify(BRIEF)});
  if (!b) return JSON.stringify({ found: false });
  const r = b.getBoundingClientRect();
  return JSON.stringify({ found: true, top: Math.round(r.top), bottom: Math.round(r.bottom), height: innerHeight, scrollY: Math.round(scrollY), whole: r.top >= 0 && r.bottom <= innerHeight });
})()`;
const CHOOSE = (id: string) => String.raw`(() => {
  const s = document.querySelector('.hero-field-bill select');
  if (!s) return 'no bill list';
  Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value').set.call(s, ${JSON.stringify(id)});
  s.dispatchEvent(new Event('change', { bubbles: true }));
  return 'chosen';
})()`;

function chromium(): string {
  const hits = globSync(`${homedir()}/Library/Caches/ms-playwright/chromium-*/chrome-mac*/Chromium.app/Contents/MacOS/Chromium`);
  if (!hits.length) throw new Error("phone close check: no Chromium build found (the one pipeline/briefs.py prints PDFs with)");
  return hits.sort().at(-1)!;
}
const wait = (ms: number) => new Promise((r) => setTimeout(r, ms));

async function main() {
  const port = 9300 + Math.floor(Math.random() * 400);
  const proc = spawn(chromium(), ["--headless=new", "--no-first-run", "--no-default-browser-check", `--remote-debugging-port=${port}`, `--user-data-dir=/tmp/phone-close-${port}`, "about:blank"], { stdio: "ignore" });
  try {
    let up = false;
    for (let i = 0; i < 50 && !up; i++) { await wait(200); try { await fetch(`http://127.0.0.1:${port}/json/version`); up = true; } catch { /* starting */ } }
    const tgt = await (await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: "PUT" })).json() as { webSocketDebuggerUrl: string };
    const ws = new WebSocket(tgt.webSocketDebuggerUrl);
    await new Promise((r) => ws.addEventListener("open", r));
    let id = 0; const pending = new Map<number, (v: any) => void>();
    ws.addEventListener("message", (ev) => { const m = JSON.parse(String(ev.data)); if (m.id && pending.has(m.id)) { pending.get(m.id)!(m); pending.delete(m.id); } });
    const send = (method: string, params: object = {}) => new Promise<any>((r) => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
    const evalJs = async (expression: string) => (await send("Runtime.evaluate", { expression, returnByValue: true })).result?.result?.value as string;
    await send("Runtime.enable"); await send("Page.enable");
    await send("Emulation.setDeviceMetricsOverride", { ...PHONE, deviceScaleFactor: 1, mobile: true });
    const rows: { bill: string; way: string; found: boolean; top?: number; bottom?: number; height?: number; whole?: boolean }[] = [];
    for (const bill of BILLS) {
      await send("Page.navigate", { url: `${BASE}/?state=PA&bill=${bill}` });
      await wait(6000);
      rows.push({ bill, way: "shared link", ...JSON.parse(await evalJs(MEASURE)) });
      await send("Page.navigate", { url: `${BASE}/?state=PA` });
      await wait(6000);
      await evalJs(CHOOSE(bill));
      await wait(3000);
      rows.push({ bill, way: "chosen in the list", ...JSON.parse(await evalJs(MEASURE)) });
    }
    ws.close();
    for (const r of rows) console.log(`${r.whole ? "PASS" : "FAIL"} ${r.bill} (${r.way}): ${r.found ? `top ${r.top}, bottom ${r.bottom} of ${r.height}` : "no hearing brief button"}`);
    const failing = rows.filter((r) => !r.whole);
    mkdirSync(dirname(values.out!), { recursive: true });
    writeFileSync(values.out!, JSON.stringify({ base: BASE, viewport: PHONE, rule: "the button's bottom edge at or above the window's bottom, its top at or below the window's top", rows, failing: failing.length }, null, 1) + "\n");
    if (failing.length) process.exitCode = 1;
  } finally { proc.kill(); }
}
if (import.meta.main) await main();
