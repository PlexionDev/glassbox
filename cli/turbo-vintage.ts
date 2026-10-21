/**
 * P1 fix 6 (D-245): vintage labels for every origin the developer-choice layer was run at (label only).
 *
 * What:   For each T3 (E-174) and T3b (E-178) back-test origin and each tuning retrocast arm, the label from
 *         turbo/src/vintage.ts: "strict" if every dated layer input (turbo/assumptions/layer_input_vintages.json) was
 *         published by the origin's information date, else "revised-history diagnostic", with the late inputs listed.
 *         The registered verdicts of E-174 and E-178 are unchanged; this file adds a label only.
 * Reads:  validation/turbo/t3_prereg.json and t3b_prereg.json (origins), data/asof/<case>/asof_manifest.json when present
 *         (as-of dates; the registered as-of dates below are used otherwise), the vintage file. No outcome is read.
 * Output: validation/turbo/layer_vintage_labels.json.  Usage: node cli/turbo-vintage.ts
 */

import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { layerVintage, originInfoDate } from "../turbo/src/vintage.ts";
import { layerInputs } from "../turbo/src/t1-inputs.ts";

const inputs = layerInputs();
const origins = (f: string) => (JSON.parse(readFileSync(f, "utf8")) as { national: { origins: number[] } }).national.origins;
// Retrocast arms of T3 and T3b (cli/turbo-t3b.ts RETRO): case and registered as-of date (asof_manifest.json as_of_date).
const ARMS: Record<string, string> = { portland_rip_2020: "2020-08-11", mpls_2040_2019: "2019-11-07", austin_home_2023: "2023-12-06", ca_adu_2017: "2016-12-31" };
const asOf = (c: string) => { const f = `data/asof/${c}/asof_manifest.json`; return existsSync(f) ? (JSON.parse(readFileSync(f, "utf8")) as { as_of_date: string }).as_of_date : ARMS[c]!; };
const backTest = (f: string) => origins(f).map((o) => ({ origin: o, information_date: originInfoDate(o), ...layerVintage(originInfoDate(o), inputs) }));
const arms = Object.keys(ARMS).map((c) => ({ case: c, as_of: asOf(c), ...layerVintage(asOf(c), inputs) }));
const out = {
  decision: "D-245", fix: "P1 fix 6 (docs/P1-TRACE-AUDIT.md item 5)",
  rule: "strict only if every dated layer input was published by the information date ((o + 1)-06-30 for a back-test origin; the as-of date for a retrocast arm); otherwise 'revised-history diagnostic'",
  inputs: inputs.map((x) => ({ id: x.id, published: x.published })),
  experiments: {
    "E-174": { label_note: "Label only: every origin and retrocast arm used inputs published after its information date, so T3's results are a revised-history diagnostic. The registered verdict (not adopted) is unchanged.", origins: backTest("validation/turbo/t3_prereg.json"), retrocast_arms: arms },
    "E-178": { label_note: "Label only: every origin and retrocast arm used inputs published after its information date, so T3b's results are a revised-history diagnostic. The registered verdict (not adopted; layer shelved) is unchanged.", origins: backTest("validation/turbo/t3b_prereg.json"), retrocast_arms: arms },
  },
};
for (const e of Object.values(out.experiments)) if (![...e.origins, ...e.retrocast_arms].every((x) => x.label === "revised-history diagnostic")) e.label_note = e.label_note.replace("every origin and retrocast arm", "some origins or arms");
writeFileSync("validation/turbo/layer_vintage_labels.json", JSON.stringify(out, null, 1) + "\n");
console.log(`layer vintage labels: ${Object.entries(out.experiments).map(([k, e]) => `${k} ${[...e.origins, ...e.retrocast_arms].filter((x) => x.label !== "strict").length}/${e.origins.length + e.retrocast_arms.length} revised-history`).join("; ")}`);
