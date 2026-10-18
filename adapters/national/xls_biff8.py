"""Minimal reader for legacy Excel 97-2003 (.xls, BIFF8) worksheets: cell values only, standard library only.

What:   Reads every cell's value (number or text) from each worksheet of a .xls workbook: the OLE2 compound file's
        "Workbook" stream, its shared string table (SST, with CONTINUE records) and the cell records NUMBER, RK, MULRK,
        LABELSST, LABEL and FORMULA (numeric results, and text results from the STRING record that follows).
        Formats, styles, merged cells and dates are ignored (a date is returned as its serial number).
Why:    The pinned dependencies (openpyxl) read .xlsx only, and no permissive .xls reader is locked; some federal
        archives (E-123: Census HVS annual statistics 2008-2014) are .xls only.
Input:  path to a .xls file.  Output: {sheet name: {(row, col): value}} (0-based row and column).
Limits: Reads the regular and the mini stream. Raises ValueError on anything it does not understand (not OLE2, no
        Workbook stream, BIFF5 or older, a sector number out of range, a rich-text RSTRING cell). Not handled: a CONTINUE
        after a STRING record (long formula text) and embedded chart substreams. Spec: [MS-CFB] and [MS-XLS].
"""

from __future__ import annotations

import struct
from pathlib import Path

_OLE_SIGNATURE = bytes.fromhex("d0cf11e0a1b11ae1")
_ENDOFCHAIN, _FREESECT = 0xFFFFFFFE, 0xFFFFFFFF


def _ole_stream(data: bytes, names: tuple[str, ...] = ("Workbook", "Book")) -> bytes:
    """The first stream of the compound file whose name is in `names` (regular or mini stream)."""
    if data[:8] != _OLE_SIGNATURE:
        raise ValueError("not an OLE2 compound file")
    ssz = 1 << struct.unpack_from("<H", data, 0x1E)[0]
    mssz = 1 << struct.unpack_from("<H", data, 0x20)[0]
    n_fat, dir_start = struct.unpack_from("<I", data, 0x2C)[0], struct.unpack_from("<I", data, 0x30)[0]
    cutoff, minifat_start = struct.unpack_from("<II", data, 0x38)
    difat_start, n_difat = struct.unpack_from("<II", data, 0x44)
    sector = lambda sid: data[(sid + 1) * ssz:(sid + 2) * ssz]
    fat_sids = [s for s in struct.unpack_from("<109I", data, 0x4C) if s != _FREESECT]
    sid, seen = difat_start, 0
    while sid not in (_ENDOFCHAIN, _FREESECT) and seen < n_difat:
        vals = struct.unpack(f"<{ssz // 4}I", sector(sid))
        fat_sids += [s for s in vals[:-1] if s != _FREESECT]
        sid, seen = vals[-1], seen + 1
    fat: list[int] = []
    for s in fat_sids[:n_fat]:
        fat += struct.unpack(f"<{ssz // 4}I", sector(s))

    def chain(start: int, table: list[int], get) -> bytes:
        out, s, guard = [], start, 0
        while s not in (_ENDOFCHAIN, _FREESECT):
            if s >= len(table):
                raise ValueError(f"sector {s} out of range")
            out.append(get(s))
            s, guard = table[s], guard + 1
            if guard > len(table):
                raise ValueError("sector chain loops")
        return b"".join(out)

    dirs = chain(dir_start, fat, sector)
    entries = []
    for i in range(0, len(dirs), 128):
        e = dirs[i:i + 128]
        nlen = struct.unpack_from("<H", e, 0x40)[0]
        start, size = struct.unpack_from("<II", e, 0x74)
        entries.append((e[:max(nlen - 2, 0)].decode("utf-16-le", "replace"), e[0x42], start, size))
    for name, typ, start, size in entries:
        if typ == 2 and name in names:
            if size >= cutoff:
                return chain(start, fat, sector)[:size]
            mini = chain(entries[0][2], fat, sector)  # the root entry holds the mini stream
            mfat = list(struct.unpack(f"<{len(b) // 4}I", b)) if (b := chain(minifat_start, fat, sector)) else []
            return chain(start, mfat, lambda m: mini[m * mssz:(m + 1) * mssz])[:size]
    raise ValueError(f"no stream named {names}")


def last_saved(path: Path):
    """The workbook's 'Last Saved' time (SummaryInformation PIDSI_LASTSAVE_DTM) as a UTC datetime, or None."""
    import datetime as dt
    try:
        ps = _ole_stream(Path(path).read_bytes(), ("\x05SummaryInformation",))
    except ValueError:
        return None
    sec = struct.unpack_from("<I", ps, 44)[0]
    n = struct.unpack_from("<I", ps, sec + 4)[0]
    for j in range(n):
        pid, off = struct.unpack_from("<II", ps, sec + 8 + 8 * j)
        if pid == 13 and struct.unpack_from("<I", ps, sec + off)[0] == 64:  # VT_FILETIME
            ft = struct.unpack_from("<Q", ps, sec + off + 4)[0]
            return dt.datetime(1601, 1, 1, tzinfo=dt.timezone.utc) + dt.timedelta(microseconds=ft // 10)
    return None


def _records(wb: bytes, pos: int = 0):
    while pos + 4 <= len(wb):
        typ, ln = struct.unpack_from("<HH", wb, pos)
        yield pos, typ, wb[pos + 4:pos + 4 + ln]
        pos += 4 + ln


def _rk(v: int) -> float:
    x = float(v >> 2 if v & 0x80000000 == 0 else (v >> 2) - (1 << 30)) if v & 2 else struct.unpack("<d", struct.pack("<Q", (v & 0xFFFFFFFC) << 32))[0]
    return x / 100 if v & 1 else x


class _Chunks:
    """Reads across an SST record and its CONTINUE records; a string's characters resume after a new flags byte."""

    def __init__(self, chunks: list[bytes]):
        self.c, self.i, self.p = chunks, 0, 0

    def _next(self) -> None:
        self.i, self.p = self.i + 1, 0
        if self.i >= len(self.c):
            raise ValueError("SST runs past its records")

    def take(self, n: int) -> bytes:
        out = b""
        while n > 0:
            if self.p >= len(self.c[self.i]):
                self._next()
            k = min(n, len(self.c[self.i]) - self.p)
            out += self.c[self.i][self.p:self.p + k]
            self.p, n = self.p + k, n - k
        return out

    def chars(self, n: int, high: bool) -> str:
        out = []
        while n > 0:
            if self.p >= len(self.c[self.i]):
                self._next()
                high = bool(self.take(1)[0] & 1)
            w = 2 if high else 1
            k = min(n, (len(self.c[self.i]) - self.p) // w)
            if k == 0:
                raise ValueError("SST character split inside a character")
            b = self.take(k * w)
            out.append(b.decode("utf-16-le") if high else b.decode("latin-1"))
            n -= k
        return "".join(out)


def _sst(chunks: list[bytes]) -> list[str]:
    r = _Chunks(chunks)
    _, n_unique = struct.unpack("<II", r.take(8))
    out = []
    for _ in range(n_unique):
        n = struct.unpack("<H", r.take(2))[0]
        fl = r.take(1)[0]
        runs = struct.unpack("<H", r.take(2))[0] if fl & 0x08 else 0
        ext = struct.unpack("<I", r.take(4))[0] if fl & 0x04 else 0
        out.append(r.chars(n, bool(fl & 1)))
        r.take(4 * runs + ext)
    return out


def _label(d: bytes) -> str:
    n, fl = struct.unpack_from("<HB", d, 0)
    return d[3:3 + 2 * n].decode("utf-16-le") if fl & 1 else d[3:3 + n].decode("latin-1")


def read(path: Path) -> dict[str, dict[tuple[int, int], float | str]]:
    wb = _ole_stream(Path(path).read_bytes())
    recs = list(_records(wb))
    if not recs or recs[0][1] != 0x0809 or struct.unpack_from("<H", recs[0][2], 0)[0] != 0x0600:
        raise ValueError("not a BIFF8 workbook")
    sheets, sst_chunks, k = [], None, 0
    while k < len(recs):
        _, typ, d = recs[k]
        if typ == 0x0085:
            pos, _vis, kind = struct.unpack_from("<IBB", d, 0)
            n, fl = d[6], d[7]
            name = d[8:8 + 2 * n].decode("utf-16-le") if fl & 1 else d[8:8 + n].decode("latin-1")
            if kind == 0:
                sheets.append((name, pos))
        elif typ == 0x00FC:
            sst_chunks = [d]
            while k + 1 < len(recs) and recs[k + 1][1] == 0x003C:
                k += 1
                sst_chunks.append(recs[k][2])
        elif typ == 0x000A:
            break
        k += 1
    sst = _sst(sst_chunks) if sst_chunks else []
    out: dict[str, dict[tuple[int, int], float | str]] = {}
    for name, pos in sheets:
        cells: dict[tuple[int, int], float | str] = {}
        pending = None
        for _, typ, d in _records(wb, pos):
            if typ == 0x000A:
                break
            if typ == 0x0203:
                r, c, _x, v = struct.unpack_from("<HHHd", d, 0); cells[(r, c)] = v
            elif typ == 0x027E:
                r, c, _x, v = struct.unpack_from("<HHHI", d, 0); cells[(r, c)] = _rk(v)
            elif typ == 0x00BD:
                r, c0 = struct.unpack_from("<HH", d, 0)
                for j in range((len(d) - 6) // 6):
                    cells[(r, c0 + j)] = _rk(struct.unpack_from("<I", d, 4 + 6 * j + 2)[0])
            elif typ == 0x00FD:
                r, c, _x, i = struct.unpack_from("<HHHI", d, 0); cells[(r, c)] = sst[i]
            elif typ == 0x0204:
                r, c, _x = struct.unpack_from("<HHH", d, 0); cells[(r, c)] = _label(d[6:])
            elif typ == 0x0006:
                r, c, _x = struct.unpack_from("<HHH", d, 0)
                res = d[6:14]
                if res[6:8] != b"\xff\xff":
                    cells[(r, c)] = struct.unpack("<d", res)[0]
                elif res[0] == 0:
                    pending = (r, c)  # text result: the STRING record follows
            elif typ == 0x00D6:
                raise ValueError("RSTRING cell (rich text) not supported")
            elif typ == 0x0207 and pending:
                cells[pending] = _label(d); pending = None
        out[name] = cells
    return out
