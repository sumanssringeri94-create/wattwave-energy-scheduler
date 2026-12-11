"""Unit tests for the pure WattWave scheduling engine."""
import pytest
from backend.engine import ANCHORS, DEFAULTS, evaluate, simulate


def test_all_asleep_with_users_rejected():
    states = ["SLEEP"] * 8
    users = [10.0] * 8
    res = evaluate(states, users, DEFAULTS)
    assert res["ok"] is False
    assert res["area_cov"] == 0.0
    assert res["user_cov"] == 0.0
    assert any("area coverage" in v for v in res["violations"])
    assert any("user coverage" in v for v in res["violations"])


def test_anchors_never_sleep_under_smart():
    for surge in (False, True):
        out = simulate("smart", surge=surge)
        for slot in out["slots"]:
            for idx in ANCHORS:
                assert slot["states"][idx] != "SLEEP"


def test_extreme_demand_flagged_no_crash():
    users = [500.0] * 8
    res = evaluate(["FULL"] * 8, users, DEFAULTS)
    assert res["ok"] is False
    assert len(res["violations"]) > 0


def test_deterministic_runs():
    run_a = simulate("smart", surge=True)
    run_b = simulate("smart", surge=True)
    assert run_a == run_b


@pytest.mark.parametrize(
    "surge,strategy,expected_kwh,expected_saving_pct,expected_breaches",
    [
        (False, "always_on", 2.498, 0.0, 0),
        (False, "night_timer", 1.992, 20.3, 32),
        (False, "smart", 1.557, 37.7, 0),
        (True, "always_on", 2.518, 0.0, 0),
        (True, "night_timer", 2.011, 20.1, 32),
        (True, "smart", 1.752, 30.4, 1),
    ],
)
def test_reference_results(surge, strategy, expected_kwh, expected_saving_pct, expected_breaches):
    baseline = simulate("always_on", surge=surge)
    out = simulate(strategy, surge=surge)
    assert abs(out["energy_kwh"] - expected_kwh) <= 0.005
    assert out["violation_slots"] == expected_breaches
    saving_pct = (1.0 - out["energy_kwh"] / baseline["energy_kwh"]) * 100.0
    assert abs(saving_pct - expected_saving_pct) <= 0.5
