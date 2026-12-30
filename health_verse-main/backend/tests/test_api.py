"""Core API v1 integration tests against seeded MongoDB Atlas & trained artifacts."""

import pytest
from fastapi.testclient import TestClient
from backend.app.core.config import DEMO_MODE

from backend.app.main import app

client = TestClient(app)


def test_root_and_swagger_docs():
    r = client.get("/")
    assert r.status_code == 200
    assert r.json()["swagger_ui"] == "/docs"
    assert r.json()["api_v1_prefix"] == "/api/v1"

    docs = client.get("/docs")
    assert docs.status_code == 200
    assert "Swagger UI" in docs.text

    schema = client.get("/openapi.json")
    assert schema.status_code == 200
    assert "/api/v1/twin/{pid}" in schema.json()["paths"]


@pytest.mark.skipif(not DEMO_MODE, reason="Requires an isolated seeded demo database")
def test_health_and_metrics():
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["collections_count"] >= 10
    assert "diabetes.joblib" in body["artifacts"]

    m = client.get("/api/v1/metrics")
    assert m.status_code == 200
    assert "risk_metrics" in m.json()
    assert "hospital_metrics" in m.json()


@pytest.mark.skipif(not DEMO_MODE, reason="Requires an isolated seeded demo database")
def test_patients_passport_and_twin():
    pts = client.get("/api/v1/patients")
    assert pts.status_code == 200
    data = pts.json()
    assert len(data) > 0
    pid = data[0]["Id"]

    pp = client.get(f"/api/v1/passport/{pid}")
    assert pp.status_code == 200
    assert {"observations", "conditions", "encounters", "medications"} <= set(pp.json().keys())

    tw = client.get(f"/api/v1/twin/{pid}")
    assert tw.status_code == 200
    tw_body = tw.json()
    assert tw_body["patient"] == pid
    assert "hypertension" in tw_body["risks"]
    assert "Abstained" in tw_body["risks"]["hypertension"]["status"]

    not_found = client.get("/api/v1/twin/non-existent-id")
    assert not_found.status_code == 404


@pytest.mark.skipif(not DEMO_MODE, reason="Requires an isolated seeded demo database")
def test_rural_facilities_and_schemes():
    fac = client.get("/api/v1/facilities?lat=16.3067&lon=80.4365&category=hospital")
    assert fac.status_code == 200
    rows = fac.json()
    assert len(rows) > 0
    assert all(r["properties"]["cleaned_category"] != "manual_review" for r in rows)

    sch = client.get("/api/v1/schemes?state=Andhra%20Pradesh")
    assert sch.status_code == 200
    assert len(sch.json()) >= 10


@pytest.mark.skipif(not DEMO_MODE, reason="Requires an isolated seeded demo database")
def test_hospital_predict_and_simulate():
    pred = client.post("/api/v1/hospital/predict", json={"stage": "Triage", "patient_type": 1, "queue": 3})
    assert pred.status_code == 200
    assert pred.json()["duration_minutes"] >= 0

    sim = client.post("/api/v1/hospital/simulate", json={"arrivals": 12, "doctors": 3, "service": 12})
    assert sim.status_code == 200
    body = sim.json()
    assert "fifo" in body and "priority_triage" in body
    assert body["priority_triage"]["emergency_mean_wait_minutes"] <= body["fifo"]["mean_wait_minutes"] + 5
