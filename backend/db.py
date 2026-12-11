"""SQLite persistence layer for WattWave simulation runs and operator decisions."""
from contextlib import closing
from datetime import datetime, timezone
import json
import sqlite3
from typing import Any


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    name TEXT NOT NULL,
    surge INTEGER NOT NULL,
    config_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS results (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    strategy TEXT NOT NULL,
    energy_kwh REAL NOT NULL,
    violation_slots INTEGER NOT NULL,
    sleep_ap_hours REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS slots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    strategy TEXT NOT NULL,
    slot INTEGER NOT NULL,
    users REAL NOT NULL,
    power_w REAL NOT NULL,
    area_cov REAL NOT NULL,
    user_cov REAL NOT NULL,
    latency_ms REAL NOT NULL,
    ok INTEGER NOT NULL,
    detail_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS decisions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    slot INTEGER NOT NULL,
    ap INTEGER NOT NULL,
    verdict TEXT NOT NULL CHECK (verdict IN ('accepted', 'rejected')),
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_results_run ON results(run_id);
CREATE INDEX IF NOT EXISTS idx_slots_run_strategy ON slots(run_id, strategy, slot);
CREATE INDEX IF NOT EXISTS idx_decisions_run ON decisions(run_id, id DESC);
"""


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_connection(db_path: str) -> sqlite3.Connection:
    """Open a SQLite connection with foreign keys enabled and dict-like row access."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db(db_path: str) -> None:
    """Create database tables and indexes if they do not exist."""
    with closing(get_connection(db_path)) as conn:
        with conn:
            conn.executescript(SCHEMA_SQL)


def save_run(
    db_path: str,
    name: str,
    surge: bool,
    config: dict[str, Any],
    sim_results: list[dict[str, Any]],
) -> int:
    """Persist one complete simulation run (all strategies and 96 slots each) in one transaction."""
    created_at = _utc_now()
    with closing(get_connection(db_path)) as conn:
        with conn:
            cur = conn.execute(
                "INSERT INTO runs (created_at, name, surge, config_json) VALUES (?, ?, ?, ?)",
                (created_at, name, int(surge), json.dumps(config)),
            )
            run_id = int(cur.lastrowid)

            result_rows = [
                (
                    run_id,
                    res["strategy"],
                    float(res["energy_kwh"]),
                    int(res["violation_slots"]),
                    float(res["sleep_ap_hours"]),
                )
                for res in sim_results
            ]
            conn.executemany(
                "INSERT INTO results (run_id, strategy, energy_kwh, violation_slots, sleep_ap_hours) "
                "VALUES (?, ?, ?, ?, ?)",
                result_rows,
            )

            slot_rows = []
            for res in sim_results:
                strategy = res["strategy"]
                for s in res["slots"]:
                    detail = {
                        "states": s["states"],
                        "reasons": s["reasons"],
                        "util": s["util"],
                        "users_per_ap": s["users_per_ap"],
                        "violations": s["violations"],
                    }
                    slot_rows.append(
                        (
                            run_id,
                            strategy,
                            int(s["slot"]),
                            float(s["users"]),
                            float(s["power_w"]),
                            float(s["area_cov"]),
                            float(s["user_cov"]),
                            float(s["latency_ms"]),
                            int(bool(s["ok"])),
                            json.dumps(detail),
                        )
                    )
            conn.executemany(
                "INSERT INTO slots "
                "(run_id, strategy, slot, users, power_w, area_cov, user_cov, latency_ms, ok, detail_json) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                slot_rows,
            )
            return run_id


def _attach_savings(result_rows: list[sqlite3.Row]) -> list[dict[str, Any]]:
    by_strategy = {row["strategy"]: dict(row) for row in result_rows}
    baseline = by_strategy.get("always_on", {}).get("energy_kwh", 0.0)
    summaries = []
    for strategy in ("always_on", "night_timer", "smart"):
        if strategy not in by_strategy:
            continue
        item = by_strategy[strategy]
        saving_pct = ((baseline - item["energy_kwh"]) / baseline * 100.0) if baseline > 0 else 0.0
        summaries.append(
            {
                "strategy": strategy,
                "energy_kwh": round(item["energy_kwh"], 4),
                "saving_pct": round(saving_pct, 2),
                "violation_slots": item["violation_slots"],
                "sleep_ap_hours": round(item["sleep_ap_hours"], 2),
            }
        )
    return summaries


def get_run(db_path: str, run_id: int) -> dict[str, Any] | None:
    """Fetch a single run with strategy summaries and saving percentages."""
    with closing(get_connection(db_path)) as conn:
        run_row = conn.execute(
            "SELECT id, created_at, name, surge, config_json FROM runs WHERE id = ?",
            (run_id,),
        ).fetchone()
        if run_row is None:
            return None
        res_rows = conn.execute(
            "SELECT strategy, energy_kwh, violation_slots, sleep_ap_hours "
            "FROM results WHERE run_id = ?",
            (run_id,),
        ).fetchall()
    return {
        "id": run_row["id"],
        "created_at": run_row["created_at"],
        "name": run_row["name"],
        "surge": bool(run_row["surge"]),
        "config": json.loads(run_row["config_json"]),
        "results": _attach_savings(res_rows),
    }


def list_runs(db_path: str) -> list[dict[str, Any]]:
    """List all stored runs newest-first with strategy summaries."""
    with closing(get_connection(db_path)) as conn:
        run_rows = conn.execute(
            "SELECT id, created_at, name, surge, config_json FROM runs ORDER BY id DESC"
        ).fetchall()
        res_rows = conn.execute(
            "SELECT run_id, strategy, energy_kwh, violation_slots, sleep_ap_hours FROM results"
        ).fetchall()

    grouped: dict[int, list[sqlite3.Row]] = {}
    for row in res_rows:
        grouped.setdefault(row["run_id"], []).append(row)

    out = []
    for run_row in run_rows:
        rid = run_row["id"]
        out.append(
            {
                "id": rid,
                "created_at": run_row["created_at"],
                "name": run_row["name"],
                "surge": bool(run_row["surge"]),
                "config": json.loads(run_row["config_json"]),
                "results": _attach_savings(grouped.get(rid, [])),
            }
        )
    return out


def get_run_slots(db_path: str, run_id: int, strategy: str) -> list[dict[str, Any]] | None:
    """Return 96 slot records for a run and strategy, or None if the run does not exist."""
    with closing(get_connection(db_path)) as conn:
        exists = conn.execute("SELECT 1 FROM runs WHERE id = ?", (run_id,)).fetchone()
        if exists is None:
            return None
        rows = conn.execute(
            "SELECT slot, users, power_w, area_cov, user_cov, latency_ms, ok, detail_json "
            "FROM slots WHERE run_id = ? AND strategy = ? ORDER BY slot ASC",
            (run_id, strategy),
        ).fetchall()

    out = []
    for row in rows:
        detail = json.loads(row["detail_json"])
        out.append(
            {
                "slot": row["slot"],
                "users": row["users"],
                "power_w": row["power_w"],
                "area_cov": row["area_cov"],
                "user_cov": row["user_cov"],
                "latency_ms": row["latency_ms"],
                "ok": bool(row["ok"]),
                "states": detail["states"],
                "reasons": detail["reasons"],
                "util": detail["util"],
                "users_per_ap": detail["users_per_ap"],
                "violations": detail["violations"],
            }
        )
    return out


def add_decision(
    db_path: str,
    run_id: int,
    slot: int,
    ap: int,
    verdict: str,
    note: str = "",
) -> dict[str, Any] | None:
    """Record an operator review decision for a run/slot/AP, or return None if run missing."""
    created_at = _utc_now()
    with closing(get_connection(db_path)) as conn:
        exists = conn.execute("SELECT 1 FROM runs WHERE id = ?", (run_id,)).fetchone()
        if exists is None:
            return None
        with conn:
            cur = conn.execute(
                "INSERT INTO decisions (run_id, slot, ap, verdict, note, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (run_id, slot, ap, verdict, note, created_at),
            )
            dec_id = int(cur.lastrowid)
    return {
        "id": dec_id,
        "run_id": run_id,
        "slot": slot,
        "ap": ap,
        "verdict": verdict,
        "note": note,
        "created_at": created_at,
    }


def list_decisions(db_path: str, run_id: int) -> list[dict[str, Any]] | None:
    """Return all operator decisions for a run, or None if the run does not exist."""
    with closing(get_connection(db_path)) as conn:
        exists = conn.execute("SELECT 1 FROM runs WHERE id = ?", (run_id,)).fetchone()
        if exists is None:
            return None
        rows = conn.execute(
            "SELECT id, run_id, slot, ap, verdict, note, created_at "
            "FROM decisions WHERE run_id = ? ORDER BY id DESC",
            (run_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def clear_db(db_path: str) -> None:
    """Delete all runs (cascading to results, slots, and decisions)."""
    with closing(get_connection(db_path)) as conn:
        with conn:
            conn.execute("DELETE FROM runs")
            conn.execute("DELETE FROM sqlite_sequence WHERE name IN ('runs','results','slots','decisions')")
