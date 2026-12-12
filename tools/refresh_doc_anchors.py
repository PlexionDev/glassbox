"""Refresh hand-written R14 anchors from the files they cite (D-488 (sigma lane)).

What:   For docs/MODEL_AND_ASSUMPTIONS.md and docs/MODEL_ASSUMPTIONS_OVERVIEW.md (or the files given), every
        <span class="n"> anchor whose shown text no longer matches its source under its rule (tools/brief_check.py
        check_rule) is rewritten from the source value, formatted under the same rule; the rewritten text must then pass
        check_rule, or the anchor is left as it is and reported. Only the numbers inside failing anchors change.
Why:    After a regeneration the published runs move, and the hand-written documents cite them; retyping each figure by
        hand is how the version 6 lane did it, and a typed figure can be wrong.
Usage:  uv run --frozen python tools/refresh_doc_anchors.py [files...]
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from brief_check import check_rule, pointer_get  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
ANCHOR = re.compile(r'(<span class="n" data-src="(?P<src>[a-z0-9_]+)" data-path="(?P<path>[^"]*)" data-rule="(?P<rule>[a-z0-9_]+)"'
                    r'(?: data-path2="(?P<path2>[^"]*)")?(?: data-dp="(?P<dp>\d+)")?>)(?P<text>[^<]*)(</span>)')
HEAD = re.compile(r"glassbox-sources: (\{.*?\})")


def sig(v: float, n: int) -> float:
    return float(f"{v:.{n}g}")


def fmt(rule: str, v, dp: int, old: str) -> list[str]:
    neg = v < 0
    a = abs(v)
    out = []
    if rule == "int":
        out.append(f"{round(a):,}")
    elif rule in ("sig2", "sig3"):
        s = sig(a, int(rule[-1]))
        out += [f"{s:,.0f}"] if s >= 100 else [f"{s:g}", f"{s:.1f}", f"{s:.2f}", f"{s:.3f}"]
    elif rule in ("dp1", "dp2"):
        out.append(f"{a:,.{int(rule[-1])}f}")
    elif rule == "pct":
        out.append(f"{100 * a:.{dp}f}%")
    elif rule == "exact":
        out.append(str(v))
    minus = "−" if "−" in old or not old.startswith("-") else "-"
    return [(minus if neg else "") + x for x in out]


def main(files: list[str]) -> int:
    bad = 0
    for f in files or ["docs/MODEL_AND_ASSUMPTIONS.md", "docs/MODEL_ASSUMPTIONS_OVERVIEW.md"]:
        p = ROOT / f
        s = p.read_text()
        srcs = json.loads(HEAD.search(s).group(1))
        cache: dict = {}

        def val(src, ptr):
            if src not in cache:
                cache[src] = json.loads((ROOT / srcs[src]).read_text())
            return pointer_get(cache[src], ptr)

        n = 0

        def sub(m):
            nonlocal n, bad
            rule, dp, text = m["rule"], int(m["dp"] or 0), m["text"]
            v = val(m["src"], m["path"])
            v2 = val(m["src"], m["path2"]) if m["path2"] else None
            if check_rule(rule, text, v, v2, m["path"], dp) is None:
                return m.group(0)
            for t in fmt(rule, v, dp, text):
                if check_rule(rule, t, v, v2, m["path"], dp) is None:
                    n += 1
                    print(f"{f}: {m['src']}{m['path']}: {text} -> {t}")
                    return m.group(1) + t + m.group(len(m.groups()) + 0)
            bad += 1
            print(f"{f}: {m['src']}{m['path']}: {text} could not be refreshed (value {v})")
            return m.group(0)

        s2 = ANCHOR.sub(sub, s)
        if n:
            p.write_text(s2)
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
