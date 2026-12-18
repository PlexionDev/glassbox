/**
 * ADU uptake hold-out guard (D-051, D-057, D-082).
 *
 * What:   The California ADU rows a fit may use. A row is refused when its county is one of the 21 D-051 hold-out
 *         counties (any year) or when it belongs to the ADU final test set (those counties in 2020–2023 and every
 *         county in 2024–2025; validation/locked_test_set.json, adu_uptake_final_test). Every TypeScript reader of
 *         the ca_adu_county_year table passes its calibration rows through `assertAduTuningRows`.
 * Why:    The California 2017 retrocast work read the hold-out counties' 2018–2019 rows; the final ADU test is
 *         redefined as county-years nothing has read (D-082), and this check keeps them unread by tuning code.
 */

import { existsSync, readFileSync } from "node:fs";

/**
 * D-536, D-558: the one input of a normal run that is in the repository but not the archive, behind one named input. The
 * ADU uptake hold-out list (the California counties and county-years kept out of every ADU fit: `locked.adu_uptake` and
 * `adu_uptake_final_test`) lives in the locked test set, sealed while the model was built and tested and published with
 * the repository at submission (D-558). A run reads it from GLASSBOX_ADU_HOLDOUT_FILE when that is set, else from its place
 * in the repository. Every other input of a published run is in the replication archive (docs/REPLICATION.md, "The ADU
 * hold-out list: published with the repository").
 */
export const ADU_HOLDOUT_ENV = "GLASSBOX_ADU_HOLDOUT_FILE";
export const ADU_HOLDOUT_DEFAULT = "validation/locked_test_set.json";
export function aduHoldoutFile(): string {
  const path = process.env[ADU_HOLDOUT_ENV] || ADU_HOLDOUT_DEFAULT;
  if (!existsSync(path)) {
    throw new Error(`the ADU uptake hold-out list is missing (${path}; set ${ADU_HOLDOUT_ENV} to its path). It names the California counties `
      + "kept out of every ADU fit; it is in the repository, not the replication archive (docs/REPLICATION.md, \"The ADU hold-out list: published with the repository\").");
  }
  return path;
}
/** The hold-out counties of the D-051 ADU uptake test (`locked.adu_uptake`), read from the named input only. */
export function loadAduUptakeHoldout(path = aduHoldoutFile()): string[] {
  return (JSON.parse(readFileSync(path, "utf8")) as { locked: Record<string, string[]> }).locked.adu_uptake ?? [];
}

export type AduLock = { counties: string[]; years: number[]; allCountiesYears: number[] };

export function loadAduLock(path = aduHoldoutFile()): AduLock {
  const doc = JSON.parse(readFileSync(path, "utf8")) as {
    locked: Record<string, string[]>;
    adu_uptake_final_test?: { counties: string[]; years: number[]; all_counties_years: number[] };
  };
  const t = doc.adu_uptake_final_test;
  if (!t) throw new Error(`${path}: no adu_uptake_final_test entry (D-082)`);
  return { counties: [...new Set([...(doc.locked.adu_uptake ?? []), ...t.counties])], years: t.years, allCountiesYears: t.all_counties_years };
}

/** Throws if any row is a hold-out county (any year) or a final-test county-year; returns the rows unchanged. */
export function assertAduTuningRows<T extends { county_name: string; year: number | string }>(rows: T[], where: string, lock: AduLock = loadAduLock()): T[] {
  const held = new Set(lock.counties);
  const bad = rows
    .map((r) => ({ c: String(r.county_name).replace(/ County$/, ""), y: Number(r.year) }))
    .filter(({ c, y }) => held.has(c) || lock.allCountiesYears.includes(y))
    .map(({ c, y }) => `${c} ${y}`);
  if (bad.length) throw new Error(`${where}: locked ADU county-years reached a fit (D-051, D-082): ${[...new Set(bad)].slice(0, 5).join(", ")}`);
  return rows;
}

/** D-229: the ADU final test set itself (D-082): the 21 hold-out counties in `years` and every county in
 *  `allCountiesYears`; the retired 2018–2019 rows and every tuning row are outside it. */
export type AduFinalTest = { counties: string[]; years: number[]; allCountiesYears: number[] };

export function loadAduFinalTest(path = "validation/locked_test_set.json"): AduFinalTest {
  const t = (JSON.parse(readFileSync(path, "utf8")) as { adu_uptake_final_test?: { counties: string[]; years: number[]; all_counties_years: number[] } }).adu_uptake_final_test;
  if (!t) throw new Error(`${path}: no adu_uptake_final_test entry (D-082)`);
  return { counties: t.counties, years: t.years, allCountiesYears: t.all_counties_years };
}

export function inAduFinalTest(county: string, year: number, t: AduFinalTest): boolean {
  const c = String(county).replace(/ County$/, "");
  return t.allCountiesYears.includes(year) || (t.counties.includes(c) && t.years.includes(year));
}

/** The rows of the final test set, for the one-time score only (cli/calibrate-sigma.ts --final-test, after the freeze tag). */
export function aduFinalTestRows<T extends { county_name: string; year: number | string }>(rows: T[], t: AduFinalTest = loadAduFinalTest()): T[] {
  return rows.filter((r) => inAduFinalTest(r.county_name, Number(r.year), t));
}
