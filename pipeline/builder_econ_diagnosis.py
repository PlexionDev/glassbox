"""Builder economics: ranking diagnosis on development data (D-314 finding (c)). DIAGNOSTIC, DEVELOPMENT DATA, NOT A TEST.

What:   Over the PA counties of the G0 rerun (validation/builder_econ/g0_after_r3_d311.json; 35 with 2-4 permits in the
        latest three years, 19 without), does the rebuilt layer's best 2-4 margin rank counties that built 2-4 unit
        buildings above those that did not better than county size alone?
          - AUC of the best margin at the central draw (a county with no margin ranks lowest, ties at half);
          - AUC of log housing units (ACS 2020-2024, data/processed/acs5_housing.parquet);
          - logistic fits built ~ log units, and built ~ log units + margin (no margin set to the lowest observed margin),
            and the likelihood-ratio test of the margin (1 degree of freedom).
        It reproduces the read-only diagnosis's figures (scratch probe of 2026-10-26). PA permits were read in P1 and G0;
        no test-window outcome and no BPS place row is read. Nothing here is a registered score.
Output: validation/builder_econ/diagnosis_ranking.json
Run:    uv run --frozen python -m pipeline.builder_econ_diagnosis
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import polars as pl

ROOT = Path(__file__).resolve().parent.parent
G0 = ROOT / "validation/builder_econ/g0_after_r3_d311.json"
OUT = ROOT / "validation/builder_econ/diagnosis_ranking.json"


def auc(score: list[float], y: list[int]) -> float:
    pos = [s for s, t in zip(score, y) if t]
    neg = [s for s, t in zip(score, y) if not t]
    wins = sum((p > n) + 0.5 * (p == n) for p in pos for n in neg)
    return wins / (len(pos) * len(neg))


def logit_fit(X: list[list[float]], y: list[int]) -> tuple[list[float], float]:
    """Logistic regression by Newton-Raphson; returns coefficients and the log-likelihood."""
    k = len(X[0])
    b = [0.0] * k
    for _ in range(100):
        g = [0.0] * k
        h = [[0.0] * k for _ in range(k)]
        for xi, yi in zip(X, y):
            z = sum(bj * xj for bj, xj in zip(b, xi))
            p = 1 / (1 + math.exp(-z))
            for a in range(k):
                g[a] += (yi - p) * xi[a]
                for c in range(k):
                    h[a][c] += p * (1 - p) * xi[a] * xi[c]
        step = _solve(h, g)
        b = [bj + sj for bj, sj in zip(b, step)]
        if max(abs(s) for s in step) < 1e-10:
            break
    ll = 0.0
    for xi, yi in zip(X, y):
        p = 1 / (1 + math.exp(-sum(bj * xj for bj, xj in zip(b, xi))))
        ll += math.log(p if yi else 1 - p)
    return b, ll


def _solve(A: list[list[float]], v: list[float]) -> list[float]:
    n = len(v)
    M = [row[:] + [v[i]] for i, row in enumerate(A)]
    for i in range(n):
        piv = max(range(i, n), key=lambda r: abs(M[r][i]))
        M[i], M[piv] = M[piv], M[i]
        for r in range(n):
            if r != i:
                f = M[r][i] / M[i][i]
                M[r] = [a - f * c for a, c in zip(M[r], M[i])]
    return [M[i][n] / M[i][i] for i in range(n)]


def main() -> int:
    g0 = json.loads(G0.read_text())
    rows = g0["cases"]["pa_2025"]["counties"]
    acs = pl.read_parquet(ROOT / "data/processed/acs5_housing.parquet").filter(pl.col("summary_level") == "050")
    hu = dict(zip(acs["geoid"].to_list(), acs["housing_units"].to_list()))
    y = [int(r["with_2_4_permits"]) for r in rows]
    m = [r["best_margin_central"] for r in rows]
    floor = min(x for x in m if x is not None)
    margin = [x if x is not None else floor for x in m]
    size = [math.log(hu[r["geoid"]]) for r in rows]
    _, ll0 = logit_fit([[1.0, s] for s in size], y)
    b1, ll1 = logit_fit([[1.0, s, mm] for s, mm in zip(size, margin)], y)
    lr = 2 * (ll1 - ll0)
    out = {
        "label": "diagnostic, development data, not a test (D-314 finding (c)); PA counties of the G0 rerun under D-311",
        "made_by": "pipeline/builder_econ_diagnosis.py", "source": "validation/builder_econ/g0_after_r3_d311.json; data/processed/acs5_housing.parquet (ACS 2020-2024 housing units)",
        "counties": len(rows), "with_2_4_permits": sum(y), "without": len(y) - sum(y),
        "auc_best_margin": auc(margin, y), "auc_log_housing_units": auc(size, y),
        "logit_size_only_loglik": ll0, "logit_size_plus_margin_loglik": ll1, "margin_coefficient": b1[2],
        "lr_statistic": lr, "lr_p_value": math.erfc(math.sqrt(max(lr, 0) / 2)),
        "no_margin_rule": "a county with no margin takes the lowest observed best margin",
        "finding": "on development data, the layer's ranking adds nothing measurable beyond county size",
    }
    OUT.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({k: out[k] for k in ("auc_best_margin", "auc_log_housing_units", "lr_p_value")}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
