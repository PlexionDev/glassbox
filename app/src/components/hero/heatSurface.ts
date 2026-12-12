/**
 * The 3D map's heat-topo surface (front lane, D-4xx): one smooth relief whose height and colour both show the middle
 * estimate per square mile, smoothed between areas, in place of one column per area (Paul, 2026-12-10: "not so much a
 * single tower that looks like its creating exact estimates").
 *
 * How: each area's middle estimate (p50, read from the committed outputs as before) is divided by its land area and
 * painted into a grid over the region in Web Mercator (an exact scanline fill, one area id per cell). The grid is blurred
 * with a normalized convolution (the blur of value times inside, divided by the blur of inside), so the surface stays
 * inside the state and its edge is not pulled down by the empty land around it. The result is served to MapLibre as
 * Terrarium elevation tiles through a local protocol (maplibregl.addProtocol, nothing fetched), drawn as terrain with a
 * colour relief and a hillshade. Every figure on screen still comes from the reading panel; nothing here is shown as a
 * number.
 */

type Ring = number[][];
type Geom = { type: string; coordinates: any }; // eslint-disable-line @typescript-eslint/no-explicit-any

/** The tallest point of the surface in metres before terrain exaggeration (Terrarium holds up to 32,767 m). */
export const HEAT_MAX_M = 30_000;
/** The protocol the surface's tiles are served on (local only; no request leaves the page). */
export const HEAT_PROTOCOL = "glassbox-heat";

/** Web Mercator in 0..1 (x east, y south). */
const mx = (lon: number) => (lon + 180) / 360;
const my = (lat: number) => {
  const s = Math.sin((Math.max(-85, Math.min(85, lat)) * Math.PI) / 180);
  return 0.5 - Math.log((1 + s) / (1 - s)) / (4 * Math.PI);
};

function polys(g: Geom): Ring[][] {
  return (g.type === "Polygon" ? [g.coordinates] : g.type === "MultiPolygon" ? g.coordinates : []) as Ring[][];
}

/** A grid over a region with one area index per cell (-1 outside every area), and the smoothing that goes with it. */
export interface HeatGrid {
  w: number; h: number; x0: number; y0: number; x1: number; y1: number;
  ids: Int32Array; n: number; radius: number;
  /** blur(inside) and the soft edge, shared by every set of values on this grid */
  inside: Float32Array; edge: Float32Array;
}

/** Builds the grid for a set of area shapes (Census boundaries). `size` is the grid's longer side in cells. */
export function heatGrid(shapes: Geom[], size = 720, smooth = 0.5): HeatGrid {
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  const proj: number[][][][] = shapes.map((g) => polys(g).map((p) => p.map((r) => {
    const out: number[] = [];
    for (const [lon, lat] of r) { const x = mx(lon!), y = my(lat!); out.push(x, y); x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y); }
    return out;
  })));
  // margin so the soft edge has room
  const span = Math.max(x1 - x0, y1 - y0) || 1e-6;
  const m = span * 0.04;
  x0 -= m; y0 -= m; x1 += m; y1 += m;
  const k = size / Math.max(x1 - x0, y1 - y0);
  const w = Math.max(8, Math.round((x1 - x0) * k)), h = Math.max(8, Math.round((y1 - y0) * k));
  const ids = new Int32Array(w * h).fill(-1);
  // scanline fill (even-odd over every ring of the area, so holes stay holes)
  const xs: number[] = [];
  proj.forEach((area, id) => {
    for (const poly of area) {
      let py0 = Infinity, py1 = -Infinity;
      for (const r of poly) for (let i = 1; i < r.length; i += 2) { py0 = Math.min(py0, r[i]!); py1 = Math.max(py1, r[i]!); }
      const r0 = Math.max(0, Math.floor((py0 - y0) * k - 0.5)), r1 = Math.min(h - 1, Math.ceil((py1 - y0) * k - 0.5));
      for (let row = r0; row <= r1; row++) {
        const yy = y0 + (row + 0.5) / k;
        xs.length = 0;
        for (const r of poly) {
          for (let i = 0; i + 3 < r.length; i += 2) {
            const ax = r[i]!, ay = r[i + 1]!, bx = r[i + 2]!, by = r[i + 3]!;
            if ((ay <= yy) !== (by <= yy)) xs.push(ax + ((yy - ay) / (by - ay)) * (bx - ax));
          }
        }
        xs.sort((a, b) => a - b);
        for (let i = 0; i + 1 < xs.length; i += 2) {
          const c0 = Math.max(0, Math.ceil((xs[i]! - x0) * k - 0.5)), c1 = Math.min(w - 1, Math.floor((xs[i + 1]! - x0) * k - 0.5));
          for (let c = c0; c <= c1; c++) ids[row * w + c] = id;
        }
      }
    }
  });
  let cells = 0;
  const inside = new Float32Array(w * h);
  for (let i = 0; i < ids.length; i++) if (ids[i]! >= 0) { inside[i] = 1; cells++; }
  // smoothing radius: a share of a typical area's width, so neighbouring areas blend but a large area keeps its shape
  const radius = Math.max(1.5, smooth * Math.sqrt(cells / Math.max(1, shapes.length)));
  const edge = blur(inside, w, h, Math.max(1, radius * 0.4));
  for (let i = 0; i < edge.length; i++) { const t = Math.min(1, edge[i]! * 2 * inside[i]!); edge[i] = t * t * (3 - 2 * t); }
  return { w, h, x0, y0, x1, y1, ids, n: shapes.length, radius, inside: blur(inside, w, h, radius), edge };
}

/** Three box passes (close to a Gaussian of the given radius), separable, on a copy. */
function blur(src: Float32Array, w: number, h: number, sigma: number): Float32Array {
  const r = Math.max(1, Math.round(sigma * 0.85));
  let a = Float32Array.from(src), b = new Float32Array(src.length);
  for (let pass = 0; pass < 3; pass++) {
    boxH(a, b, w, h, r);
    boxV(b, a, w, h, r);
  }
  return a;
}
function boxH(s: Float32Array, d: Float32Array, w: number, h: number, r: number) {
  const n = 2 * r + 1;
  for (let y = 0; y < h; y++) {
    const o = y * w;
    let acc = 0;
    for (let x = -r; x <= r; x++) acc += x >= 0 && x < w ? s[o + x]! : 0;
    for (let x = 0; x < w; x++) {
      d[o + x] = acc / n;
      const add = x + r + 1, rem = x - r;
      acc += (add < w ? s[o + add]! : 0) - (rem >= 0 ? s[o + rem]! : 0);
    }
  }
}
function boxV(s: Float32Array, d: Float32Array, w: number, h: number, r: number) {
  const n = 2 * r + 1;
  for (let x = 0; x < w; x++) {
    let acc = 0;
    for (let y = -r; y <= r; y++) acc += y >= 0 && y < h ? s[y * w + x]! : 0;
    for (let y = 0; y < h; y++) {
      d[y * w + x] = acc / n;
      const add = y + r + 1, rem = y - r;
      acc += (add < h ? s[add * w + x]! : 0) - (rem >= 0 ? s[rem * w + x]! : 0);
    }
  }
}

/** The smoothed density for one set of area values (per area index; any unit), before scaling. */
export function heatField(g: HeatGrid, values: ArrayLike<number>): Float32Array {
  const v = new Float32Array(g.w * g.h);
  for (let i = 0; i < v.length; i++) { const id = g.ids[i]!; if (id >= 0) v[i] = Math.max(0, values[id] ?? 0); }
  const a = blur(v, g.w, g.h, g.radius);
  for (let i = 0; i < a.length; i++) a[i] = g.inside[i]! > 1e-4 ? (a[i]! / g.inside[i]!) * g.edge[i]! : 0;
  return a;
}
export function fieldMax(f: Float32Array): number {
  let m = 0;
  for (let i = 0; i < f.length; i++) if (f[i]! > m) m = f[i]!;
  return m;
}

/** A surface ready to serve: heights 0..1 (square root of the share of the scale, so small figures still show). */
export interface HeatSurface { g: HeatGrid; h01: Float32Array }
export function heatSurface(g: HeatGrid, field: Float32Array, scaleMax: number): HeatSurface {
  const h01 = new Float32Array(field.length);
  const s = scaleMax > 0 ? 1 / scaleMax : 0;
  for (let i = 0; i < field.length; i++) h01[i] = Math.sqrt(Math.min(1, field[i]! * s));
  return { g, h01 };
}

// ---------------------------------------------------------------- tiles

const surfaces = new Map<string, HeatSurface>();
/** The flat tile's pixels (a fresh bitmap is made each time: MapLibre hands each bitmap to its worker, which detaches it). */
let flatTile: ImageData | null = null;
const TILE = 256;

/** Registers a surface under a key; tiles are then served at glassbox-heat://<key>/{z}/{x}/{y}. */
export function putSurface(key: string, s: HeatSurface) {
  surfaces.set(key, s);
  // keep the few most recent (each is a grid of floats, about 2 MB)
  while (surfaces.size > 6) surfaces.delete(surfaces.keys().next().value!);
}
export const tileUrl = (key: string) => `${HEAT_PROTOCOL}://${key}/{z}/{x}/{y}`;

function encode(px: Uint8ClampedArray, o: number, metres: number) {
  const v = metres + 32768;
  px[o] = Math.floor(v / 256); px[o + 1] = Math.floor(v % 256); px[o + 2] = Math.floor((v - Math.floor(v)) * 256); px[o + 3] = 255;
}
function bitmap(data: ImageData): Promise<ImageBitmap> {
  return createImageBitmap(data, { premultiplyAlpha: "none", colorSpaceConversion: "none" });
}

/** One Terrarium tile of the surface (bilinear between grid cells). */
export function heatTile(key: string, z: number, x: number, y: number): Promise<ImageBitmap> {
  const s = surfaces.get(key);
  const n = 2 ** z;
  const tx0 = x / n, tx1 = (x + 1) / n, ty0 = y / n, ty1 = (y + 1) / n;
  if (!s || tx1 < s.g.x0 || tx0 > s.g.x1 || ty1 < s.g.y0 || ty0 > s.g.y1) {
    if (!flatTile) { flatTile = new ImageData(TILE, TILE); for (let o = 0; o < flatTile.data.length; o += 4) encode(flatTile.data, o, 0); }
    return bitmap(flatTile);
  }
  const { g, h01 } = s;
  const d = new ImageData(TILE, TILE);
  const kx = g.w / (g.x1 - g.x0), ky = g.h / (g.y1 - g.y0);
  for (let j = 0; j < TILE; j++) {
    const fy = ((y + (j + 0.5) / TILE) / n - g.y0) * ky - 0.5;
    const r0 = Math.floor(fy), ty = fy - r0;
    for (let i = 0; i < TILE; i++) {
      const fx = ((x + (i + 0.5) / TILE) / n - g.x0) * kx - 0.5;
      const c0 = Math.floor(fx), tx = fx - c0;
      const at = (r: number, c: number) => (r >= 0 && r < g.h && c >= 0 && c < g.w ? h01[r * g.w + c]! : 0);
      const v = (at(r0, c0) * (1 - tx) + at(r0, c0 + 1) * tx) * (1 - ty) + (at(r0 + 1, c0) * (1 - tx) + at(r0 + 1, c0 + 1) * tx) * ty;
      encode(d.data, (j * TILE + i) * 4, v * HEAT_MAX_M);
    }
  }
  return bitmap(d);
}

let registered = false;
/** Hooks the local tile protocol into MapLibre once. */
export function registerHeatProtocol(ml: { addProtocol: (name: string, fn: (p: { url: string }) => Promise<{ data: unknown }>) => void }) {
  if (registered) return;
  registered = true;
  ml.addProtocol(HEAT_PROTOCOL, async (p) => {
    const m = /^[\w-]+:\/\/([^/]+)\/(\d+)\/(\d+)\/(\d+)/.exec(p.url);
    if (!m) throw new Error("bad surface tile address");
    return { data: await heatTile(m[1]!, +m[2]!, +m[3]!, +m[4]!) };
  });
}

/** The colour relief: transparent at sea level, then the heat ramp up to the tallest point (heights in metres). */
export function reliefColor(ramp: string[], clear: string): unknown {
  const stops: (number | string)[] = [0, clear, HEAT_MAX_M * 0.025, clear];
  const at = [0.08, 0.25, 0.45, 0.65, 0.85, 1];
  ramp.forEach((c, i) => stops.push(HEAT_MAX_M * at[i]!, c));
  return ["interpolate", ["linear"], ["elevation"], ...stops];
}
