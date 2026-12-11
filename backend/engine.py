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
