"""Bulk compressed downloads for large datasets (D-188): `make bulk-archives`.

What:   Packs each dataset folder into one reproducible tar archive, compressed with gzip and (when the Python has the
        standard-library zstd module, 3.14+) zstd, and writes SHA256SUMS and a manifest (files, sizes, checksums) next
        to them in outputs/bulk/ (git-ignored). Built locally; publishing them is a deploy step (deploy/README.md).
Why:    One archive per dataset costs a fraction of the bandwidth of many single-file requests, and the checksums let
        anyone confirm they got the same bytes. People who script downloads are pointed here instead of the app's files.
Inputs: the folders in SETS (read only); --only to pick sets; --tag to name the release (default: the git commit).
Output: outputs/bulk/<set>-<tag>.tar.gz, .tar.zst, <set>-<tag>.manifest.json, SHA256SUMS.
Method: tar with sorted names, zero timestamps and owners, so the same input gives the same archive and checksum.
"""

from __future__ import annotations

import argparse
import contextlib
import gzip
import hashlib
import json
import subprocess
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "outputs" / "bulk"
SETS = {
    "glassbox-app-bundles": ROOT / "app" / "public" / "bundles",
    "glassbox-input-tables": ROOT / "data" / "processed",
}

try:
    from compression import zstd  # Python 3.14+
except ImportError:  # pragma: no cover - older Python: gzip only
    zstd = None


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_tar(src: Path, prefix: str, dest: Path) -> list[dict]:
    """A reproducible tar of every file under src (symlinked folders followed) at dest; returns the file list."""
    files = []
    with tarfile.open(dest, mode="w", format=tarfile.PAX_FORMAT) as tar:
        for path in sorted(p for p in src.rglob("*") if p.is_file() and not p.name.startswith(".")):
            rel = path.relative_to(src).as_posix()
            info = tarfile.TarInfo(f"{prefix}/{rel}")
            info.size, info.mtime, info.mode, info.uid, info.gid, info.uname, info.gname = path.stat().st_size, 0, 0o644, 0, 0, "", ""
            with path.open("rb") as f:
                tar.addfile(info, f)
            files.append({"path": rel, "bytes": info.size, "sha256": _sha256(path)})
    return files


@contextlib.contextmanager
def _gzip(dest: Path):
    """gzip with no name and a zero timestamp in its header, so the archive is reproducible."""
    with dest.open("wb") as raw, gzip.GzipFile(filename="", mode="wb", compresslevel=9, mtime=0, fileobj=raw) as gz:
        yield gz


def _compress(tar: Path, dest: Path, opener) -> Path:
    with tar.open("rb") as src, opener(dest) as out:
        while chunk := src.read(1 << 20):
            out.write(chunk)
    return dest


def build(name: str, src: Path, tag: str, out: Path = OUT) -> list[Path]:
    if not src.is_dir():
        raise FileNotFoundError(f"{name}: {src} not found (build it first)")
    out.mkdir(parents=True, exist_ok=True)
    stem = f"{name}-{tag}"
    tar = out / f"{stem}.tar"
    files = write_tar(src, stem, tar)
    written = [_compress(tar, out / f"{stem}.tar.gz", _gzip)]
    if zstd is not None:
        written.append(_compress(tar, out / f"{stem}.tar.zst", lambda d: zstd.open(d, "wb", level=19)))
    tar_size = tar.stat().st_size
    tar.unlink()
    manifest = out / f"{stem}.manifest.json"
    manifest.write_text(json.dumps({"set": name, "tag": tag, "files": files, "tar_bytes": tar_size,
                                    "archives": {p.name: {"bytes": p.stat().st_size, "sha256": _sha256(p)} for p in written}},
                                   indent=2) + "\n")
    return written + [manifest]


def write_sums(out: Path = OUT) -> Path:
    sums = out / "SHA256SUMS"
    lines = [f"{_sha256(p)}  {p.name}" for p in sorted(out.iterdir()) if p.is_file() and p.name != "SHA256SUMS"]
    sums.write_text("\n".join(lines) + "\n")
    return sums


def _git_tag() -> str:
    r = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True)
    return r.stdout.strip() or "local"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", nargs="*", choices=sorted(SETS), help="sets to build (default: all)")
    ap.add_argument("--tag", help="release name in the file names (default: the git commit)")
    args = ap.parse_args()
    tag = args.tag or _git_tag()
    for name in args.only or sorted(SETS):
        for p in build(name, SETS[name], tag):
            print(f"{p.relative_to(ROOT)}  {p.stat().st_size:,} bytes")
    print(write_sums().relative_to(ROOT))
    if zstd is None:
        print("zstd archives skipped: this Python has no compression.zstd (3.14+); gzip archives written", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
