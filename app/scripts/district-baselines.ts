/** Embed only the published five-year current-law rows. No client request or additional data file. */
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import type { DistrictBaselines } from "../lib/districtBaselines.ts";
import type { StatePanelFile } from "../lib/statePanel.ts";

export function districtBaselines(bundles: string): DistrictBaselines {
  const table: DistrictBaselines = {};
  const index = join(bundles, "index.json");
  if (!existsSync(index)) return table;
  const { states } = JSON.parse(readFileSync(index, "utf8")) as {
    states: { abbr: string; folder: string; districts: boolean }[];
  };
  for (const { abbr, folder, districts } of states) {
    // Pennsylvania uses its own workspace file. DC has no state legislative districts.
    if (!districts || abbr === "PA" || abbr === "MT" || abbr === "DC") continue;
    if (!/^[A-Z]{2}$/.test(abbr) || folder !== abbr.toLowerCase() || table[abbr]) throw new Error("Invalid district panel entry");
    const file = join(bundles, folder, "state_panel.json");
    if (!existsSync(file)) continue; // A minimal checkout need not include every panel.
    const panel = JSON.parse(readFileSync(file, "utf8")) as StatePanelFile;
    const b = panel.baseline;
    if (panel.abbr !== abbr || JSON.stringify(b?.years) !== "[2027,2028,2029,2030,2031]") {
      throw new Error(`${abbr} district baseline: wrong state or years`);
    }
    const chambers: DistrictBaselines[string] = { house: {}, senate: {} };
    for (const chamber of ["house", "senate"] as const) {
      const rows = b.districts[chamber];
      const out = chambers[chamber];
      if (!Array.isArray(rows)) throw new Error(`${abbr} district baseline: missing ${chamber} rows`);
      rows.forEach(({ district, five_year }, i) => {
        const q = five_year?.q;
        if (typeof district !== "string" || !/^[A-Z0-9][A-Z0-9-][A-Z0-9]$/.test(district) || Object.hasOwn(out, district)
          || five_year?.run !== "current" || !Array.isArray(q) || q.length !== 3
          || !q.every(n => Number.isSafeInteger(n) && n >= 0) || q[0] > q[1] || q[1] > q[2]) {
          throw new Error(`${abbr} district baseline: invalid ${chamber} row ${i}`);
        }
        out[district] = [i, ...q];
      });
    }
    table[abbr] = chambers;
  }
  return table;
}
