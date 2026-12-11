# WattWave Understanding Pack (`docs/EXPLAIN.md`)

> Written for team members presenting WattWave who did not write the code. Every line number, symbol, and output below matches the actual files in this repository. **All traffic, signal, power, and latency data is SIMULATED.**

---

## 1. Plain-English Summary (10 Lines)

1. Campus Wi-Fi access points (APs) normally run at full power 24/7, even at 03:00 when classrooms and cafeterias are empty.
2. Turning everything off on a fixed night timer saves power, but leaves late-night library and computer-lab users disconnected.
3. WattWave models a 60 × 30 metre campus floor with 8 zones and 8 APs across 96 intervals of 15 minutes (one full day).
4. For each 15-minute slot, the **Smart** scheduler predicts near-term user demand using current, next, and previous slot activity plus a safety margin (`headroom`).
5. Starting from the quietest rooms first, it tries putting an AP into `SLEEP` (1.5 W) or `LOW` (7–11 W) instead of `FULL` (12–20 W).
6. Before keeping any power reduction, it simulates all 200 floor sample points to verify signal strength, area coverage, user coverage, AP throughput utilisation, and user-count limits.
7. Two designated anchor APs (`AP2` and `AP7`) never sleep so baseline floor coverage stays intact; newly woken APs stay awake for 2 extra slots to avoid flickering.
8. Under normal campus demand, Smart cuts daily electricity from `2.498 kWh` to `1.557 kWh` (`37.7%` saved) with `0` service breaches (vs `32` breaches on a fixed night timer).
9. Under an unplanned exam-night surge at 19:00, Smart reacts after one 15-minute slot, saving `30.4%` with only `1` brief breach while keeping everything logged in SQLite.
10. The dashboard lets operators inspect every 15-minute map state, test custom QoS settings, and log Accept/Reject reviews without needing external cloud services.

---

## 2. Line-by-Line Walkthrough of `backend/engine.py`

### Constants & Floor Model (Lines 1–29)
- **Lines 1–2**: Module docstring warning that there are zero web/DB imports and all values are simulated; imports `math`.
- **Line 4 (`AP_XY`)**: Places 8 APs in two rows (`y = 7.5 m` and `y = 22.5 m`) and four columns (`x = 7.5, 22.5, 37.5, 52.5 m`) — the exact centre of each 15 × 15 m zone on the 60 × 30 m floor.
- **Line 5 (`ANCHORS = {1, 6}`)**: 0-based indices for `AP2` (Classroom B) and `AP7` (Seminar Hall). Anchors are allowed to step down to `LOW` power, **never** `SLEEP`, ensuring baseline connectivity across both sides of the building.
- **Line 6 (`POINTS`)**: Creates a uniform 20 × 10 grid (`200` sample points, 3 m spacing at centres `1.5, 4.5, ..., 58.5` m and `1.5, 4.5, ..., 28.5` m) to measure spatial Wi-Fi coverage.
- **Line 7 (`ZONE_OF`)**: Maps each of the 200 sample points to zone `0..7` (`25` points per zone).
- **Lines 8–10 (`ZONES`)**: Defines each room's `(name, profile_kind, peak_users)`, e.g., `("Classroom A", "class", 60)`, `("Library", "library", 50)`.
- **Lines 11–19 (`PROFILES`)**: Stepwise daily occupancy curves `(from_hour, fraction_of_peak)` for the 7 room types (e.g., `library` keeps `8%` at midnight, `90%` at 16:00, `50%` at 21:00; `cafe` spikes to `100%` at 12:00).
- **Lines 20–21 (`DEFAULTS`)**: Default Quality-of-Service thresholds: minimum signal `-67.0 dBm`, `95%` floor area coverage, `98%` user coverage, max `70%` AP airtime/capacity utilisation, `1.5 Mbps` per user, and `1.15` (15%) forecast headroom.
- **Lines 22–23 (`CAPACITY`, `MAX_USERS`)**: `FULL` provides `150.0 Mbps` and `60` users; `LOW` provides `70.0 Mbps` and `25` users (`SLEEP` provides `0`).
- **Lines 25–29 (`rssi`, `RSSI`)**: Log-distance indoor path-loss formula `20 - 40 - 35 * log10(max(1.0, distance))`. `20 dBm` transmit power minus `40 dB` 1 m reference loss minus `35 * log10(d)` (path-loss exponent 3.5). `RSSI[i][a]` precomputes this 200 × 8 signal matrix once at import time.

### Power & Demand Functions (Lines 31–46)
- **Lines 31–33 (`power_w`)**: Computes instantaneous AP power in Watts: `1.5 W` in `SLEEP`, `7 + 4*u W` in `LOW` (`7–11 W`), and `12 + 8*u W` in `FULL` (`12–20 W`), where `u = min(1.0, util)`.
- **Lines 35–46 (`forecast_users`)**: Given slot `0..95` (`hour = (slot % 96) / 4`), looks up the latest active profile fraction per zone and multiplies by peak users. When `surge=True`, overrides `Classroom A` (`z=0`) and `Library` (`z=3`) between `19:00` and `23:00` (`19 <= hour < 23`) to `90%` (`0.9`) occupancy to simulate unplanned evening exam revision.

### QoS Evaluator (Lines 48–76)
- **Lines 48–50 (`evaluate`)**: Initializes per-AP load (`Mbps`) and user counts, identifies `awake` AP indices (`states[a] != "SLEEP"`).
- **Lines 51–59**: Loops over all 200 points. Each zone's users are distributed evenly across its 25 points (`w = users[z] / 25`). Finds the awake AP with highest `RSSI[i][a]`. If `RSSI[i][best] >= cfg["rssi_min"]`, that point and its users `w` count as covered and attach to `best` AP (`count[best] += w`, `load[best] += w * mbps_per_user`).
- **Lines 60–61**: Computes `util[a] = load[a] / CAPACITY[state]` for awake APs, `area_cov = area / 200`, and `user_cov = covered / total`.
- **Lines 62–71**: Records violation strings if `area_cov < area_cov_min`, `user_cov < user_cov_min`, or any awake AP exceeds `util_max` or `MAX_USERS[state]`.
- **Lines 72–76**: Computes an **M/M/1-style latency proxy** `max(5 / (1 - min(u, 0.95)))` (at `0%` load = `5 ms`; capped denominator at `u=0.95` -> `100 ms` so it never divides by zero) and returns the full telemetry dictionary including total `power_w`.

### Greedy Planner & 24-Hour Simulator (Lines 78–121)
- **Lines 78–96 (`plan_slot`)**: Starts with all 8 APs at `"FULL"`. Visits APs sorted ascending by `(users[i], i)` (lowest-demand zones first). For anchors or `locked` APs, only tries `["LOW"]`; otherwise tries `["SLEEP", "LOW"]`. Runs `evaluate(trial, users, cfg)`. The first lower-power state with `result["ok"] == True` is kept, and a human-readable `reasons[a]` string records why it passed (and why `SLEEP` was rejected if it fell back to `LOW`).
- **Lines 98–121 (`simulate`)**: Runs 96 slots (`0..95`):
  - `actual = forecast_users(s, surge)` is the real demand scored at line 112.
  - `always_on` keeps all 8 APs `FULL`; `night_timer` sleeps non-anchors outside `06:00–22:00` (`6 <= s / 4 < 22`).
  - `smart` (lines 108–111) builds `expected` **without peeking at future surge**: it takes `max(now, nxt, seen)` where `now` and `nxt` use the *baseline* forecast (`surge=False`) and `seen` is last slot's *observed* actual demand (`forecast_users(s - 1, surge)`), multiplied by `headroom` (`1.15`). That is why an unplanned 19:00 surge causes `1` breach at slot 76 (`19:00`) before `seen` catches up at slot 77 (`19:15`)!
  - **Lines 113–115 (Hold timer)**: If an AP woke up from `SLEEP` in this slot, `hold[a] = 2` forces it to stay awake (`FULL` or `LOW`, not `SLEEP`) for the next 2 slots to prevent rapid sleep/wake oscillation.
  - **Lines 117–121**: Converts `power_w` over 15 minutes (`0.25 h`) to kWh (`power_w * 0.25 / 1000`), counts `violation_slots`, sums `sleep_ap_hours`, and returns all 96 slot objects.

---

## 3. Worked Example: Slot 8 (`02:00`, Normal Day, `smart`)

Running `engine.simulate("smart", surge=False)` at `slot = 8` (`8 / 4 = 2.00`, i.e., `02:00`):
1. **Actual demand (`actual`)**: `[0, 0, 2.0, 4.0, 0, 0, 0, 2.0]` (8.0 users total: 2 in Computer Lab, 4 in Library, 2 in Student Lounge).
2. **Expected demand (`1.15 * max(now, nxt, seen)`)**: `[0.0, 0.0, 2.3, 4.6, 0.0, 0.0, 0.0, 2.3]`.
3. **Greedy visit order (`sorted` by `(expected[i], i)`)**: `AP1 (0)`, `AP2 (1)`, `AP5 (4)`, `AP6 (5)`, `AP7 (6)`, `AP3 (2)`, `AP8 (7)`, `AP4 (3)`.
   - `AP1` -> `SLEEP` passes (`area 100%, users 100%`).
   - `AP2` (Anchor) -> skips `SLEEP`, `LOW` passes (`area 100%, users 100%`).
   - `AP5` -> `SLEEP` passes (`area 100%, users 100%`).
   - `AP6` -> `SLEEP` **rejected** (`area coverage 94.0%` < `95%`), falls back to `LOW` (`area 100%, users 100%`).
   - `AP7` (Anchor) -> skips `SLEEP`, `LOW` passes (`area 100%, users 100%`).
   - `AP3` -> `SLEEP` passes (`area 100%, users 100%`).
   - `AP8` -> `SLEEP` passes (`area 100%, users 100%`).
   - `AP4` -> `SLEEP` **rejected** (`area coverage 94.0%`), falls back to `LOW` (`area 100%, users 100%`).
4. **Final slot 8 output**:
   - States: `['SLEEP', 'LOW', 'SLEEP', 'LOW', 'SLEEP', 'LOW', 'LOW', 'SLEEP']`
   - Power draw: `34.69 W` (vs `96.4 W` for `always_on`)
   - Coverage & latency: `area_cov = 100.0%`, `user_cov = 100.0%`, `latency_ms = 5.73 ms`, `ok = True`
   - Users served by awake APs: `AP2 = 0.96`, `AP4 = 5.92`, `AP7 = 1.12`.

---

## 4. End-to-End Request Trace ("Run simulation")

1. **User clicks `"Run simulation"`** in `frontend/index.html` (`#run-btn`).
2. **`frontend/app.js` (`runSimulation()`)** hides old error banners, reads the scenario (`state.surge`), run label (`#run-name`), and 6 QoS inputs, checks they are finite numbers, shows skeleton loaders (`setLoading(true)`), and sends `fetch("/api/runs", { method: "POST", headers: { "X-API-Key": ... }, body: JSON.stringify(payload) })`.
3. **`backend/main.py` (`create_run`)**:
   - `require_operator` verifies `X-API-Key` against `OPERATOR_KEY` using `secrets.compare_digest` (or raises HTTP `401`).
   - `RunCreateRequest` validates all fields and rejects unknown keys (`extra="forbid"`, raising HTTP `422` if invalid).
   - Calls `engine.simulate(strategy, surge=payload.surge, cfg=cfg)` for `always_on`, `night_timer`, and `smart`.
4. **`backend/db.py` (`save_run`)** opens a SQLite connection with `PRAGMA foreign_keys = ON` and inserts `1` row into `runs`, `3` rows into `results`, and `288` rows (`3 × 96`) into `slots` inside a single atomic transaction (`with conn:`), returning `run_id`.
5. **`POST /api/runs` returns HTTP `201`** with the run summary + saving percentages; if it failed with `401`/`422`, `app.js` translates the error into a human-friendly inline `#error-banner` (never raw JSON).
6. **`app.js` (`loadRun`)** fetches `/api/runs/{id}`, `/slots` for all 3 strategies, and `/decisions`, saves `wattwave_last_run_id` in `localStorage`, animates the 4 stat cards, renders both vendored Chart.js canvases (`#power-chart`, `#users-chart`), updates the 60 × 30 SVG floor map, and populates the Trade-offs panel.

---

## 5. Demo Script (3–4 Minutes) & 15 Judge Q&A

### 3–4 Minute Live Demo Script
- **0:00–0:40 (Problem & Framing)**: Point to the top bar (`SIMULATED DATA` badge) and hero headline. Explain that campus APs run 24/7 at full power, wasting electricity overnight, while naive night timers break connectivity for late-night students.
- **0:40–1:40 (Normal Day Run)**: Select `Normal day` and click **Run simulation**. Point to the 4 animated stat cards: `1.557 kWh`, `37.7%` energy saved vs `always_on`, `0 / 96` QoS breaches, and `60.0` AP-hours asleep. Show the 3 comparison cards (`night_timer` saves only `20.3%` and causes `32` breaches!) and the 24-hour Power & Users charts.
- **1:40–2:30 (Floor Map & Operator Review)**: Scrub the floor map slider to `02:00` (Slot 8). Point out `AP2` and `AP7` marked `ANCHOR` staying in `LOW` while quiet zones `SLEEP`. Click `AP1` to show the plain-English reason, click **Accept** (note that it logs an audit record in SQLite without altering the simulation), and hit **F5** to prove SQLite persistence across browser refresh.
- **2:30–3:15 (Exam-Night Surge & Trade-Offs)**: Switch scenario to **Exam-night surge** and click **Run simulation**. Show that `smart` still saves `30.4%` (`1.752 kWh`), and point to the Trade-offs panel showing the single `19:00` breach (`AP1 utilisation 122%; AP1 has 57 users`) — demonstrating how the predictive scheduler reacts in 15 minutes when an unplanned surge hits.
- **3:15–3:45 (Validation & Close)**: Open **Advanced QoS constraints**, type `5` for Max AP utilisation, click **Run simulation** to show server-side `422` validation with a clean error banner, and close on our model limitations and SDG 7 energy impact.

### 15 Likely Judge Questions & Short Answers
1. **Is this real campus Wi-Fi telemetry?** No — every traffic curve, RSSI number, wattage, and latency figure is explicitly simulated and labelled `SIMULATED` across the UI and docs.
2. **Why not use Reinforcement Learning (RL)?** RL requires training runs, reward tuning, and behaves like a black box; a deterministic greedy per-slot rule engine runs in milliseconds and prints an exact human-readable reason for every AP state.
3. **Why do AP2 and AP7 never sleep?** They are structural anchors (`ANCHORS = {1, 6}`) covering the central corridor/wings so basic floor coverage and rapid handoff remain guaranteed.
4. **Why did Exam-night surge have 1 breach at 19:00?** `simulate` plans slot 76 (`19:00`) from the baseline forecast (`surge=False`) plus last slot's observed traffic (`18:45`, still normal). Once the 19:00 surge is observed, slot 77 (`19:15`) immediately wakes APs and eliminates breaches.
5. **What happens if QoS constraints are impossible even at FULL power?** `POST /api/runs` still saves and returns the run with all violated slots counted (`violation_slots > 0`) so operators see the warning instead of crashing.
6. **How does `LOW` power differ from `SLEEP`?** `SLEEP` drops draw to `1.5 W` with `0` capacity/coverage; `LOW` cuts throughput capacity (`150 -> 70 Mbps`, `60 -> 25` users) and power (`12–20 W -> 7–11 W`) while retaining full transmission range.
7. **Why is there a 2-slot hold timer after waking?** Without `hold = 2`, a borderline user count could make an AP flap between `SLEEP` and `LOW` every 15 minutes; holding it awake for 30 minutes stabilizes the network.
8. **How is latency calculated?** It is an M/M/1 queuing proxy `5 / (1 - min(u, 0.95))` ms — `5 ms` idle rising to `100 ms` at `95%+` utilisation — not a live ICMP ping.
9. **What stops an AP from sleeping if its own room has 0 users?** `evaluate` checks all 200 floor points; if sleeping that AP drops total floor area coverage below `95%` (like `AP4` and `AP6` at 02:00), `SLEEP` is rejected.
10. **Does clicking Accept/Reject change the schedule?** No — `decisions` is strictly an operator review audit log in SQLite, clearly stated in the UI.
11. **What security checks exist on the API?** All write routes (`POST /api/runs`, `POST /api/runs/{id}/decisions`) require `X-API-Key` verified with `secrets.compare_digest` (`401` on failure), and Pydantic `extra="forbid"` rejects unknown fields (`422`).
12. **What happens if the server restarts?** Everything (`runs`, `results`, `slots`, `decisions`) lives in SQLite (`wattwave.db`) with foreign keys enabled, verified by automated restart tests.
13. **Does it need internet access to run?** No — Chart.js `4.4.1` is vendored locally (`frontend/vendor/chart.umd.js`) and typography uses the local system font stack.
14. **What are the biggest physical assumptions you simplified?** No walls/attenuation in the log-distance path loss, uniform user distribution inside each 15 × 15 m zone, instant wake-up latency, and assumed AP power curves.
15. **How would you take this from prototype to a real campus pilot?** Replace `forecast_users` with live SNMP/controller client counts, calibrate per-AP RSSI maps on-site, and integrate controller API hooks with a 60-second wake-up buffer.

---

## 6. Five Files to Read First (In Order)

1. [`backend/engine.py`](file:///d:/wattwave/backend/engine.py) — The entire 121-line pure scheduling model, formulas, and greedy planner.
2. [`backend/db.py`](file:///d:/wattwave/backend/db.py) — SQLite schema, foreign keys, and single-transaction run storage.
3. [`backend/main.py`](file:///d:/wattwave/backend/main.py) — FastAPI endpoints, Pydantic validation bounds, and `X-API-Key` auth.
4. [`frontend/app.js`](file:///d:/wattwave/frontend/app.js) — How user actions, charts, the SVG floor map, and error banners wire to the API.
5. [`tests/test_engine.py`](file:///d:/wattwave/tests/test_engine.py) — Reference numbers and invariants proving the engine behaves deterministically.
