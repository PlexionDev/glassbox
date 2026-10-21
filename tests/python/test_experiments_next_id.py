"""next_id returns max(numeric E-id)+1, not len+1 (ids are not contiguous)."""

from __future__ import annotations

import json

from pipeline import experiments
from pipeline.experiments import next_id


def test_next_id_skips_gaps_and_ignores_count():
    log = {"experiments": [{"id": "E-000"}, {"id": "E-005"}, {"id": "E-173"}, {"id": "X-9"}]}
    assert next_id(log) == "E-174"
    assert next_id({"experiments": []}) == "E-000"


def test_next_id_on_the_real_log_is_unused():
    log = json.loads(experiments.STORE.read_text())
    ids = {e["id"] for e in log["experiments"]}
    assert next_id(log) not in ids
