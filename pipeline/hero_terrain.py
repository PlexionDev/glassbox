"""Terrain styling for the hero prototype: NLCD land cover in natural colours and USGS shaded relief, as two small
Web Mercator images per view (national and Pennsylvania), served from the app's own origin.

What:   (1) NLCD 2021 land cover as rendered by the MRLC WMS (data/raw/hero_nlcd/, pipeline/hero_sources.py): each NLCD
        class colour is mapped to the hero's natural palette (app/src/theme/terrain-palette.json, the theme layer) and
        written as an 8-bit palette PNG, no-data transparent. (2) USGS grayscale shaded relief of the conterminous
        United States, 200 m, Albers equal-area (data/raw/hero_usgs_shaded_relief/srgy48i200a.tif): resampled to the
        same Web Mercator grids (box average of 3 x 3 samples per pixel; ellipsoidal Albers, GRS 80, Snyder 1987
        eq. 14-1 to 14-4 and 3-12), quantised to 64 grey levels, no-data transparent.
        Writes app/public/hero/terrain/<view>-landcover.png, <view>-relief.png and terrain.json (image corners, sizes,
        source checksums and licences).
Why:    a natural look from open public-domain data only, no tile server and no third-party map source.
Input:  the files pipeline/hero_sources.py fetched. Pure Python (zlib, struct); no GDAL, no GEOS.
Run:    uv run --frozen python -m pipeline.hero_terrain
"""

from __future__ import annotations

import hashlib
import json
import math
import struct
import tarfile
import zlib
from pathlib import Path

from pipeline.hero_sources import VIEWS, view_size

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
OUT = ROOT / "app" / "public" / "hero" / "terrain"
PALETTE = ROOT / "app" / "src" / "theme" / "terrain-palette.json"
RELIEF_TAR = RAW / "hero_usgs_shaded_relief" / "srgy48i200a_nt00311.tar.gz"
RELIEF_TIF = RAW / "hero_usgs_shaded_relief" / "srgy48i200a.tif"

# NLCD legend colours as the MRLC service renders them (NLCD class -> RGB); nearest match picks the class.
NLCD_RGB = {
    "11": (70, 107, 159), "12": (209, 222, 248), "21": (222, 197, 197), "22": (217, 146, 130), "23": (235, 0, 0),
    "24": (171, 0, 0), "31": (179, 172, 159), "41": (104, 171, 95), "42": (28, 95, 44), "43": (181, 197, 143),
    "52": (204, 184, 121), "71": (223, 223, 194), "81": (220, 217, 57), "82": (171, 108, 40), "90": (184, 217, 235),
    "95": (108, 159, 184),
}


# ------------------------------------------------------------------ PNG (read palette images, write palette and grey)

def _unfilter(raw: bytes, w: int, h: int, bpp: int) -> bytearray:
    stride = w * bpp
    out = bytearray(h * stride)
    prev = bytearray(stride)
    pos = 0
    for y in range(h):
        ft = raw[pos]; pos += 1
        line = bytearray(raw[pos:pos + stride]); pos += stride
        if ft == 1:
            for i in range(bpp, stride): line[i] = (line[i] + line[i - bpp]) & 255
        elif ft == 2:
            for i in range(stride): line[i] = (line[i] + prev[i]) & 255
        elif ft == 3:
            for i in range(stride): line[i] = (line[i] + ((line[i - bpp] if i >= bpp else 0) + prev[i]) // 2) & 255
        elif ft == 4:
            for i in range(stride):
                a = line[i - bpp] if i >= bpp else 0; b = prev[i]; c = prev[i - bpp] if i >= bpp else 0
                p = a + b - c; pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                line[i] = (line[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        out[y * stride:(y + 1) * stride] = line
        prev = line
    return out


def read_palette_png(path: Path) -> tuple[int, int, list[tuple[int, int, int]], list[int], bytearray]:
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n", path
    pos, idat, pal, trns = 8, b"", [], []
    w = h = 0
    while pos < len(data):
        n, typ = struct.unpack(">I4s", data[pos:pos + 8]); body = data[pos + 8:pos + 8 + n]; pos += 12 + n
        if typ == b"IHDR":
            w, h, depth, ctype = struct.unpack(">IIBB", body[:10])
            assert depth == 8 and ctype == 3, f"{path}: expected an 8-bit palette PNG"
        elif typ == b"PLTE":
            pal = [tuple(body[i:i + 3]) for i in range(0, len(body), 3)]
        elif typ == b"tRNS":
            trns = list(body)
        elif typ == b"IDAT":
            idat += body
    return w, h, pal, trns, _unfilter(zlib.decompress(idat), w, h, 1)


def _chunk(typ: bytes, body: bytes) -> bytes:
    return struct.pack(">I", len(body)) + typ + body + struct.pack(">I", zlib.crc32(typ + body) & 0xFFFFFFFF)


def write_png(path: Path, w: int, h: int, px: bytes | bytearray, ctype: int, pal: list[tuple[int, int, int]] | None = None, trns: bytes | None = None) -> None:
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        raw += px[y * w:(y + 1) * w]
    out = b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, ctype, 0, 0, 0))
    if pal is not None:
        out += _chunk(b"PLTE", b"".join(bytes(c) for c in pal))
    if trns is not None:
        out += _chunk(b"tRNS", trns)
    out += _chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + _chunk(b"IEND", b"")
    path.write_bytes(out)


def _hex(s: str) -> tuple[int, int, int]:
    s = s.lstrip("#")
    return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)


# ------------------------------------------------------------------ land cover

def landcover(view: str, palette: dict[str, str]) -> dict:
    w, h, _ = view_size(view)
    src = RAW / "hero_nlcd" / f"nlcd_2021_{view}_{w}x{h}.png"
    sw, sh, pal, trns, px = read_palette_png(src)
    assert (sw, sh) == (w, h), src
    classes = list(palette)
    out_pal = [_hex(palette[c]) for c in classes] + [(0, 0, 0)]
    none = len(classes)
    remap = []
    for i, rgb in enumerate(pal):
        alpha = trns[i] if i < len(trns) else 255
        if alpha == 0 or max(rgb) < 12:  # transparent or the black no-data fill
            remap.append(none)
            continue
        cls = min(NLCD_RGB, key=lambda k: sum((a - b) ** 2 for a, b in zip(NLCD_RGB[k], rgb)))
        remap.append(classes.index(cls) if cls in classes else none)
    out = bytes(remap[v] for v in px)
    path = OUT / f"{view}-landcover.png"
    write_png(path, w, h, out, 3, out_pal, bytes([255] * len(classes) + [0]))
    return {"file": path.name, "width": w, "height": h, "source_file": src.name, "source_sha256": hashlib.sha256(src.read_bytes()).hexdigest()}


# ------------------------------------------------------------------ shaded relief

_A, _F = 6378137.0, 1 / 298.257222101
_E2 = 2 * _F - _F * _F
_E = math.sqrt(_E2)


def _q(phi: float) -> float:
    s = math.sin(phi)
    return (1 - _E2) * (s / (1 - _E2 * s * s) - (1 / (2 * _E)) * math.log((1 - _E * s) / (1 + _E * s)))


def _m(phi: float) -> float:
    return math.cos(phi) / math.sqrt(1 - _E2 * math.sin(phi) ** 2)


_P1, _P2, _P0, _L0 = map(math.radians, (29.5, 45.5, 23.0, -96.0))
_N = (_m(_P1) ** 2 - _m(_P2) ** 2) / (_q(_P2) - _q(_P1))
_C = _m(_P1) ** 2 + _N * _q(_P1)
_R0 = _A * math.sqrt(_C - _N * _q(_P0)) / _N


def albers(lon: float, lat: float) -> tuple[float, float]:
    rho = _A * math.sqrt(_C - _N * _q(math.radians(lat))) / _N
    th = _N * (math.radians(lon) - _L0)
    return rho * math.sin(th), _R0 - rho * math.cos(th)


def _relief_pixels() -> tuple[int, int, int, bytes, dict]:
    if not RELIEF_TIF.exists():
        with tarfile.open(RELIEF_TAR) as t:
            t.extract("srgy48i200a.tif", RELIEF_TIF.parent, filter="data")
            t.extract("srgy48i200a.tfw", RELIEF_TIF.parent, filter="data")
    data = RELIEF_TIF.read_bytes()
    bo = "<" if data[:2] == b"II" else ">"
    off = struct.unpack(bo + "I", data[4:8])[0]
    n = struct.unpack(bo + "H", data[off:off + 2])[0]
    tags = {}
    for i in range(n):
        tag, typ, cnt, val = struct.unpack(bo + "HHI4s", data[off + 2 + 12 * i: off + 14 + 12 * i])
        tags[tag] = (typ, cnt, struct.unpack(bo + ("H" if typ == 3 else "I"), val[:2] if typ == 3 else val)[0])
    w, h = tags[256][2], tags[257][2]
    assert tags[258][2] == 8 and tags[259][2] == 1, "expected uncompressed 8-bit"
    so = tags[273][2]
    first = struct.unpack(bo + "I", data[so:so + 4])[0]
    last = struct.unpack(bo + "I", data[so + 4 * (h - 1):so + 4 * h])[0]
    assert last == first + (h - 1) * w, "expected contiguous rows"
    tfw = [float(x) for x in (RELIEF_TIF.parent / "srgy48i200a.tfw").read_text().split()]
    meta = {"source_file": RELIEF_TAR.name, "source_sha256": hashlib.sha256(RELIEF_TAR.read_bytes()).hexdigest()}
    return w, h, first, data, {"tfw": tfw, **meta}


def relief(view: str, src: tuple) -> dict:
    sw, sh, first, data, meta = src
    px_size, _, _, py_size, x0, y0 = meta["tfw"]
    w, h, (mx0, my0, mx1, my1) = view_size(view)
    out = bytearray(w * h)
    r = 6378137.0
    subs = (-1 / 3, 0, 1 / 3)
    # Albers splits into a latitude part (rho) and a longitude part (theta): precompute both per sub-row and sub-column.
    lat_at = lambda j, d: 2 * math.atan(math.exp((my1 - (j + 0.5 + d) * (my1 - my0) / h) / r)) - math.pi / 2
    rho = [[_A * math.sqrt(_C - _N * _q(lat_at(j, d))) / _N for d in subs] for j in range(h)]
    th = [[_N * ((mx0 + (i + 0.5 + d) * (mx1 - mx0) / w) / r - _L0) for d in subs] for i in range(w)]
    sc = [[(math.sin(t), math.cos(t)) for t in row] for row in th]
    for j in range(h):
        rj = rho[j]
        for i in range(w):
            acc = cnt = 0
            for rr in rj:
                for s_, c_ in sc[i]:
                    c = int((rr * s_ - x0) / px_size)
                    rw = int(((_R0 - rr * c_) - y0) / py_size)
                    if 0 <= c < sw and 0 <= rw < sh:
                        v = data[first + rw * sw + c]
                        if v:
                            acc += v; cnt += 1
            out[j * w + i] = 0 if cnt < 5 else max(4, (acc // cnt) & 0xFC)
    path = OUT / f"{view}-relief.png"
    write_png(path, w, h, out, 0, trns=struct.pack(">H", 0))
    return {"file": path.name, "width": w, "height": h, "source_file": meta["source_file"], "source_sha256": meta["source_sha256"]}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    palette = json.loads(PALETTE.read_text())["classes"]
    src = _relief_pixels()
    doc = {"about": "Terrain images for the hero prototype (pipeline/hero_terrain.py); Web Mercator, corners as lon/lat.",
           "views": {}, "sources": {
               "landcover": {"name": "National Land Cover Database 2021, conterminous United States (NLCD_2021_Land_Cover_L48)", "publisher": "MRLC consortium (USGS)", "via": "MRLC GeoServer WMS GetMap, image/png8", "license": "Public domain (U.S. Government work)"},
               "relief": {"name": "Grayscale shaded relief of the conterminous United States, 200-meter resolution (srgy48i200a), from the National Elevation Dataset", "publisher": "U.S. Geological Survey, The National Map small-scale collection", "license": "Public domain (U.S. Government work, 17 U.S.C. 105)"}}}
    for view in VIEWS:
        west, south, east, north = VIEWS[view]["bounds"]
        doc["views"][view] = {
            "corners": [[west, north], [east, north], [east, south], [west, south]],
            "landcover": landcover(view, palette),
            "relief": relief(view, src),
        }
    for view in doc["views"].values():
        for k in ("landcover", "relief"):
            view[k]["bytes"] = (OUT / view[k]["file"]).stat().st_size
    (OUT / "terrain.json").write_text(json.dumps(doc, indent=1) + "\n")
    print(json.dumps({v: {k: d[k]["bytes"] for k in ("landcover", "relief")} for v, d in doc["views"].items()}))


if __name__ == "__main__":
    main()
