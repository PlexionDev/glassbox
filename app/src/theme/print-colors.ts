/**
 * Colours for the one-page hand-on PDF and PNG (app/lib/onePage.ts). The PDF is drawn without a page stylesheet,
 * so it needs colour values; they live here so the theme layer stays the only source of colour.
 */
export const PRINT_COLORS = {
  muted: "#59636e",
  ink: "#1b1f24",
  status: "#7a4b00",
  figure: "#0b4f9c",
  ground: "#ffffff",
  accent: "#0b5cad",
} as const;
