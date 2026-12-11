"""FastAPI application for WattWave energy-aware wireless network scheduler."""
from contextlib import asynccontextmanager
import os
from pathlib import Path
import secrets
from typing import Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Query, status
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend import db, engine


BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"


def _load_dotenv(env_path: Path) -> None:
    """Load simple KEY=VALUE lines from .env if present without overriding existing env vars."""
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        os.environ.setdefault(key.strip(), val.strip().strip('"').strip("'"))


class RunCreateRequest(BaseModel):
    """Validated QoS and scenario inputs for creating a simulation run."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=60)
    surge: bool = False
    rssi_min: float = Field(default=-67.0, ge=-85.0, le=-50.0)
    area_cov_min: float = Field(default=0.95, ge=0.5, le=1.0)
    user_cov_min: float = Field(default=0.98, ge=0.5, le=1.0)
    util_max: float = Field(default=0.70, ge=0.3, le=0.95)
    mbps_per_user: float = Field(default=1.5, ge=0.1, le=10.0)
    headroom: float = Field(default=1.15, ge=1.0, le=2.0)

    @field_validator("name")
    @classmethod
    def _strip_non_empty_name(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("name must not be blank")
        return cleaned


class DecisionCreateRequest(BaseModel):
    """Validated operator review decision for a single AP and 15-minute slot."""

    model_config = ConfigDict(extra="forbid")

    slot: int = Field(ge=0, le=95)
    ap: int = Field(ge=1, le=8)
    verdict: Literal["accepted", "rejected"]
    note: str = Field(default="", max_length=200)


def create_app(db_path: str | None = None, operator_key: str | None = None) -> FastAPI:
    """Construct and configure the FastAPI application."""
    _load_dotenv(BASE_DIR / ".env")
    resolved_db = db_path or os.environ.get("DB_PATH", "wattwave.db")
    resolved_key = operator_key or os.environ.get("OPERATOR_KEY", "demo-operator-key")

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        db.init_db(resolved_db)
        yield

    application = FastAPI(
        title="WattWave Scheduler API",
        version="1.0.0",
        description="Energy-aware Wi-Fi AP sleep scheduler (all traffic/power figures are SIMULATED).",
        lifespan=lifespan,
    )
    application.state.db_path = resolved_db

    # Ensure tables exist even when TestClient or direct calls bypass lifespan.
    db.init_db(resolved_db)

    def require_operator(x_api_key: str | None = Header(default=None, alias="X-API-Key")) -> None:
        if not x_api_key or not secrets.compare_digest(x_api_key, resolved_key):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing or invalid operator key (X-API-Key).",
            )

    @application.get("/api/health")
    def health():
        return {"status": "ok", "simulated": True}

    @application.get("/api/network")
    def network_info():
        aps = []
        for idx, (x, y) in enumerate(engine.AP_XY):
            zone_name, kind, peak = engine.ZONES[idx]
            aps.append(
                {
                    "ap": idx + 1,
                    "label": f"AP{idx + 1}",
                    "x": x,
                    "y": y,
                    "anchor": idx in engine.ANCHORS,
                    "zone": zone_name,
                    "kind": kind,
                    "peak_users": peak,
                }
            )
        return {
            "simulated": True,
            "floor": {"width_m": 60, "height_m": 30},
            "slots_per_day": 96,
            "slot_minutes": 15,
            "anchors": [i + 1 for i in sorted(engine.ANCHORS)],
            "aps": aps,
            "defaults": engine.DEFAULTS,
            "capacity_mbps": engine.CAPACITY,
            "max_users": engine.MAX_USERS,
            "strategies": ["always_on", "night_timer", "smart"],
        }

    @application.post("/api/runs", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_operator)])
    def create_run(payload: RunCreateRequest):
        cfg = {
            "rssi_min": payload.rssi_min,
            "area_cov_min": payload.area_cov_min,
            "user_cov_min": payload.user_cov_min,
            "util_max": payload.util_max,
            "mbps_per_user": payload.mbps_per_user,
            "headroom": payload.headroom,
        }
        sim_results = [
            engine.simulate(strategy, surge=payload.surge, cfg=cfg)
            for strategy in ("always_on", "night_timer", "smart")
        ]
        run_id = db.save_run(resolved_db, payload.name, payload.surge, cfg, sim_results)
        return db.get_run(resolved_db, run_id)

    @application.get("/api/runs")
    def get_runs():
        return {"runs": db.list_runs(resolved_db)}

    @application.get("/api/runs/{run_id}")
    def get_run(run_id: int):
        run = db.get_run(resolved_db, run_id)
        if run is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Run {run_id} not found")
        return run

    @application.get("/api/runs/{run_id}/slots")
    def get_run_slots(
        run_id: int,
        strategy: Literal["always_on", "night_timer", "smart"] = Query(default="smart"),
    ):
        slots = db.get_run_slots(resolved_db, run_id, strategy)
        if slots is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Run {run_id} not found")
        return {"run_id": run_id, "strategy": strategy, "slots": slots}

    @application.post(
        "/api/runs/{run_id}/decisions",
        status_code=status.HTTP_201_CREATED,
        dependencies=[Depends(require_operator)],
    )
    def create_decision(run_id: int, payload: DecisionCreateRequest):
        created = db.add_decision(
            resolved_db,
            run_id=run_id,
            slot=payload.slot,
            ap=payload.ap,
            verdict=payload.verdict,
            note=payload.note.strip(),
        )
        if created is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Run {run_id} not found")
        return created

    @application.get("/api/runs/{run_id}/decisions")
    def get_decisions(run_id: int):
        decisions = db.list_decisions(resolved_db, run_id)
        if decisions is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Run {run_id} not found")
        return {"run_id": run_id, "decisions": decisions}

    if FRONTEND_DIR.is_dir():
        application.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")

    return application


app = create_app()
