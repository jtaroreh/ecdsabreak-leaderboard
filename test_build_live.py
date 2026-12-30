#!/usr/bin/env python3
"""Run: python3 -I test_build_live.py"""
import datetime
import importlib.util
import os

spec = importlib.util.spec_from_file_location("build_live", os.path.join(os.path.dirname(os.path.abspath(__file__)), "build_live.py"))
build_live = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build_live)

NOW = datetime.datetime(2026, 12, 30, 17, 0, tzinfo=datetime.timezone.utc)
FAULTS = {"checker_faults": 0, "verification_aborts": 0}

empty = build_live.page({"board_status": "OPEN", "frontier": []}, {"proof_rounds": []}, FAULTS, NOW)
assert "No qualified entries on the Pareto frontier yet." in empty
assert "breakECDSA leaderboard" in empty
assert "ecdsafail" not in empty.lower()

planted = {
    "board_status": "OPEN",
    "t_demand_unit": "T-gates / success",
    "logical_volume_unit": "qubit-ticks / success",
    "frontier": [
        {"candidate_id": "<script>x</script>", "t_demand_normalized": 200.4, "logical_volume_normalized": 1000.0, "p_min": 0.99},
        {"candidate_id": "eval-good", "t_demand_normalized": 100.2, "logical_volume_normalized": 2000.0, "p_min": 0.999999879},
    ],
}
rounds = {
    "proof_rounds": [
        {
            "proof_round_id": 3,
            "state": "PUBLISHED",
            "anchored": {"manifest": {"members": [{"evaluation_id": "eval-good"}]}},
            "outcome": {"tests": {"eval-good": "PASSED"}},
        }
    ]
}
rendered = build_live.page(planted, rounds, {"checker_faults": 1, "verification_aborts": 2}, NOW)
assert "<script>x" not in rendered
assert "eval-good" in rendered
assert rendered.index("eval-good") < rendered.index("&lt;script&gt;x&lt;/script&gt;")
assert "#3 (PUBLISHED)" in rendered
assert "1 / 2" in rendered
assert "./archive/" in rendered
assert "ecdsafail" not in rendered.lower()
assert "logo.png" in rendered
print("PASS: all build_live checks passed.")
