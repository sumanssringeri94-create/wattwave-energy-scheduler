# Architecture & Database Schema

## System Flow

```mermaid
flowchart LR
    Browser["Browser SPA (HTML/CSS/JS + Chart.js)"] -->|GET /api/network, /api/runs, /api/runs/id/slots| API["FastAPI (backend/main.py)"]
    Browser -->|POST /api/runs, /decisions (X-API-Key)| API
    API -->|Calls simulate()| Engine["Pure Engine (backend/engine.py)"]
    API -->|Single-transaction R/W| DB["SQLite (backend/db.py)"]
    API -->|Serves static files at /| Browser
```

- **`backend/engine.py`**: Pure Python scheduling simulation (`AP_XY`, `ANCHORS`, `evaluate`, `plan_slot`, `simulate`). Zero web or SQL imports.
- **`backend/db.py`**: SQLite persistence with `PRAGMA foreign_keys = ON`, parameterized queries, and atomic per-run transactions.
- **`backend/main.py`**: Pydantic v2 request validation (`extra="forbid"`), `X-API-Key` operator check on writes, and static mount of `frontend/`.
- **`frontend/`**: Single-page editorial dashboard (`index.html`, `style.css`, `app.js`, `vendor/chart.umd.js`).

## SQLite Schema

| Table | Columns | Purpose |
|---|---|---|
| `runs` | `id`, `created_at`, `name`, `surge`, `config_json` | Simulation metadata and QoS parameters |
| `results` | `id`, `run_id` (FK), `strategy`, `energy_kwh`, `violation_slots`, `sleep_ap_hours` | Daily summary per strategy |
| `slots` | `id`, `run_id` (FK), `strategy`, `slot`, `users`, `power_w`, `area_cov`, `user_cov`, `latency_ms`, `ok`, `detail_json` | 96 × 15-min telemetry rows per strategy |
| `decisions` | `id`, `run_id` (FK), `slot`, `ap`, `verdict` (`accepted`/`rejected`), `note`, `created_at` | Operator review audit log (does not alter simulations) |
