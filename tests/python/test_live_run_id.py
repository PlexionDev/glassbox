"""D-424: a --live run has its own run ID and a reproduce command that names --live; a run file's command also names
--sensitivity skip and the lever-grid key when the run used them (source-level checks; the regeneration record shows the
run files byte for byte)."""

from pathlib import Path

SRC = (Path(__file__).resolve().parents[2] / "cli/run.ts").read_text()


def test_live_enters_the_run_id_only_when_given():
    assert 'if (values.live) runId.update("live|");' in SRC


def test_the_command_names_live_skip_and_the_grid_key():
    assert 'const modeFlags = (values.live ? " --live" : "") + (SENS_MODE === "skip" ? " --sensitivity skip" : "");' in SRC
    assert "GLASSBOX_GRID_KEY=${process.env.GLASSBOX_GRID_KEY} " in SRC
    for branch in ("pipeline.retrocast build", "make data FIXTURES=1", "make data-live"):
        line = next(x for x in SRC.splitlines() if branch in x and "node cli/run.ts --state ${stateFips}" in x)
        assert "${envPrefix}node cli/run.ts" in line and "${drawFlags}${modeFlags}${ovFlag}" in line
