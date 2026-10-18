"""E-136 (D-176): homeowners-insurance trend by state (pipeline/insurance_trend.py), on synthetic aggregates."""

import math
import random
import zipfile

from pipeline import insurance_trend as it


def _row(mean, n=1000, rep_noise=0.0, seed=0):
    random.seed(seed)
    r = {"n": n, "s0": mean * 1000.0, "w0": 1000.0}
    for k in range(1, it.REPS + 1):
        m = mean * math.exp(random.gauss(0, rep_noise))
        r[f"s_WGTP{k}"], r[f"w_WGTP{k}"] = m * 1000.0, 1000.0
    return r


def test_log_ratio_and_replicate_se():
    y, se = it.log_ratio(_row(1000.0), _row(1200.0))
    assert abs(y - math.log(1.2)) < 1e-12 and se == 0.0
    _, se2 = it.log_ratio(_row(1000.0, rep_noise=0.01, seed=1), _row(1200.0, rep_noise=0.01, seed=2))
    assert 0.005 < se2 < 0.05  # 4/80 x sum of squares, two independent years


def test_pool_shrinks_noisy_states_more():
    rows = {f"{i:02d}": (0.15 + 0.02 * ((i % 5) - 2), 0.01) for i in range(1, 40)}
    rows["90"] = (0.40, 0.01)  # precise outlier keeps most of its own growth
    rows["91"] = (0.40, 0.30)  # noisy outlier is pulled to the pool
    p = it.pool(rows)
    assert p["tau2"] >= it.TAU2_FLOOR
    assert p["post"]["90"]["weight"] > 0.5 > p["post"]["91"]["weight"]
    assert p["post"]["91"]["mean"] < p["post"]["90"]["mean"]
    assert abs(p["post"]["91"]["mean"] - p["mu"]) < abs(0.40 - p["mu"])


def test_state_means_universe_and_nominal_check(tmp_path):
    reps = ",".join(f"WGTP{k}" for k in range(1, it.REPS + 1))
    head = f"RT,SERIALNO,STATE,ADJHSG,WGTP,TYPEHUGQ,TEN,BLD,INSP,{reps}\n"
    def line(st, ten, bld, insp, w=10, typ=1):
        return f"H,1,{st},1000000,{w},{typ},{ten},{bld:02d},{insp}," + ",".join([str(w)] * it.REPS) + "\n"
    body = (line("42", 1, 2, 1000) + line("42", 2, 2, 2000) + line("42", 3, 2, 9999)  # renter: out
            + line("42", 1, 3, 9999) + line("42", 1, 2, 0) + line("42", 1, 2, 9999, typ=2)  # attached, no premium, group quarters: out
            + line("33", 1, 2, 1500))
    path = tmp_path / "csv_hus_2024.zip"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("psam_husa.csv", head + body)
    df = {r["state"]: r for r in it.state_means(path).iter_rows(named=True)}
    assert df["42"]["n"] == 2 and abs(df["42"]["s0"] / df["42"]["w0"] - 1500) < 1e-9
    assert df["00"]["n"] == 3 and abs(df["00"]["s0"] / df["00"]["w0"] - 1500) < 1e-9
    bad = tmp_path / "csv_hus_bad.zip"
    with zipfile.ZipFile(bad, "w") as z:
        z.writestr("psam_husa.csv", head + line("42", 1, 2, 1000).replace("1000000", "1031000"))
    try:
        it.state_means(bad)
    except SystemExit as e:
        assert "ADJHSG" in str(e)
    else:
        raise AssertionError("a file with ADJHSG != 1000000 must be refused")
