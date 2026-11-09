"""Attribute reader for Esri file geodatabase tables (.gdbtable / .gdbtablx), standard library only (D-363 phase 2).

What:   Reads the field list and the attribute values of one uncompressed file geodatabase table, row by row, so a
        count can be taken from a publisher's downloaded file without a GIS library. Geometry, binary and XML values
        are skipped (their bytes are never decoded), so no shape, owner image or attachment is ever read.
Why:    Glassbox's Python dependencies are permissive and small (pyproject.toml); the usual readers (GDAL, Fiona,
        pyogrio) bring GEOS and a native build. The counts need only a few attribute columns, which the table layout
        stores in a simple, documented order.
Method: The layout follows the openly published description of the format in GDAL's OpenFileGDB driver
        documentation ("FileGDB specification", Even Rouault): a 40-byte header, a field-description section, then
        rows located through the .gdbtablx offset file. Each row is a size, a null bitmap over the nullable fields
        (bit set = null), then each present value in field order (the object id is not stored). Strings and other
        variable values carry a little-endian base-128 length. The geometry field's header has optional M and Z
        parameters and a list of spatial grid sizes; its exact length is found by trying the documented variants and
        keeping the one after which the rest of the section parses to its exact end.
Inputs: a folder <name>.gdb (unzipped).
Output: iterators of dicts {field name: value} for the requested fields.
"""

from __future__ import annotations

import struct
from pathlib import Path

INT16, INT32, FLOAT32, FLOAT64, STRING, DATETIME, OBJECTID, GEOMETRY, BINARY, RASTER, GUID, GLOBALID, XML = range(13)
INT64, DATEONLY, TIMEONLY, DATETIMEOFFSET = 13, 14, 15, 16
FIXED = {INT16: 2, INT32: 4, FLOAT32: 4, FLOAT64: 8, DATETIME: 8, GUID: 16, GLOBALID: 16, INT64: 8, DATEONLY: 8,
         TIMEONLY: 8, DATETIMEOFFSET: 10}
VARIABLE = {STRING, GEOMETRY, BINARY, XML}


class FormatError(ValueError):
    pass


def _varuint(b: bytes | memoryview, i: int) -> tuple[int, int]:
    shift = val = 0
    while True:
        c = b[i]
        i += 1
        val |= (c & 0x7F) << shift
        if c < 0x80:
            return val, i
        shift += 7


def _utf16(b: bytes, i: int) -> tuple[str, int]:
    n = b[i]
    i += 1
    return b[i:i + 2 * n].decode("utf-16-le"), i + 2 * n


def _geometry_tail_variants(b: bytes, i: int, has_m: bool, has_z: bool):
    """Positions where the geometry field's header may end (see Method): the parameters already read, then an
    extent of 4 doubles plus optional Z and M ranges, then a 0 byte, a grid count and that many doubles."""
    for extra in (0, 2, 4):
        j = i + 8 * (4 + extra)
        if j + 5 > len(b):
            continue
        n = struct.unpack_from("<I", b, j + 1)[0]
        if b[j] in (0, 1) and 1 <= n <= 3:
            yield j + 5 + 8 * n
        n = struct.unpack_from("<I", b, j)[0]  # some writers omit the 0 byte
        if 1 <= n <= 3:
            yield j + 4 + 8 * n


def _fields(b: bytes, i: int, end: int, n: int) -> list[dict] | None:
    """Parse n field descriptions from b[i:end]; None when the bytes do not parse to exactly `end`."""
    out = []
    try:
        for k in range(n):
            name, i = _utf16(b, i)
            alias, i = _utf16(b, i)
            ftype = b[i]
            i += 1
            f = {"name": name, "type": ftype, "nullable": False}
            if ftype in (INT16, INT32, FLOAT32, FLOAT64, DATETIME, INT64, DATEONLY, TIMEONLY, DATETIMEOFFSET):
                f["nullable"] = bool(b[i + 1] & 1)
                i += 3 + b[i + 2]
            elif ftype == STRING:
                f["nullable"] = bool(b[i + 4] & 1)
                dl, i = _varuint(b, i + 5)
                i += dl
            elif ftype == OBJECTID:
                i += 2
            elif ftype == GEOMETRY:
                f["nullable"] = bool(b[i + 1] & 1)
                wkt_len = struct.unpack_from("<H", b, i + 2)[0]
                f["srs"] = b[i + 4:i + 4 + wkt_len].decode("utf-16-le", errors="replace")
                i += 4 + wkt_len
                gflags = b[i]
                i += 1
                flagged = (bool(gflags & 2), bool(gflags & 4))
                for has_m, has_z in [flagged] + [mz for mz in ((False, False), (True, False), (False, True), (True, True)) if mz != flagged]:
                    g = i + 8 * (3 + (2 if has_m else 0) + (2 if has_z else 0) + 1 + (1 if has_m else 0) + (1 if has_z else 0))
                    for j in _geometry_tail_variants(b, g, has_m, has_z):
                        rest = _fields(b, j, end, n - k - 1)
                        if rest is not None:
                            return out + [f] + rest
                return None
            elif ftype in (BINARY, GUID, GLOBALID, XML):
                f["nullable"] = bool(b[i + 1] & 1)
                i += 2
            elif ftype == RASTER:
                raise FormatError("raster fields are not supported")
            else:
                return None
            out.append(f)
    except (IndexError, struct.error, UnicodeDecodeError):
        return None
    return out if i == end else None


class Table:
    def __init__(self, gdbtable: Path):
        self.path = Path(gdbtable)
        self.data = self.path.read_bytes()
        b = self.data
        magic, self.n_valid = struct.unpack_from("<iI", b, 0)
        if magic not in (3, 4, 6):
            raise FormatError(f"{gdbtable}: not a file geodatabase table (magic {magic})")
        fo = struct.unpack_from("<Q", b, 32)[0]
        size, version, _flags, nf = struct.unpack_from("<IIIH", b, fo)
        end = fo + 4 + size
        fields = _fields(b, fo + 14, end, nf)
        if fields is None:
            # Some writers count the section size from the start of the version word; allow the other reading.
            fields = next((f for e in (end - 4, end + 4) if (f := _fields(b, fo + 14, e, nf)) is not None), None)
        if fields is None:
            raise FormatError(f"{gdbtable}: field descriptions did not parse")
        self.fields = fields
        self.n_nullable = sum(1 for f in fields if f["nullable"])
        self._offsets = self._read_offsets(self.path.with_suffix(".gdbtablx"))

    @staticmethod
    def _read_offsets(tablx: Path) -> list[tuple[int, int]]:
        """(row id, offset) of every row present, in .gdbtable order (row id = object id). Dense files list every row
        id; sparse files list only the 1024-row blocks present, with a bitmap of present blocks after the offsets."""
        x = tablx.read_bytes()
        _m, n_present, n_rows, osize = struct.unpack_from("<iIII", x, 0)
        body = 16

        def block(seen: int, blk: int) -> list[tuple[int, int]]:
            out = []
            base = body + seen * 1024 * osize
            for r in range(1024):
                rid = blk * 1024 + r + 1
                if rid > n_rows:
                    break
                p = base + r * osize
                off = int.from_bytes(x[p:p + osize], "little")
                if off:
                    out.append((rid, off))
            return out
        if n_present * 1024 >= n_rows:
            return [e for blk in range(n_present) for e in block(blk, blk)]
        t = body + n_present * 1024 * osize
        n_words, n_total, _n_present2, _trailing = struct.unpack_from("<IIII", x, t)
        bitmap = x[t + 16:t + 16 + 4 * n_words]
        offs, seen = [], 0
        for blk in range(n_total):
            if (blk >> 3) < len(bitmap) and bitmap[blk >> 3] & (1 << (blk & 7)):
                offs.extend(block(seen, blk))
                seen += 1
        if seen != n_present:
            raise FormatError(f"{tablx}: block bitmap lists {seen} blocks, header {n_present}")
        return offs

    def srs(self) -> str | None:
        """The geometry field's coordinate system as written in the file (WKT), or None."""
        return next((f.get("srs") for f in self.fields if f["type"] == GEOMETRY), None)

    def names(self) -> list[str]:
        return [f["name"] for f in self.fields]

    def rows(self, want: list[str]):
        """Yield {name: value} for the fields in `want` (case-insensitive), deleted rows skipped."""
        b = self.data
        wanted = {w.lower() for w in want}
        missing = wanted - {f["name"].lower() for f in self.fields}
        if missing:
            raise KeyError(f"{self.path}: no field(s) {sorted(missing)}")
        nbytes = (self.n_nullable + 7) // 8
        plan = [(f["name"], f["type"], f["nullable"], f["name"].lower() in wanted) for f in self.fields if f["type"] != OBJECTID]
        unpack = {INT16: "<h", INT32: "<i", FLOAT32: "<f", FLOAT64: "<d", DATETIME: "<d", INT64: "<q", DATEONLY: "<d",
                  TIMEONLY: "<d"}
        for _rid, off in self._offsets:
            i = off + 4
            nulls = b[i:i + nbytes]
            i += nbytes
            k = 0
            row = {}
            for name, t, nullable, keep in plan:
                if nullable:
                    isnull = nulls[k >> 3] & (1 << (k & 7))
                    k += 1
                    if isnull:
                        if keep:
                            row[name] = None
                        continue
                if t in VARIABLE:
                    n, i = _varuint(b, i)
                    if keep:
                        row[name] = b[i:i + n].decode("utf-8", errors="replace") if t == STRING else None
                    i += n
                else:
                    w = FIXED[t]
                    if keep:
                        row[name] = struct.unpack_from(unpack[t], b, i)[0] if t in unpack else bytes(b[i:i + w])
                    i += w
            yield row


def catalog(gdb: Path) -> dict[str, Path]:
    """Table name -> its .gdbtable path, from the geodatabase's system catalog (a00000001: row id k is table a%08x)."""
    gdb = Path(gdb)
    cat = Table(gdb / "a00000001.gdbtable")
    out = {}
    for (rid, _off), row in zip(cat._offsets, cat.rows(["Name"])):
        p = gdb / f"a{rid:08x}.gdbtable"
        if p.exists():
            out[row["Name"]] = p
    return out
