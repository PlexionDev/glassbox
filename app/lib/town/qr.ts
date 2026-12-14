/**
 * A small QR code maker for the town page's handout (D-540), so the code is drawn on the reader's own device and no
 * outside service sees the address it holds.
 *
 * What: encodes a text (UTF-8, byte mode) as a QR code of version 1 to 10 at error-correction level M (about 15% of the
 *       code can be damaged and still read), following ISO/IEC 18004: data bits, Reed-Solomon error correction over
 *       GF(256), block interleaving, the function patterns, the zigzag placement, the eight masks scored by the four
 *       penalty rules, and the format and version bits. Version 10 at level M holds 213 bytes, far more than a page
 *       address needs; a longer text throws. tests/app/town.test.ts checks the error-correction words against the
 *       standard's worked example and the format and version bits against their published values.
 * Inputs/outputs: a string in, a square grid of booleans (true is dark) out; no I/O.
 */

const ECC_PER_BLOCK_M = [0, 10, 16, 26, 18, 24, 16, 18, 22, 22, 26];
const BLOCKS_M = [0, 1, 1, 1, 2, 2, 4, 4, 4, 5, 5];
const FORMAT_M = 0; // level M's two format bits are 00
export const QR_MAX_VERSION = 10;

/** Multiplication in GF(256) with the QR polynomial x^8 + x^4 + x^3 + x^2 + 1. */
function gfMul(x: number, y: number): number {
  let z = 0;
  for (let i = 7; i >= 0; i--) {
    z = (z << 1) ^ ((z >>> 7) * 0x11d);
    z ^= ((y >>> i) & 1) * x;
  }
  return z & 0xff;
}
function rsDivisor(degree: number): number[] {
  const r = new Array<number>(degree).fill(0);
  r[degree - 1] = 1;
  let root = 1;
  for (let i = 0; i < degree; i++) {
    for (let j = 0; j < r.length; j++) {
      r[j] = gfMul(r[j]!, root);
      if (j + 1 < r.length) r[j]! ^= r[j + 1]!;
    }
    root = gfMul(root, 0x02);
  }
  return r;
}
/** The Reed-Solomon error-correction words for data words (exported for the test against the standard's example). */
export function rsRemainder(data: number[], degree: number): number[] {
  const div = rsDivisor(degree);
  const r = new Array<number>(degree).fill(0);
  for (const b of data) {
    const factor = b ^ r.shift()!;
    r.push(0);
    div.forEach((c, i) => { r[i]! ^= gfMul(c, factor); });
  }
  return r;
}

const rawModules = (v: number): number => {
  let r = (16 * v + 128) * v + 64;
  if (v >= 2) {
    const n = Math.floor(v / 7) + 2;
    r -= (25 * n - 10) * n - 55;
    if (v >= 7) r -= 36;
  }
  return r;
};
const dataCodewords = (v: number): number => Math.floor(rawModules(v) / 8) - ECC_PER_BLOCK_M[v]! * BLOCKS_M[v]!;
/** Bytes a version holds at level M in byte mode. */
export const capacity = (v: number): number => Math.floor((dataCodewords(v) * 8 - 4 - (v < 10 ? 8 : 16)) / 8);

function alignmentPositions(v: number): number[] {
  if (v === 1) return [];
  const n = Math.floor(v / 7) + 2;
  const size = v * 4 + 17;
  const step = Math.ceil((v * 4 + 4) / (n * 2 - 2)) * 2;
  const out = [6];
  for (let pos = size - 7; out.length < n; pos -= step) out.splice(1, 0, pos);
  return out;
}

/** The 15 format bits for level M and a mask (BCH code, then the standard's XOR mask). */
export function formatBits(mask: number): number {
  const data = (FORMAT_M << 3) | mask;
  let rem = data;
  for (let i = 0; i < 10; i++) rem = (rem << 1) ^ ((rem >>> 9) * 0x537);
  return ((data << 10) | rem) ^ 0x5412;
}
/** The 18 version bits (versions 7 and up). */
export function versionBits(v: number): number {
  let rem = v;
  for (let i = 0; i < 12; i++) rem = (rem << 1) ^ ((rem >>> 11) * 0x1f25);
  return (v << 12) | rem;
}

const bit = (x: number, i: number) => ((x >>> i) & 1) !== 0;
const MASKS: ((x: number, y: number) => boolean)[] = [
  (x, y) => (x + y) % 2 === 0,
  (_x, y) => y % 2 === 0,
  (x) => x % 3 === 0,
  (x, y) => (x + y) % 3 === 0,
  (x, y) => (Math.floor(x / 3) + Math.floor(y / 2)) % 2 === 0,
  (x, y) => ((x * y) % 2) + ((x * y) % 3) === 0,
  (x, y) => (((x * y) % 2) + ((x * y) % 3)) % 2 === 0,
  (x, y) => (((x + y) % 2) + ((x * y) % 3)) % 2 === 0,
];

class Grid {
  readonly size: number;
  readonly m: boolean[][];
  readonly fn: boolean[][];
  readonly v: number;
  constructor(v: number) {
    this.v = v;
    this.size = v * 4 + 17;
    this.m = Array.from({ length: this.size }, () => new Array<boolean>(this.size).fill(false));
    this.fn = Array.from({ length: this.size }, () => new Array<boolean>(this.size).fill(false));
  }
  set(x: number, y: number, dark: boolean) { this.m[y]![x] = dark; this.fn[y]![x] = true; }
  functionPatterns() {
    const s = this.size;
    for (let i = 0; i < s; i++) { this.set(6, i, i % 2 === 0); this.set(i, 6, i % 2 === 0); }
    for (const [cx, cy] of [[3, 3], [s - 4, 3], [3, s - 4]] as const) {
      for (let dy = -4; dy <= 4; dy++) for (let dx = -4; dx <= 4; dx++) {
        const d = Math.max(Math.abs(dx), Math.abs(dy));
        const x = cx + dx, y = cy + dy;
        if (x >= 0 && x < s && y >= 0 && y < s) this.set(x, y, d !== 2 && d !== 4);
      }
    }
    const al = alignmentPositions(this.v);
    const last = al.length - 1;
    al.forEach((ay, i) => al.forEach((ax, j) => {
      if ((i === 0 && j === 0) || (i === 0 && j === last) || (i === last && j === 0)) return;
      for (let dy = -2; dy <= 2; dy++) for (let dx = -2; dx <= 2; dx++) this.set(ax + dx, ay + dy, Math.max(Math.abs(dx), Math.abs(dy)) !== 1);
    }));
    this.format(0);
    if (this.v >= 7) {
      const b = versionBits(this.v);
      for (let i = 0; i < 18; i++) {
        const a = s - 11 + (i % 3), c = Math.floor(i / 3);
        this.set(a, c, bit(b, i));
        this.set(c, a, bit(b, i));
      }
    }
  }
  format(mask: number) {
    const b = formatBits(mask);
    const s = this.size;
    for (let i = 0; i <= 5; i++) this.set(8, i, bit(b, i));
    this.set(8, 7, bit(b, 6));
    this.set(8, 8, bit(b, 7));
    this.set(7, 8, bit(b, 8));
    for (let i = 9; i < 15; i++) this.set(14 - i, 8, bit(b, i));
    for (let i = 0; i < 8; i++) this.set(s - 1 - i, 8, bit(b, i));
    for (let i = 8; i < 15; i++) this.set(8, s - 15 + i, bit(b, i));
    this.set(8, s - 8, true); // the dark module
  }
  codewords(data: number[]) {
    const s = this.size;
    let i = 0;
    for (let right = s - 1; right >= 1; right -= 2) {
      if (right === 6) right = 5;
      for (let vert = 0; vert < s; vert++) {
        for (let j = 0; j < 2; j++) {
          const x = right - j;
          const up = ((right + 1) & 2) === 0;
          const y = up ? s - 1 - vert : vert;
          if (!this.fn[y]![x] && i < data.length * 8) {
            this.m[y]![x] = bit(data[i >>> 3]!, 7 - (i & 7));
            i++;
          }
        }
      }
    }
  }
  applyMask(mask: number) {
    const f = MASKS[mask]!;
    for (let y = 0; y < this.size; y++) for (let x = 0; x < this.size; x++) if (!this.fn[y]![x] && f(x, y)) this.m[y]![x] = !this.m[y]![x];
  }
  penalty(): number {
    const s = this.size;
    const m = this.m;
    let p = 0;
    const line = (get: (i: number) => boolean) => {
      let run = 1;
      for (let i = 1; i <= s; i++) {
        if (i < s && get(i) === get(i - 1)) run++;
        else { if (run >= 5) p += 3 + (run - 5); run = 1; }
      }
      const str = Array.from({ length: s }, (_, i) => (get(i) ? "1" : "0")).join("");
      for (const pat of ["10111010000", "00001011101"]) for (let k = str.indexOf(pat); k >= 0; k = str.indexOf(pat, k + 1)) p += 40;
    };
    for (let y = 0; y < s; y++) line((x) => m[y]![x]!);
    for (let x = 0; x < s; x++) line((y) => m[y]![x]!);
    for (let y = 0; y < s - 1; y++) for (let x = 0; x < s - 1; x++) {
      const c = m[y]![x];
      if (c === m[y]![x + 1] && c === m[y + 1]![x] && c === m[y + 1]![x + 1]) p += 3;
    }
    const dark = m.reduce((a, r) => a + r.filter(Boolean).length, 0);
    p += Math.floor(Math.abs((dark * 100) / (s * s) - 50) / 5) * 10;
    return p;
  }
}

/** The data words with error correction, split into blocks and interleaved, for a version at level M. */
export function codewordsFor(bytes: number[], v: number): number[] {
  const nData = dataCodewords(v);
  const bits: number[] = [];
  const put = (val: number, len: number) => { for (let i = len - 1; i >= 0; i--) bits.push((val >>> i) & 1); };
  put(0b0100, 4);
  put(bytes.length, v < 10 ? 8 : 16);
  for (const b of bytes) put(b, 8);
  const cap = nData * 8;
  for (let i = 0; i < 4 && bits.length < cap; i++) bits.push(0);
  while (bits.length % 8) bits.push(0);
  const data: number[] = [];
  for (let i = 0; i < bits.length; i += 8) data.push(bits.slice(i, i + 8).reduce((a, b) => (a << 1) | b, 0));
  for (let pad = 0xec; data.length < nData; pad ^= 0xec ^ 0x11) data.push(pad);
  const nBlocks = BLOCKS_M[v]!;
  const ecc = ECC_PER_BLOCK_M[v]!;
  const raw = Math.floor(rawModules(v) / 8);
  const nShort = nBlocks - (raw % nBlocks);
  const shortLen = Math.floor(raw / nBlocks);
  const blocks: number[][] = [];
  for (let i = 0, k = 0; i < nBlocks; i++) {
    const len = shortLen - ecc + (i < nShort ? 0 : 1);
    const d = data.slice(k, k + len);
    k += len;
    const e = rsRemainder(d, ecc);
    if (i < nShort) d.push(0); // a placeholder so every block has the same length while interleaving
    blocks.push([...d, ...e]);
  }
  const out: number[] = [];
  for (let i = 0; i < blocks[0]!.length; i++) {
    blocks.forEach((b, j) => { if (i !== shortLen - ecc || j >= nShort) out.push(b[i]!); });
  }
  return out;
}

export interface Qr { version: number; size: number; mask: number; modules: boolean[][] }

/** Encodes text as a QR code (byte mode, level M), smallest version that holds it; throws past version 10. */
export function makeQr(text: string): Qr {
  const bytes = [...new TextEncoder().encode(text)];
  let v = 1;
  while (v <= QR_MAX_VERSION && bytes.length > capacity(v)) v++;
  if (v > QR_MAX_VERSION) throw new Error(`QR: ${bytes.length} bytes is more than version ${QR_MAX_VERSION} holds at level M (${capacity(QR_MAX_VERSION)})`);
  const cw = codewordsFor(bytes, v);
  let best: Grid | null = null;
  let bestMask = 0;
  let bestP = Infinity;
  for (let mask = 0; mask < 8; mask++) {
    const g = new Grid(v);
    g.functionPatterns();
    g.codewords(cw);
    g.applyMask(mask);
    g.format(mask);
    const p = g.penalty();
    if (p < bestP) { best = g; bestP = p; bestMask = mask; }
  }
  return { version: v, size: best!.size, mask: bestMask, modules: best!.m };
}

/** The dark modules as one SVG path (unit squares, offset by the quiet zone), for a crisp print at any size. */
export function qrPath(q: Qr, quiet = 4): string {
  const parts: string[] = [];
  q.modules.forEach((row, y) => row.forEach((d, x) => { if (d) parts.push(`M${x + quiet} ${y + quiet}h1v1h-1z`); }));
  return parts.join("");
}
