"""No code path under pipeline/ or packages/law/ disables TLS certificate verification (coordinator, 2026-10-18,
after the one inspection connection recorded in pipeline/law/sources.json#ca_leginfo). Patterns are built from parts so
this file does not match itself."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
j = "".join
PATTERNS = [
    re.compile(j([r"verify\s*=\s*", "False"])),
    re.compile(j(["CERT_", "NONE"])),
    re.compile(j([r"check_hostname\s*=\s*", "False"])),
    re.compile(j(["_create_", "unverified_context"])),
    re.compile(j(["reject", "Unauthorized"])),
    re.compile(j(["NODE_TLS_", "REJECT_UNAUTHORIZED"])),
]
SELF = Path(__file__).resolve()


def files():
    for base, exts in ((ROOT / "pipeline", (".py",)), (ROOT / "packages" / "law", (".ts", ".js", ".mjs", ".py", ".json"))):
        for p in base.rglob("*"):
            if p.is_file() and p.suffix in exts and "node_modules" not in p.parts and p.resolve() != SELF:
                yield p


def test_no_code_path_disables_tls_verification():
    hits = [f"{p.relative_to(ROOT)}:{i}: {line.strip()[:80]}" for p in files()
            for i, line in enumerate(p.read_text(errors="ignore").splitlines(), start=1) if any(rx.search(line) for rx in PATTERNS)]
    assert not hits, "TLS verification disabled:\n" + "\n".join(hits)


def test_the_scan_catches_each_pattern():
    samples = [j(["requests.get(u, verify", "=False)"]), j(["ctx.verify_mode = ssl.CERT_", "NONE"]), j(["ctx.check_hostname ", "= False"]),
               j(["ssl._create_", "unverified_context()"]), j(["{ reject", "Unauthorized: false }"]), j(["process.env.NODE_TLS_", "REJECT_UNAUTHORIZED = '0'"])]
    for s in samples:
        assert any(rx.search(s) for rx in PATTERNS), s
