/**
 * E-136 (D-176) helper: the property-tax reference rate and the pooled-rate summary.
 *
 * What:   `reference` pools every U.S. county's effective property-tax rate exactly as cli/run.ts does
 *         (model/src/localCosts.ts, settings from assumptions/value_gap.yaml) and prints the owner-occupied-weighted mean
 *         over counties (ACS B25003): the value fixed as ptax_reference_rate. `summary` writes
 *         validation/experiments/e136/tax_pool.json: τ², the shrinkage weights' distribution, and Pennsylvania and New
 *         Hampshire county rates (own and pooled). No state outside PA and NH is listed (D-157: aggregates only).
 * Usage:  node cli/e136-taxins.ts reference | summary
 */

import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { asyncBufferFromFile, parquetReadObjects } from "hyparquet";
import { parse as parseYaml } from "yaml";
import { densityClass, poolTaxRates, type AssumptionFile, type TaxRow } from "../model/index.ts";

const DATA = "data/processed";
const read = async <T>(table: string, columns: string[]) => (await parquetReadObjects({ file: await asyncBufferFromFile(`${DATA}/${table}.parquet`), columns })) as unknown as T[];

async function main(): Promise<void> {
  const cmd = process.argv[2];
  const vg = parseYaml(readFileSync("assumptions/value_gap.yaml", "utf8")) as AssumptionFile;
  const el = parseYaml(readFileSync("assumptions/eligibility.yaml", "utf8")) as AssumptionFile;
  const p = (f: AssumptionFile, id: string) => f.parameters.find((q) => q.id === id)!.value;
  type Row = { geoid: string; housing_units: number | null; owner_occupied: number | null; median_real_estate_taxes_usd: number | null; median_real_estate_taxes_usd_moe: number | null; median_value_usd: number | null; median_value_usd_moe: number | null };
  const acs = (await read<Row>("acs5_housing", ["geoid", "housing_units", "owner_occupied", "median_real_estate_taxes_usd", "median_real_estate_taxes_usd_moe", "median_value_usd", "median_value_usd_moe"]))
    .filter((r) => r.geoid.length === 5 && r.geoid !== "00000" && !r.geoid.startsWith("72"));
  const land = new Map((await read<{ geoid: string; land_sqmi: number }>("county_land_area", ["geoid", "land_sqmi"])).map((r) => [r.geoid, r.land_sqmi]));
  const settings = { suburbanFrom: p(el, "density_suburban_from"), urbanFrom: p(el, "density_urban_from") };
  const rows: TaxRow[] = acs.map((r) => { const l = land.get(r.geoid) ?? 0; return { geoid: r.geoid, cls: densityClass(l > 0 ? (r.housing_units ?? 0) / l : 0, settings),
    taxes: r.median_real_estate_taxes_usd, taxesMoe: r.median_real_estate_taxes_usd_moe, value: r.median_value_usd, valueMoe: r.median_value_usd_moe }; });
  const pool = poolTaxRates(rows, { k0: p(vg, "ptax_pool_k0"), tau2Floor: p(vg, "ptax_tau2_floor"), topCode: p(vg, "ptax_top_code") });
  let sw = 0, s = 0;
  for (const r of acs) { const w = r.owner_occupied ?? 0, t = pool.rates.get(r.geoid); if (t && w > 0) { sw += w; s += w * t.rate; } }
  const reference = s / sw;
  if (cmd === "reference") {
    console.log(JSON.stringify({ reference_rate: Number(reference.toFixed(5)), counties: pool.counties, tau2: Number(pool.tau2.toFixed(5)) }));
    return;
  }
  if (cmd !== "summary") throw new Error("usage: node cli/e136-taxins.ts reference | summary");
  const ws = [...pool.rates.values()].filter((t) => t.own != null).map((t) => t.weight).sort((a, b) => a - b);
  const q = (x: number) => Number(ws[Math.floor(x * (ws.length - 1))]!.toFixed(3));
  const show = (fips: string) => Object.fromEntries([...pool.rates].filter(([g]) => g.startsWith(fips)).sort().map(([g, t]) =>
    [g, { own: t.own == null ? null : Number(t.own.toFixed(5)), pooled: Number(t.rate.toFixed(5)), prior: Number(t.prior.toFixed(5)), weight: Number(t.weight.toFixed(3)), top_coded: t.topCoded }]));
  const out = {
    description: "E-136 pooled county effective property-tax rates (ACS 2020-2024 B25103 ÷ B25077; model/src/localCosts.ts). PA and NH listed; other states as aggregates only (D-157).",
    reference_rate_owner_weighted: Number(reference.toFixed(5)), reference_rate_in_assumptions: p(vg, "ptax_reference_rate"),
    tau2: Number(pool.tau2.toFixed(5)), counties: pool.counties,
    top_coded_counties: [...pool.rates.values()].filter((t) => t.topCoded).length, counties_without_own_rate: [...pool.rates.values()].filter((t) => t.own == null).length,
    weight_on_own_quantiles: { p05: q(0.05), p25: q(0.25), p50: q(0.5), p75: q(0.75), p95: q(0.95) },
    counties_weight_below_0_5: ws.filter((w) => w < 0.5).length,
    pennsylvania: show("42"), new_hampshire: show("33"),
  };
  mkdirSync("validation/experiments/e136", { recursive: true });
  writeFileSync("validation/experiments/e136/tax_pool.json", JSON.stringify(out, null, 1) + "\n");
  console.log(JSON.stringify({ ...out, pennsylvania: undefined, new_hampshire: undefined }, null, 1));
}

main().catch((e: unknown) => { console.error(e instanceof Error ? e.message : e); process.exit(1); });
