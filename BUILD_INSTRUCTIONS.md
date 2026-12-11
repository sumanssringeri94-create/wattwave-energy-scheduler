# BUILD INSTRUCTIONS: Energy-Aware Wireless Network Scheduler (Challenge 05)

IEEE Week 2026, Takeoff to Tech. Working product name: **WattWave**.

## 0. How the human starts this (the only manual step)

1. Put this file in an empty folder and open the folder in Antigravity.
2. Allow the agent to run terminal commands and edit files without asking, if your settings offer it.
3. Send: `Read BUILD_INSTRUCTIONS.md and execute every phase in order. Do not ask me questions. Stop only when Phase 10 passes.`

## 1. Agent operating rules

* Never ask the user a question. Use the defaults here. If something is unspecified, choose the simplest option and log it in `DECISIONS.md`.
* Finish each phase's **Gate** before starting the next. If a gate fails, read the error, fix it and rerun.
* If a tool or download fails twice, use the stated fallback, log it and continue.
* Never fake behaviour: no hardcoded results, static charts or scripted responses. Every number on screen comes from the backend.
* Label all data as **SIMULATED** in the UI and README.
* Never commit secrets. Never claim a test passed without running it.
* Do not delete files outside this project folder.
* Commit after every passing gate.
* GitHub push is REQUIRED by the event. Use the GitHub remote described in Phase 8. If the push fails twice (no credentials), do not stop: deliver the ZIP, write the exact fix and push commands in `HANDOVER.md`, and continue. Cloud deploy is optional.

## 2. Requirements (every row must be satisfied)

|Source|Requirement|Where it is met|
|-|-|-|
|Statement|Model traffic load, active users, throughput, latency, coverage, power states, QoS|`engine.py`|
|Statement|Campus/building network over a daily cycle|8 APs, 60 x 30 m floor, 96 slots of 15 min|
|Statement|Scheduler recommends low-power APs while checking coverage and service|`plan_slot`, `evaluate`|
|Statement|Show energy use and trade-offs|strategy comparison, surge scenario|
|Rulebook|Frontend action triggers a real backend operation|"Run simulation" calls `POST /api/runs`|
|Rulebook|Persistent database, survives restart|SQLite|
|Rulebook|Output computed from inputs|editable QoS settings change the schedule|
|Rulebook|Invalid input handled|Pydantic validation, error banner|
|Rulebook|Server-side role check|operator key on all writes|
|Rulebook|Works without external services|local run, vendored Chart.js|
|Rulebook|README, architecture, schema, API list, logic, tests, AI disclosure, PPT|Phases 6 and 7|

## 3. Reference repositories (ideas only, copy no code)

Read them with any available GitHub or repo-reading MCP tool, otherwise shallow-clone into `/tmp`. If both fail, the notes below are enough.

|Repo|What it does|Idea used here|Licence note|
|-|-|-|-|
|https://github.com/imec-idlab/6tisch_predictive_algorithm|Predicts energy for battery-less 6TiSCH routers and adapts their schedule (see `examples/rpl-border-router/`)|Predict the next interval **before** changing power state, then correct using telemetry|AGPL-3.0 file present, README says not intended for commercial use. Do not copy.|
|https://github.com/AliAmini93/WSN-Scheduling-with-Reinforcement-Learning|DQN sensor scheduling in a custom Gymnasium environment, compared with other schedulers|Separate the environment from the policy and benchmark against baselines|MIT|
|https://github.com/jaisweta-naarrayanan/Energy-Efficient-Routing-Protocol-for-Wireless-Sensor-Networks|MATLAB protocol with node pairing, sleep scheduling and cluster heads|Redundant neighbours may sleep while key nodes stay awake (our anchor APs)|MIT|

These target sensor networks, not Wi-Fi access points. Our scheduler is a new, rule-based greedy algorithm. Do **not** add reinforcement learning: it needs training time and is harder to explain. Cite all three repos in the README.

## 4. Stack and structure

Python 3.10+, FastAPI, SQLite (`sqlite3` standard library), plain HTML/CSS/JS, Chart.js. No build step.

```
backend/{__init__.py, engine.py, db.py, main.py}
frontend/{index.html, app.js, style.css, vendor/chart.umd.js}
tests/{test_engine.py, test_api.py}
docs/{ARCHITECTURE.md, LOGIC.md, API.md, TESTING.md, AI_USE.md}
scripts/{make_ppt.py, demo_reset.py}
README.md  requirements.txt  .env.example  .gitignore  DECISIONS.md
```

## Phase 1: Setup

1. `git init`. Create a virtual environment.
2. Install `fastapi uvicorn pydantic pytest httpx python-pptx`, then pin the installed versions in `requirements.txt`.
3. Vendor Chart.js 4: `npm pack chart.js@4.4.1`, extract `dist/chart.umd.js` into `frontend/vendor/`. Fallback: load that version from cdnjs and log it.
4. `.env.example`: `OPERATOR_KEY=demo-operator-key` and `DB_PATH=wattwave.db`. `.gitignore`: `.env`, `*.db`, `.venv`, `__pycache__`.

**Gate:** `python -c "import fastapi, pptx"` succeeds.

## Phase 2: Engine

Create `backend/engine.py` with exactly this tested code:

```python
"""Pure scheduling engine: no web or database imports. All values are SIMULATED assumptions."""
import math

AP_XY = [(x, y) for y in (7.5, 22.5) for x in (7.5, 22.5, 37.5, 52.5)]      # AP1..AP8, metres
ANCHORS = {1, 6}                                                           # AP2, AP7 never sleep
POINTS = [(1.5 + 3 * i, 1.5 + 3 * j) for j in range(10) for i in range(20)] # 200 sample points
ZONE_OF = [(0 if y < 15 else 4) + int(x // 15) for x, y in POINTS]
ZONES = [("Classroom A", "class", 60), ("Classroom B", "class", 60), ("Computer Lab", "lab", 40),
         ("Library", "library", 50), ("Cafeteria", "cafe", 55), ("Admin Office", "admin", 15),
         ("Seminar Hall", "hall", 55), ("Student Lounge", "lounge", 20)]
PROFILES = {  # (from_hour, fraction of peak users)
    "class": [(0, 0), (8, .5), (9, .9), (13, .3), (14, .8), (17, .2), (19, 0)],
    "lab": [(0, .05), (9, .7), (13, .4), (14, .9), (18, .3), (21, .05)],
    "library": [(0, .08), (8, .3), (11, .6), (16, .9), (21, .5), (23, .15)],
    "cafe": [(0, 0), (8, .4), (10, .15), (12, 1), (14, .2), (16, .4), (18, .05), (21, 0)],
    "admin": [(0, 0), (9, .9), (17, .2), (19, 0)],
    "hall": [(0, 0), (10, .8), (12, .1), (15, .7), (17, 0)],
    "lounge": [(0, .1), (8, .3), (12, .7), (14, .3), (17, .8), (22, .3)],
}
DEFAULTS = {"rssi_min": -67.0, "area_cov_min": 0.95, "user_cov_min": 0.98, "util_max": 0.70,
            "mbps_per_user": 1.5, "headroom": 1.15}
CAPACITY = {"FULL": 150.0, "LOW": 70.0}
MAX_USERS = {"FULL": 60, "LOW": 25}

def rssi(ap, p):
    """Log-distance path loss: 20 dBm Tx, 40 dB loss at 1 m, exponent 3.5."""
    return 20 - 40 - 35 * math.log10(max(1.0, math.dist(ap, p)))

RSSI = [[rssi(a, p) for a in AP_XY] for p in POINTS]

def power_w(state, util):
    u = min(1.0, util)
    return {"FULL": 12 + 8 * u, "LOW": 7 + 4 * u, "SLEEP": 1.5}[state]

def forecast_users(slot, surge=False):
    """Users per zone in a 15-minute slot (0..95). surge = unplanned evening exam revision."""
    hour, out = (slot % 96) / 4, []
    for z, (_, kind, peak) in enumerate(ZONES):
        frac = 0
        for start, value in PROFILES[kind]:
            if hour >= start:
                frac = value
        if surge and z in (0, 3) and 19 <= hour < 23:
            frac = 0.9
        out.append(peak * frac)
    return out

def evaluate(states, users, cfg=DEFAULTS):
    load, count, area, covered, total = [0.0] * 8, [0.0] * 8, 0, 0.0, 0.0
    awake = [a for a in range(8) if states[a] != "SLEEP"]
    for i, z in enumerate(ZONE_OF):
        w = users[z] / ZONE_OF.count(z)
        total += w
        best = max(awake, key=lambda a: RSSI[i][a], default=None)
        if best is not None and RSSI[i][best] >= cfg["rssi_min"]:
            area += 1
            covered += w
            count[best] += w
            load[best] += w * cfg["mbps_per_user"]
    util = [load[a] / CAPACITY[states[a]] if states[a] != "SLEEP" else 0.0 for a in range(8)]
    area_cov, user_cov = area / len(POINTS), (covered / total if total else 1.0)
    violations = []
    if area_cov < cfg["area_cov_min"]:
        violations.append(f"area coverage {area_cov:.1%}")
    if user_cov < cfg["user_cov_min"]:
        violations.append(f"user coverage {user_cov:.1%}")
    for a in awake:
        if util[a] > cfg["util_max"]:
            violations.append(f"AP{a+1} utilisation {util[a]:.0%}")
        if count[a] > MAX_USERS[states[a]] + 1e-9:
            violations.append(f"AP{a+1} has {count[a]:.0f} users")
    # M/M/1-style latency PROXY, not a measurement
    latency = max((5 / (1 - min(u, 0.95)) for u in util), default=5)
    return {"ok": not violations, "violations": violations, "area_cov": area_cov, "user_cov": user_cov,
            "util": util, "users_per_ap": count, "latency_ms": latency,
            "power_w": sum(power_w(states[a], util[a]) for a in range(8))}

def plan_slot(users, cfg=DEFAULTS, locked=frozenset()):
    """Greedy: visit APs from least-used zone upward; try SLEEP, then LOW; keep only if QoS holds."""
    states, reasons = ["FULL"] * 8, ["Needed at full power"] * 8
    for a in sorted(range(8), key=lambda i: (users[i], i)):
        options = ["LOW"] if (a in ANCHORS or a in locked) else ["SLEEP", "LOW"]
        rejected = ""
        for option in options:
            trial = states[:]
            trial[a] = option
            result = evaluate(trial, users, cfg)
            if result["ok"]:
                states = trial
                reasons[a] = (f"{option}: all QoS checks pass (area {result['area_cov']:.0%}, "
                              f"users {result['user_cov']:.0%})") + (f"; {rejected}" if rejected else "")
                break
            rejected = f"{option} rejected: {result['violations'][0]}"
        else:
            reasons[a] = rejected
    return states, reasons

def simulate(strategy, surge=False, cfg=DEFAULTS):
    """strategy: always_on | night_timer | smart. Plans on the forecast, scores on actual demand."""
    slots, energy, bad, previous, hold = [], 0.0, 0, ["FULL"] * 8, [0] * 8
    for s in range(96):
        actual, reasons = forecast_users(s, surge), [""] * 8
        if strategy == "always_on":
            states = ["FULL"] * 8
        elif strategy == "night_timer":
            states = ["FULL" if (a in ANCHORS or 6 <= s / 4 < 22) else "SLEEP" for a in range(8)]
        else:
            now, nxt = forecast_users(s), forecast_users(s + 1)
            seen = forecast_users(s - 1, surge) if s else now      # last slot's observed demand
            expected = [cfg["headroom"] * max(v) for v in zip(now, nxt, seen)]
            states, reasons = plan_slot(expected, cfg, frozenset(a for a in range(8) if hold[a] > 0))
        result = evaluate(states, actual, cfg)
        for a in range(8):  # an AP that has just woken stays awake for 2 more slots
            woke = previous[a] == "SLEEP" and states[a] != "SLEEP"
            hold[a] = 2 if woke else max(0, hold[a] - 1)
        previous = states
        energy += result["power_w"] * 0.25 / 1000
        bad += not result["ok"]
        slots.append({"slot": s, "states": states, "reasons": reasons, "users": sum(actual), **result})
    return {"strategy": strategy, "energy_kwh": energy, "violation_slots": bad,
            "sleep_ap_hours": sum(x["states"].count("SLEEP") for x in slots) * 0.25, "slots": slots}
```

Create `tests/test_engine.py` covering:

1. All APs asleep with users present is rejected.
2. APs at index 1 and 6 never sleep under `smart`.
3. Demand of 500 users per zone is flagged as a violation, with no crash.
4. Two identical runs give identical output.
5. The reference results below, energy within 0.005 kWh.

|Scenario|Strategy|Energy kWh/day|Saving vs always-on|QoS breach slots (of 96)|
|-|-|-|-|-|
|Normal|always_on|2.498|0%|0|
|Normal|night_timer|1.992|20.3%|32|
|Normal|smart|1.557|37.7%|0|
|Surge|always_on|2.518|0%|0|
|Surge|night_timer|2.011|20.1%|32|
|Surge|smart|1.752|30.4%|1|

**Gate:** `pytest tests/test_engine.py` passes. If numbers differ, the code was altered: restore it. Never edit expected values to force a pass.

## Phase 3: Database (`backend/db.py`)

Create tables on startup, enable foreign keys, use parameterised queries only.

* `runs(id, created_at, name, surge, config_json)`
* `results(id, run_id, strategy, energy_kwh, violation_slots, sleep_ap_hours)`
* `slots(id, run_id, strategy, slot, users, power_w, area_cov, user_cov, latency_ms, ok, detail_json)` where `detail_json` holds states, reasons, util, users_per_ap and violations.
* `decisions(id, run_id, slot, ap, verdict, note, created_at)` where verdict is `accepted` or `rejected`. This records an operator's review of a recommendation; it does not change the simulation, and the UI must say so.

Write each run in one transaction.

**Gate:** insert a run, reopen the connection, read it back.

## Phase 4: API (`backend/main.py`)

|Method and path|Auth|Purpose|
|-|-|-|
|GET `/api/health`|no|status check|
|GET `/api/network`|no|AP positions, zones, anchors, default QoS|
|POST `/api/runs`|operator|simulate all three strategies and store them|
|GET `/api/runs`|no|history with summaries|
|GET `/api/runs/{id}`|no|summaries and saving percentages|
|GET `/api/runs/{id}/slots?strategy=smart`|no|96 slot records|
|POST `/api/runs/{id}/decisions`|operator|accept or reject one AP recommendation|
|GET `/api/runs/{id}/decisions`|no|review log|

Request for `POST /api/runs`:

```json
{"name":"Normal day","surge":false,"rssi_min":-67,"area_cov_min":0.95,"user_cov_min":0.98,"util_max":0.7,"mbps_per_user":1.5,"headroom":1.15}
```

Validation: name 1-60 chars; rssi_min -85 to -50; coverage values 0.5 to 1; util_max 0.3 to 0.95; mbps_per_user 0.1 to 10; headroom 1 to 2; slot 0-95; ap 1-8; strategy one of the three. Reject unknown fields. Invalid input returns 422, unknown run 404, missing or wrong `X-API-Key` 401. Read the key from the environment (demo default only for local use). Mount `frontend/` as static files at `/` after the API routes.

If settings make QoS impossible even with all APs at FULL, still return the run, with the breaches counted, so the UI can warn.

`tests/test_api.py` (use a temporary database): successful run; 401 without key; 422 for `util_max: 5`; 404 for run 9999; data still present after recreating the app.

**Gate:** all tests pass and `uvicorn backend.main:app` serves `/api/health`.

## Phase 5: Frontend (single page)

Order from top to bottom:

1. Header with a visible **SIMULATED DATA** badge and an operator key field.
2. Controls: scenario (Normal / Exam-night surge), QoS inputs with defaults, **Run simulation** button, past-run selector.
3. Four cards: smart energy (kWh), saving vs always-on, breach slots, AP-hours asleep.
4. Comparison table of the three strategies.
5. Line chart of power (W) over 24 h for all three; second chart of users over time.
6. Floor map in SVG (60 x 30): zones, APs coloured by state **and** labelled FULL/LOW/SLEEP, anchors marked. A time slider (0-95, shown as HH:MM) and a Play button.
7. Click an AP: state, utilisation, users, the engine's reason, Accept/Reject buttons.
8. Trade-offs panel: breach times with their violation text, worst latency proxy, and the model's limitations.

Show loading, success and error states. Insert user text with `textContent`, never `innerHTML`. Must be readable on a projector and a 390 px screen.

**Gate:** in a real browser: run both scenarios, move the slider, click an AP, accept it, refresh, confirm everything is still there, enter an invalid value and see a friendly error. No console errors.

## Phase 6: Documentation

* `README.md`: summary; SDG track (default **SDG 7, Affordable and Clean Energy**, flag in `HANDOVER.md` for the team to confirm); stack; prerequisites; setup and run commands; environment variables; database setup; seed data (`scripts/demo_reset.py` clears the DB and creates one Normal and one Surge run); troubleshooting; references.
* `ARCHITECTURE.md`: Mermaid diagram (Browser to FastAPI to Engine and SQLite) and the schema.
* `API.md`: every route with a real sample request and response.
* `LOGIC.md`: inputs, outputs, path-loss formula, power table, QoS rules, greedy steps, a worked example from slot 8, and limitations: synthetic demand; assumed power values; no walls, interference or roaming delay; instant wake-up; latency is a proxy; LOW keeps the same range; greedy is not guaranteed optimal.
* `TESTING.md`: test list with actual output, including invalid cases.
* `AI_USE.md`: state that Claude wrote these instructions and the engine code, and that Antigravity built the application. List what each produced. Disclose the three references.

**Gate:** follow the README in a fresh virtual environment and the app runs.

## Phase 7: Presentation deck

`scripts/make_ppt.py` produces `docs/WattWave.pptx`, 6 slides: Problem; Solution and architecture; Algorithm; Live results (screenshots plus table from a real run); Trade-offs and limitations; Impact, AI use and references. Capture screenshots with Playwright. Fallback: leave labelled placeholders and list them in `HANDOVER.md`.

**Gate:** the file opens, and its numbers match the API.

## Phase 8: Package

Create `wattwave_submission.zip` excluding `.env`, `.venv`, databases and caches. Push to GitHub (required):
1. Run `git remote -v`. If `origin` exists, use it. Otherwise, if `gh auth status` succeeds, run `gh repo create wattwave-energy-scheduler --public --source=. --remote=origin`. If neither works, write the steps in `HANDOVER.md` and skip.
2. Ensure `git log` shows many small commits (one per passing gate) with clear messages. Never commit `.env`, `*.db`, `.venv`; run `git status` and `git ls-files | grep -E "\.env$|\.db$"` to confirm nothing secret is tracked.
3. `git branch -M main` then `git push -u origin main`. Confirm with `git ls-remote origin` and put the repo URL in `HANDOVER.md` and `README.md`.
4. Commit docs, tests, `docs/WattWave.pptx` and `.env.example`. The repo must run from a fresh clone following the README. Deployment is optional; local run is the required fallback. If deploying, set a non-default `OPERATOR_KEY` and note that free hosts may lose SQLite data on restart.

## Phase 9: Final acceptance

Rerun all tests, run `demo_reset.py`, restart the server, repeat the Phase 5 gate. Then write `HANDOVER.md`: run command, demo key, results table, anything skipped, items the team must do by hand.

## Phase 10: Understanding pack (the team must be able to explain everything)

Create `docs/EXPLAIN.md` written for students who did not write the code:
1. A 10-line plain-English summary of what the app does.
2. A line-by-line walkthrough of `backend/engine.py`: what each constant, function and formula means and why it exists (anchors, RSSI, forecast vs actual, hold timer).
3. The slot 8 worked example with real numbers produced by running the engine.
4. A request trace: click "Run simulation", then `app.js`, `POST /api/runs`, `engine.simulate`, SQLite, response, charts.
5. A 3 to 4 minute demo script and 15 likely judge questions with short answers, including limitations.
6. A list of the 5 files to read first, in order.

**Gate:** every claim in EXPLAIN.md matches the code and real output.

## If time is short (2-hour event, code due 2:30 PM)

Priority: engine, API with database, UI cards and map, README and tests. Cut in this order: deployment, Play button, review log. Never cut persistence, validation, tests or docs.

