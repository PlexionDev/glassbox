/**
 * Build-time check (D-157): no app bundle (fixture or demo) may hold a no-inspection state.
 *
 * What: walks every JSON, GeoJSON, CSV/TSV, text and JS file under app/public and fails if a bundle's manifest names a state in
 *       validation/no_inspection.json, or any state/county field (state_fips, state, statefp, fips, geoid,
 *       county_fips, county_geoid) or file/folder name points to one. Runs as a Vite plugin at build start
 *       (app/vite.config.ts), so `npm --prefix app run build` stops; also `node app/scripts/no-inspection-check.ts`.
 * Why:  until the fresh cases are scored, app, document and screenshot work uses other states only (Paul, 2026-10-18).
 */
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import { fileURLToPath } from "node:url";

type MaskedState = { fips: string; abbr: string; name: string };
const FIPS_KEYS = new Set(["state_fips", "statefp", "fips", "geoid", "county_fips", "county_geoid"]);
const NAME_KEYS = new Set(["state", "state_name", "state_abbr"]);

export function loadMaskedStates(ruleFile: string): MaskedState[] {
  return (JSON.parse(readFileSync(ruleFile, "utf8")) as { states: MaskedState[] }).states;
}

function jsonFiles(dir: string): string[] {
  const out: string[] = [];
  for (const name of readdirSync(dir)) {
    const p = join(dir, name);
    if (statSync(p).isDirectory()) out.push(...jsonFiles(p));
    else if (/\.(json|geojson|csv|tsv|txt|js|mjs)$/i.test(name)) out.push(p);
  }
  return out;
}

/** Violations as "file: reason" (never the value of any output field). Empty = the bundles are clean. */
export function checkBundles(publicDir: string, states: MaskedState[]): string[] {
  const bad: string[] = [];
  const fipsHit = (x: unknown) => {
    if (typeof x !== "string" && typeof x !== "number") return false;
    const v = String(x).trim();
    return /^\d{2,}$/.test(v) && states.some((s) => v.startsWith(s.fips) && (v.length === 2 || v.length >= 5));
  };
  const nameHit = (v: unknown) => fipsHit(v) || (typeof v === "string" && states.some((s) => [s.name, s.abbr].includes(v.trim())));
  // Text files (CSV, GeoJSON read as text, JS): a FIPS-like column or key holding a masked state's code.
  const keyRe = new RegExp(`(state_fips|statefp|county_fips|county_geoid|geoid|fips)["']?\\s*[:=,]\\s*["']?(${states.map((s) => s.fips).join("|")})(\\d{3,})?["']?(?![0-9])`, "i");
  for (const file of jsonFiles(publicDir)) {
    const rel = relative(publicDir, file);
    // run_53.json, a folder named 53, or names like state-53 / wa-53
    if (states.some((s) => new RegExp(`(^|[/_-])${s.fips}([/_.-]|$)`).test(rel))) {
      bad.push(`${rel}: file name points to a no-inspection state`);
    }
    const text = readFileSync(file, "utf8");
    if (!/\.(json|geojson)$/i.test(file)) {
      const header = text.split(/\r?\n/, 1)[0] ?? "";
      const cols = header.split(/[,\t]/).map((c) => c.trim().toLowerCase().replace(/^"|"$/g, ""));
      const fipsCols = cols.map((c, i) => (FIPS_KEYS.has(c) || NAME_KEYS.has(c) ? i : -1)).filter((i) => i >= 0);
      const rowHit = /\.(csv|tsv)$/i.test(file) && text.split(/\r?\n/).slice(1).some((line) => {
        const cells = line.split(/[,\t]/).map((c) => c.trim().replace(/^"|"$/g, ""));
        return fipsCols.some((i) => nameHit(cells[i]));
      });
      if (rowHit || keyRe.test(text)) bad.push(`${rel}: a state or county field names a no-inspection state`);
      continue;
    }
    let doc: unknown;
    try { doc = JSON.parse(text); } catch { bad.push(`${rel}: not valid JSON (cannot be checked)`); continue; }
    const seen = new Set<string>();
    const walk = (x: unknown, path: string): void => {
      if (Array.isArray(x)) { x.forEach((v, i) => walk(v, `${path}[${i}]`)); return; }
      if (!x || typeof x !== "object") return;
      for (const [k, v] of Object.entries(x as Record<string, unknown>)) {
        const kl = k.toLowerCase();
        if ((FIPS_KEYS.has(kl) && fipsHit(v)) || (NAME_KEYS.has(kl) && nameHit(v))) {
          const msg = `${rel}: field "${kl}" names a no-inspection state`;
          if (!seen.has(msg)) { seen.add(msg); bad.push(msg); }
        }
        walk(v, `${path}.${k}`);
      }
    };
    walk(doc, "");
  }
  return bad;
}

/** Throws when a bundle holds a no-inspection state (the Vite build stops). */
export function assertNoMaskedBundles(publicDir: string, ruleFile: string): void {
  const bad = checkBundles(publicDir, loadMaskedStates(ruleFile));
  if (bad.length) throw new Error(`No-inspection rule (D-157): app bundles must not include ${loadMaskedStates(ruleFile).map((s) => s.name).join(", ")}:\n  ${bad.join("\n  ")}`);
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  const app = join(fileURLToPath(import.meta.url), "..", "..");
  assertNoMaskedBundles(join(app, "public"), join(app, "..", "validation", "no_inspection.json"));
  console.log("app bundles: no no-inspection state (D-157)");
}
