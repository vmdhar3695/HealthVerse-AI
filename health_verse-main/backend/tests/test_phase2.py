"""Phase 2 API v1 tests covering RBAC/consent, HealthTwin simulation/forecast, Passport/FHIR/RAG, Rural, and Hospital."""

from pathlib import Path
import pytest
from backend.app.core.config import DEMO_MODE
from fastapi.testclient import TestClient

from backend.app.main import app

pytestmark = pytest.mark.skipif(not DEMO_MODE, reason="Requires an isolated seeded demo database")
client = TestClient(app)


def test_rbac_consent_and_admin_isolation():
    pts = client.get("/api/v1/patients").json()
    pid = pts[0]["Id"]

    doc_tok = client.post("/api/v1/auth/demo/doctor").json()["access_token"]
    adm_tok = client.post("/api/v1/auth/demo/admin").json()["access_token"]
    pat_tok = client.post(f"/api/v1/auth/demo/patient?patient_id={pid}").json()["access_token"]

    for c in client.get(f"/api/v1/consents/{pid}").json():
        if c["active"]:
            client.delete(f"/api/v1/consents/{c['id']}")

    assert client.get(f"/api/v1/passport/{pid}", headers={"Authorization": f"Bearer {doc_tok}"}).status_code == 403
    assert client.get(f"/api/v1/passport/{pid}", headers={"Authorization": f"Bearer {adm_tok}"}).status_code == 403

    consent = client.post(
        "/api/v1/consents",
        json={"patient_id": pid, "grantee_email": "*"},
        headers={"Authorization": f"Bearer {pat_tok}"},
    ).json()
    assert client.get(f"/api/v1/passport/{pid}", headers={"Authorization": f"Bearer {doc_tok}"}).status_code == 200

    client.delete(f"/api/v1/consents/{consent['id']}")
    assert client.get(f"/api/v1/passport/{pid}", headers={"Authorization": f"Bearer {doc_tok}"}).status_code == 403


def test_healthtwin_forecast_simulate_and_sync():
    pts = client.get("/api/v1/patients").json()
    pid = next(p["Id"] for p in pts if p["BIRTHDATE"] < "1995")

    fc = client.get(f"/api/v1/twin/{pid}/forecast")
    assert fc.status_code == 200
    assert "forecasts" in fc.json()

    sim_pred = client.post(f"/api/v1/twin/{pid}/simulate", json={"mode": "predictive", "bmi": 24.0, "sbp": 116.0})
    assert sim_pred.status_code == 200
    assert sim_pred.json()["mode"] == "predictive"

    sim_causal = client.post(f"/api/v1/twin/{pid}/simulate", json={"mode": "causal", "bmi": 23.0, "sbp": 115.0})
    assert sim_causal.status_code == 200
    assert sim_causal.json()["mode"] == "causal"

    obs = client.post("/api/v1/observations", json={"patient_id": pid, "code": "8867-4", "value": 74.0, "source": "wearable_sync"})
    assert obs.status_code == 200
    assert obs.json()["observation_recorded"] is True

    hist = client.get(f"/api/v1/twin/{pid}/history")
    assert hist.status_code == 200
    assert len(hist.json()) >= 1


def test_passport_pdf_bilingual_summary_rag_and_fhir():
    pts = client.get("/api/v1/patients").json()
    pid = pts[0]["Id"]

    fhir = client.get(f"/api/v1/passport/{pid}/fhir")
    assert fhir.status_code == 200
    assert fhir.json()["resourceType"] == "Bundle"

    sample_pdfs = sorted(Path("datasets/synthetic_reports").glob("*.pdf"))
    assert len(sample_pdfs) > 0
    with sample_pdfs[0].open("rb") as f:
        up = client.post(f"/api/v1/documents/{pid}", files={"file": (sample_pdfs[0].name, f, "application/pdf")})
    assert up.status_code == 200
    doc_id = up.json()["id"]

    summ = client.post(f"/api/v1/documents/{doc_id}/summarize?language=both")
    assert summ.status_code == 200
    assert "summary_en" in summ.json() and "summary_te" in summ.json()

    qa_ok = client.post(f"/api/v1/rag/{pid}", json={"question": "Blood Pressure or Cholesterol"})
    assert qa_ok.status_code == 200
    assert qa_ok.json()["abstained"] is False

    qa_abstain = client.post(f"/api/v1/rag/{pid}", json={"question": "What is the patient's MRI knee cartilage score?"})
    assert qa_abstain.status_code == 200
    assert qa_abstain.json()["abstained"] is True

    assert client.delete(f"/api/v1/patients/{pid}/user-data").status_code == 200


def test_schemes_match_and_hospital_queue_optimize():
    sch = client.post(
        "/api/v1/schemes/match",
        json={"age": 26, "gender": "F", "state": "Andhra Pradesh", "pregnant": True, "bpl_or_eligible_family": True},
    )
    assert sch.status_code == 200
    ids = {m["scheme_id"] for m in sch.json()["matched_schemes"]}
    assert "GS001" in ids and "GS007" in ids

    joined = client.post("/api/v1/hospital/queue/join", json={"stage": "Triage", "patient_type": 1, "acuity": "emergency"})
    assert joined.status_code == 200
    tok = joined.json()["token"]

    assert client.get("/api/v1/hospital/queue/status").status_code == 200
    assert client.patch(f"/api/v1/hospital/queue/{tok}", json={"status": "completed"}).status_code == 200

    opt = client.post("/api/v1/hospital/optimize", json={"arrivals": 15, "service": 12})
    assert opt.status_code == 200
    assert len(opt.json()["sweep"]) == 12


def test_super_admin_wearables_and_lab_verification():
    pts = client.get("/api/v1/patients").json()
    pid = next(p["Id"] for p in pts if p["BIRTHDATE"] < "1995")

    sa_tok = client.post("/api/v1/auth/demo/super_admin").json()["access_token"]
    doc_tok = client.post("/api/v1/auth/demo/doctor").json()["access_token"]

    # Non-super-admin blocked from super-admin governance
    assert client.get("/api/v1/super-admin/overview", headers={"Authorization": f"Bearer {doc_tok}"}).status_code == 403
    # Super-admin blocked from private patient records
    assert client.get(f"/api/v1/passport/{pid}", headers={"Authorization": f"Bearer {sa_tok}"}).status_code == 403

    ov = client.get("/api/v1/super-admin/overview", headers={"Authorization": f"Bearer {sa_tok}"})
    assert ov.status_code == 200
    assert ov.json()["manual_review_facilities"] >= 1000

    users = client.get("/api/v1/super-admin/users", headers={"Authorization": f"Bearer {sa_tok}"})
    assert users.status_code == 200
    assert len(users.json()) >= 4

    rev = client.get("/api/v1/super-admin/facilities/manual-review?limit=5", headers={"Authorization": f"Bearer {sa_tok}"})
    assert rev.status_code == 200
    assert len(rev.json()) == 5

    rag_eval = client.post("/api/v1/super-admin/rag/evaluate", headers={"Authorization": f"Bearer {sa_tok}"})
    assert rag_eval.status_code == 200
    assert rag_eval.json()["numeric_extraction_accuracy"] == 1.0

    # Wearable 7-day sample sync
    wear = client.post(f"/api/v1/wearables/{pid}/import-sample")
    assert wear.status_code == 200
    assert wear.json()["imported_records"] == 7

    # Seed sample report PDF + verify labs + grounded summary + cleanup
    seeded = client.post(f"/api/v1/documents/{pid}/seed-sample")
    assert seeded.status_code == 200
    doc_id = seeded.json()["id"]

    ver = client.patch(f"/api/v1/documents/{doc_id}/verify", json={"verified": True})
    assert ver.status_code == 200
    assert ver.json()["labs_verified"] is True

    summ = client.post(f"/api/v1/documents/{doc_id}/summarize?language=both")
    assert summ.status_code == 200
    assert "[verified]" in summ.json()["summary_en"]

    qa = client.post(f"/api/v1/rag/{pid}", json={"question": "Blood Pressure or Cholesterol"})
    assert qa.status_code == 200
    assert qa.json()["faithfulness"]["claim_support_rate"] == 1.0

    assert client.delete(f"/api/v1/patients/{pid}/user-data").status_code == 200
