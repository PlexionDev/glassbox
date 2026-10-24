"""Protocol v2 scores beside the D-083 verdict (report only, D-273): one fresh case, from its committed score.json and
pre-registered quantiles; writes validation/retrocasts/<case>/score_v2.json. Never gates."""
import json, math, sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))
from pipeline import protocol_v2 as P
case = sys.argv[1]
d = Path("validation/retrocasts") / case
pre, sc = json.loads((d / "prereg.json").read_text()), json.loads((d / "score.json").read_text())
qq = pre["forecast_quantiles"]
q = {0.1: qq["p10"], 0.25: qq["p25"], 0.5: qq["p50"], 0.75: qq["p75"], 0.9: qq["p90"]}
y = sc["actual"]
w = P.wis(y, q)
out = {"case_id": case, "experiment": pre["registration_v2"]["experiment"], "role": "report only, beside the D-083 verdict (D-273; registration_v2 gate report_only)",
       "protocol": P.PROTOCOL_PATH, "protocol_sha256": P.protocol_sha256(), "actual": y,
       "wis_log": {k: round(v, 4) for k, v in w.items()}, "interval_score_80_log": round(P.interval_score_80_log(y, q[0.1], q[0.9]), 4),
       "median_log_error": round(math.log((y + 1) / (q[0.5] + 1)), 4), "inside_80": q[0.1] <= y <= q[0.9], "inside_50": q[0.25] <= y <= q[0.75],
       "below_p10": y < q[0.1], "above_p90": y > q[0.9],
       "v2_result": "INSUFFICIENT EVIDENCE as a scoreboard verdict (one held-out episode; the reform-episode minimum is 8): the D-083 rule decides",
       "score_file": str(d / "score.json")}
(d / "score_v2.json").write_text(json.dumps(out, indent=1) + "\n")
print(json.dumps(out, indent=1))
