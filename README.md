# WattWave — Energy-Aware Wi-Fi Network Scheduler

> **All traffic, signal, power, and latency data in this prototype is SIMULATED.**

WattWave simulates 24 hours (96 × 15-minute intervals) across an 8-AP, 60 × 30 m campus floor and compares three AP power policies (`always_on`, `night_timer`, and greedy `smart` scheduling) while enforcing coverage, utilisation, and user-capacity QoS limits.

## SDG Track
- **Default track:** **SDG 7 — Affordable and Clean Energy** (cutting idle campus wireless electricity draw without degrading service quality). *Team: please confirm SDG 7 vs SDG 9/13 in `HANDOVER.md` before submission.*

## Stack & Prerequisites
- Python 3.10+ (tested on Python 3.13.7), FastAPI, Uvicorn, Pydantic v2, SQLite (`sqlite3` stdlib), Pytest, HTTPX
- Plain HTML/CSS/JS frontend with vendored Chart.js `4.4.1` (`frontend/vendor/chart.umd.js`) — works offline, no build step

## Quick Setup & Run

```powershell
git clone https://github.com/sumanssringeri94-create/wattwave-energy-scheduler.git
cd wattwave-energy-scheduler
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
python scripts/demo_reset.py
uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/` in your browser.

## Environment Variables (`.env`)
- `OPERATOR_KEY` — API key sent as `X-API-Key` for write endpoints (`POST /api/runs`, `POST /api/runs/{id}/decisions`). Demo default: `demo-operator-key`.
- `DB_PATH` — SQLite file path. Default: `wattwave.db`.

## Database & Seed Data
- Tables (`runs`, `results`, `slots`, `decisions`) are auto-created on startup with `PRAGMA foreign_keys = ON`.
- Run `python scripts/demo_reset.py` anytime to reset `wattwave.db` and seed two baseline runs:
  - **Run #1 — Normal day**: `smart` uses `1.557 kWh` (`37.7%` saving vs `always_on`, `0` QoS breaches)
  - **Run #2 — Exam-night surge**: `smart` uses `1.752 kWh` (`30.4%` saving vs `always_on`, `1` QoS breach at `19:00`)

## Troubleshooting
- **`401 Unauthorized` when clicking Run simulation / Accept:** Check the `Operator key` field in the top bar matches `OPERATOR_KEY` in `.env` (`demo-operator-key`).
- **Port already in use:** Run `uvicorn backend.main:app --port 8088`.
- **Import errors running `pytest`:** Ensure `pytest.ini` is present or run `python -m pytest`.

## Reference Repositories (Ideas Only, No Code Copied)
1. [imec-idlab/6tisch_predictive_algorithm](https://github.com/imec-idlab/6tisch_predictive_algorithm) — Predict next-interval demand before changing power state and correct using observed telemetry (AGPL-3.0; no code copied).
2. [AliAmini93/WSN-Scheduling-with-Reinforcement-Learning](https://github.com/AliAmini93/WSN-Scheduling-with-Reinforcement-Learning) — Separate environment simulation from scheduler policy and benchmark against baselines (MIT; no code copied).
3. [jaisweta-naarrayanan/Energy-Efficient-Routing-Protocol-for-Wireless-Sensor-Networks](https://github.com/jaisweta-naarrayanan/Energy-Efficient-Routing-Protocol-for-Wireless-Sensor-Networks) — Keep key anchor nodes awake while letting redundant neighbours sleep (MIT; no code copied).
