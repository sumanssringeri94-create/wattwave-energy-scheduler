# Testing Summary

Command run: `.\.venv\Scripts\pytest.exe -v`

## Automated Test Suite (16 / 16 Passed)
- **`tests/test_engine.py` (10 tests)**
  - `test_all_asleep_with_users_rejected` — confirms `["SLEEP"]*8` fails area & user coverage checks.
  - `test_anchors_never_sleep_under_smart` — verifies AP2 (`idx=1`) and AP7 (`idx=6`) stay awake across all 96 slots in Normal and Surge modes.
  - `test_extreme_demand_flagged_no_crash` — verifies `500` users/zone flags violations cleanly.
  - `test_deterministic_runs` — verifies identical inputs produce identical outputs.
  - `test_reference_results` (6 parametrized cases) — matches exact reference energy (±0.005 kWh), savings %, and breach slots:
    - Normal: `always_on` 2.498 kWh (0 breaches), `night_timer` 1.992 kWh (32 breaches), `smart` 1.557 kWh (37.7% saved, 0 breaches)
    - Surge: `always_on` 2.518 kWh (0 breaches), `night_timer` 2.011 kWh (32 breaches), `smart` 1.752 kWh (30.4% saved, 1 breach)
- **`tests/test_api.py` (6 tests)**
  - `test_health_and_network` — verifies `/api/health` and `/api/network` structure.
  - `test_run_lifecycle_and_persistence_across_app_restart` — verifies `POST /api/runs`, 96 slots, decision logging, and persistence across recreating `create_app()` on the same temp SQLite DB.
  - `test_auth_required_on_writes` — verifies `401` on missing/wrong `X-API-Key` for runs and decisions.
  - `test_validation_errors_return_422` — verifies `422` for `util_max=5`, unknown JSON fields, blank run name, invalid strategy query, and out-of-range slot/AP/verdict.
  - `test_unknown_run_returns_404` — verifies `404` for run `9999` across all run sub-routes.
  - `test_impossible_qos_still_persists_with_breaches` — verifies impossible settings (`rssi_min=-50, util_max=0.3`) still return `201` with breaches counted.

```text
16 passed, 1 warning in 17.87s
```

## Browser End-to-End Verification
Verified in headless Chromium against `uvicorn backend.main:app`: zero JS console errors, Normal & Exam-night surge runs, slider/AP inspector/Accept decision persistence across reload, friendly `422` inline error banner for `util_max=5`, dark mode toggle, and zero horizontal overflow at `390×844`.
