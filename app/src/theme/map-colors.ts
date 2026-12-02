/**
 * Map colours for MapLibre, which needs colour values rather than CSS classes: read from the design tokens
 * (tokens.css) at runtime, so the theme layer stays the only source of colour.
 */
function token(name: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

export function mapColors(): { background: string; line: string; ramp: string[] } {
  return {
    background: token("--color-map-bg"),
    line: token("--color-map-line"),
    ramp: [0, 1, 2, 3, 4].map((i) => token(`--map-ramp-${i}`)),
  };
}

/** Front door map colours (tokens.css, "Front door tokens"). */
export function heroMapColors() {
  const t = (n: string) => token(`--hero-${n}`);
  return {
    water: t("water"), land: t("land"), landDim: t("land-dim"), landFocus: t("land-focus"), stateLine: t("state-line"),
    countyLine: t("county-line"), insetFrame: t("inset-frame"), veil: t("veil"), tint: t("tint"), notReached: t("not-reached"), focus: t("cobalt"),
    accessory: t("col-accessory"), middle: t("col-middle"), baseline: t("col-baseline"), light: t("col-light"), terrainDim: t("terrain-dim"),
  };
}

/** Workspace map shading (tokens.css, "workspace map shading"): five sequential classes, "not available", lines, selection. */
export function choroColors() {
  return {
    ramp: [0, 1, 2, 3, 4].map((i) => token(`--ws-choro-${i}`)), na: token("--ws-choro-na"), line: token("--ws-choro-line"), sel: token("--ws-choro-sel"),
  };
}
