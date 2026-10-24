# Post-freeze bug list (model-freeze-3)

These are genuine bugs found after the model-freeze-3 tag (D-233 rule: after the tag, only bug fixes change the code). Each is fixed later on its own commit, with its evidence and golden diff. None changes a model number.

| # | Found | Bug | Effect at the freeze | Fix (to do) |
|---|---|---|---|---|
| 1 | 2026-10-24, staging the pre-registrations (D-280) | `pipeline/prereg_fresh.py` `run` (modes run and stage) never creates its work folder `outputs/prereg_fresh/<tag>/` before `_default_prereg` opens `prereg_<case>.log` there, so the first attempt stops with FileNotFoundError. The synthetic tests pass because the synthetic prereg creates the folder itself. | The first stage attempt stopped before any model run: no forecast, log or file was written. The folder was created by hand (`mkdir -p outputs/prereg_fresh/model-freeze-3`) and staging was run once. The approved manifest 7e73176a… came from that run. Paul approved it (A9), and publish ran no model. | Create the folder (`work.mkdir(parents=True, exist_ok=True)`) before the first `prereg_fn` call. Add a test that runs `run` with a `prereg_fn` that opens its log the way `_default_prereg` does. |
