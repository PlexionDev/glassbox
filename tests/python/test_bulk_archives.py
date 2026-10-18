"""Bulk compressed downloads (D-190, tools/bulk_archives.py): reproducible archives, checksums that match, and a
manifest of every file. Local temporary folders only."""

from __future__ import annotations

import gzip
import hashlib
import io
import json
import tarfile

from tools import bulk_archives as B


def _tree(root):
    (root / "pa").mkdir(parents=True)
    (root / "pa" / "answers.json").write_text('{"a": 1}\n')
    (root / "index.json").write_text("[]\n")
    (root / ".DS_Store").write_text("x")


def test_archives_are_reproducible_and_checksummed(tmp_path):
    src, out1, out2 = tmp_path / "src", tmp_path / "o1", tmp_path / "o2"
    _tree(src)
    a = B.build("set", src, "t1", out1)
    b = B.build("set", src, "t1", out2)
    assert [p.read_bytes() for p in a] == [p.read_bytes() for p in b]  # same input, same bytes
    gz = out1 / "set-t1.tar.gz"
    with tarfile.open(fileobj=io.BytesIO(gzip.decompress(gz.read_bytes()))) as t:
        assert t.getnames() == ["set-t1/index.json", "set-t1/pa/answers.json"]  # sorted, dot files left out
        assert all(m.mtime == 0 and m.uid == 0 for m in t.getmembers())
    man = json.loads((out1 / "set-t1.manifest.json").read_text())
    assert [f["path"] for f in man["files"]] == ["index.json", "pa/answers.json"]
    assert man["archives"]["set-t1.tar.gz"]["sha256"] == hashlib.sha256(gz.read_bytes()).hexdigest()
    if B.zstd is not None:
        zs = out1 / "set-t1.tar.zst"
        assert B.zstd.decompress(zs.read_bytes()) == gzip.decompress(gz.read_bytes())
    assert not (out1 / "set-t1.tar").exists()
    sums = B.write_sums(out1).read_text().splitlines()
    assert f"{hashlib.sha256(gz.read_bytes()).hexdigest()}  set-t1.tar.gz" in sums
