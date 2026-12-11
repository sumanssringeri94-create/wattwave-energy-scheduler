# WattWave API Reference

Write endpoints require header `X-API-Key: <OPERATOR_KEY>` (returns `401` if missing/wrong). Unknown fields or out-of-range inputs return `422`. Missing run IDs return `404`.

| Method & Path | Auth | Purpose |
|---|---|---|
| `GET /api/health` | No | Service health check |
| `GET /api/network` | No | AP coordinates, zones, anchors, default QoS |
| `POST /api/runs` | `X-API-Key` | Simulate `always_on`, `night_timer`, `smart` and store |
| `GET /api/runs` | No | List stored runs newest-first with savings |
| `GET /api/runs/{id}` | No | Single run summary with saving percentages |
| `GET /api/runs/{id}/slots?strategy=smart` | No | 96 slot records (`always_on \| night_timer \| smart`) |
| `POST /api/runs/{id}/decisions` | `X-API-Key` | Log `accepted` or `rejected` verdict for an AP/slot |
| `GET /api/runs/{id}/decisions` | No | List operator review decisions for a run |

## Sample Requests & Responses

### `GET /api/health`
```json
{"status": "ok", "simulated": true}
```

### `GET /api/network`
```json
{"simulated": true, "floor": {"width_m": 60, "height_m": 30}, "slots_per_day": 96, "slot_minutes": 15, "anchors": [2, 7], "aps": [{"ap": 1, "label": "AP1", "x": 7.5, "y": 7.5, "anchor": false, "zone": "Classroom A", "kind": "class", "peak_users": 60}]}
```
*(Truncated: returns all 8 APs, `defaults`, `capacity_mbps`, `max_users`, and `strategies`.)*

### `POST /api/runs`
Request:
```json
{"name":"Normal day","surge":false,"rssi_min":-67,"area_cov_min":0.95,"user_cov_min":0.98,"util_max":0.7,"mbps_per_user":1.5,"headroom":1.15}
```
Response (`201`):
```json
{"id": 1, "created_at": "2026-12-11T07:49:25.020163+00:00", "name": "Normal day", "surge": false, "config": {"rssi_min": -67.0, "area_cov_min": 0.95, "user_cov_min": 0.98, "util_max": 0.7, "mbps_per_user": 1.5, "headroom": 1.15}, "results": [{"strategy": "always_on", "energy_kwh": 2.4979, "saving_pct": 0.0, "violation_slots": 0, "sleep_ap_hours": 0.0}, {"strategy": "night_timer", "energy_kwh": 1.9917, "saving_pct": 20.26, "violation_slots": 32, "sleep_ap_hours": 48.0}, {"strategy": "smart", "energy_kwh": 1.5571, "saving_pct": 37.66, "violation_slots": 0, "sleep_ap_hours": 60.0}]}
```

### `GET /api/runs` & `GET /api/runs/1`
`GET /api/runs` returns `{"runs": [...]}` using the same run summary object above; `GET /api/runs/1` returns the single run object.

### `GET /api/runs/1/slots?strategy=smart`
Sample item at slot `8` (`02:00`):
```json
{"slot": 8, "users": 8.0, "power_w": 34.6857, "area_cov": 1.0, "user_cov": 1.0, "latency_ms": 5.7264, "ok": true, "states": ["SLEEP", "LOW", "SLEEP", "LOW", "SLEEP", "LOW", "LOW", "SLEEP"], "reasons": ["SLEEP: all QoS checks pass (area 100%, users 100%)", "..."], "util": [0.0, 0.0206, 0.0, 0.1269, 0.0, 0.0, 0.024, 0.0], "users_per_ap": [0.0, 0.96, 0.0, 5.92, 0.0, 0.0, 1.12, 0.0], "violations": []}
```

### `POST /api/runs/1/decisions` & `GET /api/runs/1/decisions`
Request:
```json
{"slot": 8, "ap": 1, "verdict": "accepted", "note": "Overnight sleep verified"}
```
Response (`201`):
```json
{"id": 1, "run_id": 1, "slot": 8, "ap": 1, "verdict": "accepted", "note": "Overnight sleep verified", "created_at": "2026-12-11T07:49:25.079606+00:00"}
```
`GET /api/runs/1/decisions` returns `{"run_id": 1, "decisions": [...]}`.
