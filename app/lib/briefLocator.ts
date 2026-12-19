/**
 * Draw a small locator in page coordinates from the map's actual state boundary and
 * selected label point. Skip absent/inset geometry. No guessed district centroids.
 */
export interface Outline { type: string; coordinates: unknown }
export interface Marker { lon: number; lat: number }
type Point = [number, number];
export interface Locator { rings: Point[][]; dot?: Point }

export function locator(outline: Outline, marker: Marker | undefined, x: number, y: number, w: number, h: number): Locator | null {
  const coords = outline.coordinates;
  if (!Array.isArray(coords)) return null;
  const rings = outline.type === "Polygon" ? coords : outline.type === "MultiPolygon" ? coords.flat() : [];
  if (!rings.length) return null;
  let left = Infinity, right = -Infinity, bottom = Infinity, top = -Infinity;
  for (const ring of rings) {
    if (!Array.isArray(ring) || ring.length < 3) return null;
    for (const point of ring) {
      if (!Array.isArray(point) || !Number.isFinite(point[0]) || !Number.isFinite(point[1])) return null;
      left = Math.min(left, point[0]); right = Math.max(right, point[0]);
      bottom = Math.min(bottom, point[1]); top = Math.max(top, point[1]);
    }
  }
  if (!(left < right && bottom < top) || right - left > 180) return null;
  if (marker && !(marker.lon >= left && marker.lon <= right && marker.lat >= bottom && marker.lat <= top)) return null;
  const midX = (left + right) / 2, midY = (bottom + top) / 2;
  const ratio = Math.cos(midY * Math.PI / 180);
  const scale = Math.min(w / ((right - left) * ratio), h / (top - bottom));
  const project = (lon: number, lat: number): Point =>
    [x + w / 2 + (lon - midX) * scale * ratio, y + h / 2 - (lat - midY) * scale];
  return {
    rings: (rings as Point[][]).map(r => r.map(([lon, lat]) => project(lon, lat))),
    dot: marker ? project(marker.lon, marker.lat) : undefined,
  };
}
