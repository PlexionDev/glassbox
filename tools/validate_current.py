"""Regenerate the retrospective diagnostic with new, isolated fixture runs."""
import json
import os
from pathlib import Path
import subprocess
import tempfile

from tools import policy_diagnostics, rehearse_offline

ROOT = Path(__file__).resolve().parents[1]


def validate():
    out = ROOT / "outputs"
    out.mkdir(exist_ok=True)
    folder = Path(tempfile.mkdtemp(dir=out, prefix="current-"))
    work = folder / "rehearsal"
    if rehearse_offline.rehearse(False, 2, work=work):
        raise ValueError(f"Fixture runs failed in {work}")
    policy = policy_diagnostics.build(ROOT, work)
    (folder / "policy.json").write_text(json.dumps(policy, indent=2, allow_nan=False) + "\n")
    cmd = ["node", "--import", "./tests/model/no-network.ts"]
    args = dict(cwd=ROOT, env=dict(os.environ, GLASSBOX_OFFLINE="1", GLASSBOX_REHEARSAL=str(work)))
    subprocess.run(cmd + ["--test", "tools/baseline_replay/walk.test.mjs"], check=True, **args)
    # Preserve platform-specific input hashes and run IDs with this invocation.
    result = subprocess.check_output(cmd + ["tools/baseline_replay/walk.mjs"], **args)
    (folder / "history.json").write_bytes(result)
    from tools.current_checks import check
    check(fresh=json.loads(result))
    print("Compared all 18 windows, both CLI trend checks and three fee calculations.")
    print("These are diagnostics only. See", folder.relative_to(ROOT))


if __name__ == "__main__":
    validate()
