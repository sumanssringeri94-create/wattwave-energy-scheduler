# Scheduling Logic (`backend/engine.py`)

## Inputs & Outputs
- **Floor**: 60 × 30 m (`200` sample points on a 3 m grid), `8` zones (`15 × 15 m` each), `8` APs (`AP1..AP8`), anchors at indices `1` and `6` (`AP2`, `AP7`, never sleep).
- **Defaults**: `rssi_min = -67.0` dBm, `area_cov_min = 0.95`, `user_cov_min = 0.98`, `util_max = 0.70`, `mbps_per_user = 1.5`, `headroom = 1.15`.
- **Outputs**: Per-slot AP states (`FULL`/`LOW`/`SLEEP`), human-readable reasons, power (W), coverage, utilisation, latency proxy, violations, and daily totals (`energy_kwh`, `violation_slots`, `sleep_ap_hours`).

## Formulas & Tables
- **Path loss**: $\text{RSSI} = 20 - 40 - 35 \log_{10}(\max(1.0, d))$ dBm.
- **Power model** ($u = \min(1.0, \text{util})$):

| State | Base + Load Power | Capacity | Max Users |
|---|---|---|---|
| `FULL` | $12 + 8u$ W | 150 Mbps | 60 |
| `LOW` | $7 + 4u$ W | 70 Mbps | 25 |
| `SLEEP` | $1.5$ W | 0 Mbps | 0 |

- **QoS rules (`evaluate`)**: `area_cov >= area_cov_min`, `user_cov >= user_cov_min`, and for every awake AP: `util <= util_max` and `users <= MAX_USERS[state]`. Latency proxy: `max(5 / (1 - min(u, 0.95)))` ms.

## Greedy Smart Algorithm (`plan_slot` + `simulate`)
1. Forecast demand for slot `s`: `expected[z] = headroom * max(forecast(s), forecast(s+1), seen(s-1))`.
2. Sort APs ascending by `(expected[a], a)` (quietest zones first).
3. For each AP: try `SLEEP` then `LOW` (anchors and 2-slot wake-hold APs skip `SLEEP`). Keep the lowest power state where `evaluate` passes all QoS checks.
4. Score the chosen states against `actual = forecast_users(s, surge)`.

## Worked Example: Slot 8 (`02:00`, Normal Day)
- **Actual demand**: `[0, 0, 2.0, 4.0, 0, 0, 0, 2.0]` (8.0 users in Computer Lab, Library, Student Lounge).
- **Expected with 1.15× headroom**: `[0.0, 0.0, 2.3, 4.6, 0.0, 0.0, 0.0, 2.3]`.
- **Greedy order**: `[AP1, AP2, AP5, AP6, AP7, AP3, AP8, AP4]`.
  - `AP1`, `AP5`, `AP3`, `AP8` enter `SLEEP` (`area 100%, users 100%`).
  - `AP2`, `AP7` (anchors) drop to `LOW`.
  - `AP6` and `AP4` try `SLEEP`, get rejected (`area coverage 94.0% < 95%`), and fall back to `LOW`.
- **Result**: `['SLEEP', 'LOW', 'SLEEP', 'LOW', 'SLEEP', 'LOW', 'LOW', 'SLEEP']` — `34.69 W`, `100%` area/user coverage, `5.73 ms` latency proxy, `0` violations.

## Limitations
- Synthetic demand profiles; no live telemetry.
- Assumed AP power curves; not measured from hardware.
- Smooth path loss with no walls, multipath, or client roaming delay.
- Instant AP wake-up (`hold=2` prevents rapid flapping only after waking).
- `latency_ms` is an M/M/1-style queuing proxy, not measured RTT.
- `LOW` reduces throughput/user capacity while keeping full Tx range.
- Greedy per-slot heuristic is explainable and fast, not guaranteed globally optimal.
