/**
 * Map colours for MapLibre, which needs colour values rather than CSS classes: read from the design tokens
 * (tokens.css) at runtime, so the theme layer stays the only source of colour.
 */
function token(name: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

export function mapColors(): { background: string; line: string; selection: string; ramp: string[] } {
  return {
    background: token("--color-map-bg"),
    line: token("--color-map-line"),
    selection: token("--map-selection"),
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
    // the home map (front lane): a light, quiet base and the heat-topo surface's ramp (tokens.css, "Home map tokens")
    mapBg: t("map-bg"), mapLand: t("map-land"), mapVeil: t("map-veil"), mapStateLine: t("map-state-line"), mapCountyLine: t("map-county-line"),
    mapAreaLine: t("map-area-line"), hoverFill: t("hover-fill"), hoverLine: t("hover-line"), shadow: t("heat-shadow"), highlight: t("heat-highlight"), clear: t("heat-clear"),
    heat: [1, 2, 3, 4, 5, 6].map((i) => t(`heat-${i}`)),
  };
}

/** Workspace map shading (tokens.css, "workspace map shading"): five sequential classes, "not available", lines, selection. */
export function choroColors() {
  return {
    ramp: [0, 1, 2, 3, 4].map((i) => token(`--ws-choro-${i}`)), na: token("--ws-choro-na"), line: token("--ws-choro-line"), sel: token("--ws-choro-sel"),
  };
}
