"""Integration tests for WattWave FastAPI endpoints and SQLite persistence."""
from fastapi.testclient import TestClient

from backend.main import create_app


VALID_PAYLOAD = {
    "name": "Normal day",
    "surge": False,
    "rssi_min": -67.0,
    "area_cov_min": 0.95,
    "user_cov_min": 0.98,
    "util_max": 0.70,
    "mbps_per_user": 1.5,
    "headroom": 1.15,
}
OP_HEADERS = {"X-API-Key": "test-op-key"}


def test_health_and_network(tmp_path):
    db_file = str(tmp_path / "test.db")
    app = create_app(db_path=db_file, operator_key="test-op-key")
    with TestClient(app) as client:
        r = client.get("/api/health")
        assert r.status_code == 200
        assert r.json()["status"] == "ok"

        net = client.get("/api/network")
        assert net.status_code == 200
        data = net.json()
        assert len(data["aps"]) == 8
        assert data["anchors"] == [2, 7]


def test_run_lifecycle_and_persistence_across_app_restart(tmp_path):
    db_file = str(tmp_path / "persist.db")
    app1 = create_app(db_path=db_file, operator_key="test-op-key")
    with TestClient(app1) as client1:
        res = client1.post("/api/runs", json=VALID_PAYLOAD, headers=OP_HEADERS)
        assert res.status_code == 201
        run = res.json()
        run_id = run["id"]
        assert run["name"] == "Normal day"
        assert len(run["results"]) == 3
        smart = next(r for r in run["results"] if r["strategy"] == "smart")
        assert smart["violation_slots"] == 0
        assert 37.0 <= smart["saving_pct"] <= 38.5

        slots_res = client1.get(f"/api/runs/{run_id}/slots?strategy=smart")
        assert slots_res.status_code == 200
        assert len(slots_res.json()["slots"]) == 96

        dec_res = client1.post(
            f"/api/runs/{run_id}/decisions",
            json={"slot": 8, "ap": 1, "verdict": "accepted", "note": "Night sleep OK"},
            headers=OP_HEADERS,
        )
        assert dec_res.status_code == 201
        assert dec_res.json()["verdict"] == "accepted"

    # Recreate a brand-new FastAPI app pointing to the same database file
    app2 = create_app(db_path=db_file, operator_key="test-op-key")
    with TestClient(app2) as client2:
        runs_res = client2.get("/api/runs")
        assert runs_res.status_code == 200
        assert len(runs_res.json()["runs"]) == 1
        assert runs_res.json()["runs"][0]["id"] == run_id

        decs_res = client2.get(f"/api/runs/{run_id}/decisions")
        assert decs_res.status_code == 200
        assert len(decs_res.json()["decisions"]) == 1
        assert decs_res.json()["decisions"][0]["note"] == "Night sleep OK"


def test_auth_required_on_writes(tmp_path):
    db_file = str(tmp_path / "auth.db")
    app = create_app(db_path=db_file, operator_key="test-op-key")
    with TestClient(app) as client:
        r_no_key = client.post("/api/runs", json=VALID_PAYLOAD)
        assert r_no_key.status_code == 401

        r_bad_key = client.post("/api/runs", json=VALID_PAYLOAD, headers={"X-API-Key": "wrong"})
        assert r_bad_key.status_code == 401

        r_ok = client.post("/api/runs", json=VALID_PAYLOAD, headers=OP_HEADERS)
        assert r_ok.status_code == 201
        run_id = r_ok.json()["id"]

        r_dec_no_key = client.post(
            f"/api/runs/{run_id}/decisions",
            json={"slot": 0, "ap": 1, "verdict": "accepted"},
        )
        assert r_dec_no_key.status_code == 401


def test_validation_errors_return_422(tmp_path):
    db_file = str(tmp_path / "val.db")
    app = create_app(db_path=db_file, operator_key="test-op-key")
    with TestClient(app) as client:
        bad_util = dict(VALID_PAYLOAD, util_max=5)
        assert client.post("/api/runs", json=bad_util, headers=OP_HEADERS).status_code == 422

        unknown_field = dict(VALID_PAYLOAD, unexpected="value")
        assert client.post("/api/runs", json=unknown_field, headers=OP_HEADERS).status_code == 422

        blank_name = dict(VALID_PAYLOAD, name="   ")
        assert client.post("/api/runs", json=blank_name, headers=OP_HEADERS).status_code == 422

        ok_run = client.post("/api/runs", json=VALID_PAYLOAD, headers=OP_HEADERS).json()
        assert client.get(f"/api/runs/{ok_run['id']}/slots?strategy=bogus").status_code == 422
        assert (
            client.post(
                f"/api/runs/{ok_run['id']}/decisions",
                json={"slot": 100, "ap": 9, "verdict": "maybe"},
                headers=OP_HEADERS,
            ).status_code
            == 422
        )


def test_unknown_run_returns_404(tmp_path):
    db_file = str(tmp_path / "missing.db")
    app = create_app(db_path=db_file, operator_key="test-op-key")
    with TestClient(app) as client:
        assert client.get("/api/runs/9999").status_code == 404
        assert client.get("/api/runs/9999/slots?strategy=smart").status_code == 404
        assert client.get("/api/runs/9999/decisions").status_code == 404
        assert (
            client.post(
                "/api/runs/9999/decisions",
                json={"slot": 0, "ap": 1, "verdict": "accepted"},
                headers=OP_HEADERS,
            ).status_code
            == 404
        )


def test_impossible_qos_still_persists_with_breaches(tmp_path):
    db_file = str(tmp_path / "impossible.db")
    app = create_app(db_path=db_file, operator_key="test-op-key")
    with TestClient(app) as client:
        impossible = dict(VALID_PAYLOAD, name="Impossible RSSI", rssi_min=-50.0, util_max=0.3)
        res = client.post("/api/runs", json=impossible, headers=OP_HEADERS)
        assert res.status_code == 201
        smart = next(r for r in res.json()["results"] if r["strategy"] == "smart")
        assert smart["violation_slots"] > 0
