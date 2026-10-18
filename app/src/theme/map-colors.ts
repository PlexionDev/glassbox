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
