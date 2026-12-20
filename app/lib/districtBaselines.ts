/** The row number is the index in the published panel, never a district number or a rank. */
type Q = [number, number, number];
export type DistrictBaselines = Record<string, Record<"house" | "senate", Record<string, [number, ...Q]>>>;
declare const __GLASSBOX_DISTRICT_BASELINES__: DistrictBaselines | undefined;
const published: DistrictBaselines = typeof __GLASSBOX_DISTRICT_BASELINES__ === "undefined" ? {} : __GLASSBOX_DISTRICT_BASELINES__;

export function districtBaseline(state: string, chamber: string, district: string | null, economy: string,
  table: DistrictBaselines = published): { q: Q; src: string } | null {
  if (economy !== "typical" || (chamber !== "house" && chamber !== "senate") || !district) return null;
  const rows = table[state]?.[chamber];
  if (!rows || !Object.hasOwn(rows, district)) return null;
  const [index, low, middle, high] = rows[district]!;
  return {
    q: [low, middle, high],
    src: `bundles/${state.toLowerCase()}/state_panel.json#/baseline/districts/${chamber}/${index}/five_year`,
  };
}
