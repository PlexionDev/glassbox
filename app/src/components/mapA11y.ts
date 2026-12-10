/**
 * a11y lane (docs/ACCESSIBILITY-CHECK.md): the MapLibre canvas is focusable (arrow keys pan, plus and minus zoom), so it carries its own
 * name and the keys; the map's container is a labelled group (a focusable canvas inside role="img" is hidden from
 * screen readers). Every map's figures are also in a table or list on its page, named in the container's label.
 */
import type { Map as MlMap } from "maplibre-gl";

export const MAP_KEYS = "Map view: arrow keys pan, plus and minus zoom. The same figures are listed in text on this page.";

export function labelCanvas(m: MlMap): void {
  const c = m.getCanvas();
  c.setAttribute("aria-label", MAP_KEYS);
  c.setAttribute("role", "region");
  c.setAttribute("aria-roledescription", "map");
}
