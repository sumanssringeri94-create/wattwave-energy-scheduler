# AI Use & Attribution Disclosure

## Tool Roles
- **Claude** authored `BUILD_INSTRUCTIONS.md` (architecture, rules, reference table) and the exact core scheduling engine code in `backend/engine.py`.
- **Antigravity** implemented the remaining application components, tests, frontend, and documentation from those instructions:
  - Database persistence (`backend/db.py`)
  - FastAPI backend & validation (`backend/main.py`)
  - Single-page frontend (`frontend/index.html`, `frontend/style.css`, `frontend/app.js`)
  - Test suites (`tests/test_engine.py`, `tests/test_api.py`), seed script (`scripts/demo_reset.py`), and docs (`README.md`, `docs/*`, `HANDOVER.md`)

## Reference Repositories Disclosed (Conceptual Inspiration Only — Zero Code Copied)
1. `imec-idlab/6tisch_predictive_algorithm` (AGPL-3.0) — predictive look-ahead + observed telemetry feedback concept.
2. `AliAmini93/WSN-Scheduling-with-Reinforcement-Learning` (MIT) — separating environment model from scheduling policy and benchmarking against baselines.
3. `jaisweta-naarrayanan/Energy-Efficient-Routing-Protocol-for-Wireless-Sensor-Networks` (MIT) — sleeping redundant neighbours while keeping anchor nodes awake.
