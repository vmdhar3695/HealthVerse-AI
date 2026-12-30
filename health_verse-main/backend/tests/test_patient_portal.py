"""End-to-end Patient Portal + Admin + Doctor shared ecosystem tests."""

from __future__ import annotations

from importlib import import_module

import mongomock
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from fpdf import FPDF

from backend.app.api.v1 import care
from backend.app.core import database as database_mod, firebase_identity
from backend.app.main import app


def _sample_pdf_bytes(text: str = "Fasting Blood Glucose 108 mg/dL\nHbA1c 6.1 %\nSystolic Blood Pressure 126 mmHg") -> bytes:
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    for line in text.splitlines():
        pdf.cell(0, 8, line, ln=True)
    out = pdf.output(dest="S")
    return out.encode("latin-1") if isinstance(out, str) else bytes(out)


@pytest.fixture
def patient_env(monkeypatch):
    mock_db = mongomock.MongoClient().healthverse_patient_test
    router = import_module("backend.app.api.v1.router")
    monkeypatch.setattr(database_mod, "db", mock_db)
    for name in (
        "backend.app.api.v1.router",
        "backend.app.api.v1.care",
        "backend.app.core.firebase_identity",
        "backend.app.modules.consent.service",
        "backend.app.modules.health_passport.service",
        "backend.app.modules.healthtwin.service",
        "backend.app.modules.rag.service",
        "backend.app.repositories.mongo_repo",
    ):
        mod = import_module(name)
        if hasattr(mod, "db"):
            monkeypatch.setattr(mod, "db", mock_db)

    monkeypatch.setattr(router, "DEMO_MODE", False)
    monkeypatch.setenv("FIREBASE_BOOTSTRAP_ADMIN_UID", "root")
    monkeypatch.setenv("EMAIL_APP_PASSWORD", "")
    monkeypatch.setattr(care, "CORS_ORIGINS", ["http://localhost:5173"])

    def verify(token):
        if token not in {"root", "doc_user", "pat_a", "pat_b"}:
            raise HTTPException(401, "Invalid token")
        return {
            "uid": token,
            "email": f"{token}@example.com",
            "email_verified": True,
            "name": token.replace("_", " ").title(),
            "firebase": {"sign_in_provider": "google.com"},
        }

    monkeypatch.setattr(router, "verified_identity", verify)
    monkeypatch.setattr(firebase_identity, "verified_identity", verify)
    with TestClient(app) as client:
        yield client, mock_db


def _hdr(tok: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {tok}"}


def test_complete_patient_portal_and_cross_portal_sync(patient_env):
    client, db = patient_env

    # 1. Super Admin creates Hospital + Doctor
    assert client.post("/api/v1/auth/session", headers=_hdr("root")).status_code == 200
    hosp = client.post(
        "/api/v1/admin/hospitals",
        headers=_hdr("root"),
        json={"name": "CarePlus Hospital", "city": "Guntur", "latitude": 16.3067, "longitude": 80.4365, "departments": ["Cardiology"]},
    ).json()
    doc = client.post(
        "/api/v1/admin/doctors",
        headers=_hdr("root"),
        json={"hospital_id": hosp["id"], "full_name": "Dr. Kavya Rao", "email": "doc_user@example.com", "specialization": "Cardiology"},
    ).json()
    assert client.post("/api/v1/auth/session", headers=_hdr("doc_user")).json()["role"] == "doctor"

    # 2. Patients A & B sign in
    sess_a = client.post("/api/v1/auth/session", headers=_hdr("pat_a")).json()
    sess_b = client.post("/api/v1/auth/session", headers=_hdr("pat_b")).json()
    assert sess_a["role"] == "patient"

    # 3. Hospital & Doctor search + Booking connected to Admin & Doctor
    hospitals = client.get("/api/v1/patient/hospitals/nearby?lat=16.31&lon=80.44", headers=_hdr("pat_a")).json()
    assert len(hospitals) == 1
    assert hospitals[0]["name"] == "CarePlus Hospital"

    avail = client.get(f"/api/v1/patient/doctors/{doc['id']}/availability?date=2027-02-10", headers=_hdr("pat_a")).json()
    assert len(avail["slots"]) >= 1
    chosen_slot = avail["slots"][0]["scheduled_at"]

    appt = client.post(
        "/api/v1/patient/appointments",
        headers=_hdr("pat_a"),
        json={"hospital_id": hosp["id"], "doctor_id": doc["id"], "scheduled_at": chosen_slot, "appointment_type": "online", "reason": "Routine cardiac checkup"},
    )
    assert appt.status_code == 201, appt.text
    appt_id = appt.json()["id"]

    # Visible to Doctor & Admin
    assert any(a["id"] == appt_id for a in client.get("/api/v1/doctor/appointments", headers=_hdr("doc_user")).json())
    assert any(a["id"] == appt_id for a in client.get("/api/v1/admin/appointments", headers=_hdr("root")).json())

    # 4. Patient grants consent to doc_user; uploads PDF + PNG; Doctor uploads shared PDF
    grant = client.post(
        "/api/v1/patient/privacy/grants",
        headers=_hdr("pat_a"),
        json={"grantee_id": "doc_user", "purpose": "cardiac_care"},
    )
    assert grant.status_code == 201

    up_pat = client.post(
        "/api/v1/patient/records/upload",
        headers=_hdr("pat_a"),
        files={"file": ("jan_blood.pdf", _sample_pdf_bytes(), "application/pdf")},
        data={"category": "Blood Reports", "report_date": "2026-11-01", "hospital_name": "Metro Labs"},
    )
    assert up_pat.status_code == 201, up_pat.text
    rec_pat_id = up_pat.json()["id"]
    assert up_pat.json()["uploaded_by_role"] == "patient"

    up_doc = client.post(
        f"/api/v1/doctor/patients/{sess_a['patient_id']}/records/upload",
        headers=_hdr("doc_user"),
        files={"file": ("doc_scan.pdf", _sample_pdf_bytes("Cholesterol 192 mg/dL\nFasting Blood Glucose 102 mg/dL"), "application/pdf")},
        data={"category": "Doctor-Uploaded Documents", "report_date": "2026-12-01"},
    )
    assert up_doc.status_code == 201, up_doc.text
    rec_doc_id = up_doc.json()["id"]
    assert up_doc.json()["uploaded_by_role"] == "doctor"

    # Patient sees both; can view binary stream; cannot delete doctor-uploaded record; Patient B isolated
    recs_a = client.get("/api/v1/patient/records", headers=_hdr("pat_a")).json()
    assert len(recs_a) == 2
    assert client.get(f"/api/v1/patient/records/{rec_doc_id}/file", headers=_hdr("pat_a")).status_code == 200
    assert client.delete(f"/api/v1/patient/records/{rec_doc_id}", headers=_hdr("pat_a")).status_code == 403
    assert client.get(f"/api/v1/patient/records/{rec_pat_id}", headers=_hdr("pat_b")).status_code == 404

    # 5. AI Assistant (RAG) + Compare Reports
    ask_res = client.post(
        "/api/v1/patient/ai/ask",
        headers=_hdr("pat_a"),
        json={"question": "Explain my blood glucose report", "reportIds": [rec_pat_id]},
    )
    assert ask_res.status_code == 200
    assert ask_res.json()["requiresDoctorReview"] is True
    assert len(ask_res.json()["sources"]) >= 1

    cmp_res = client.post(
        "/api/v1/patient/ai/compare-reports",
        headers=_hdr("pat_a"),
        json={"reportIds": [rec_pat_id, rec_doc_id]},
    )
    assert cmp_res.status_code == 200

    # 6. Health Tracking + HealthTwin + Lifestyle What-if Simulator
    m_res = client.post(
        "/api/v1/patient/health-tracking",
        headers=_hdr("pat_a"),
        json={"code": "8480-6", "value": 124, "notes": "Morning reading"},
    )
    assert m_res.status_code == 201

    twin = client.get("/api/v1/patient/healthtwin", headers=_hdr("pat_a"))
    assert twin.status_code == 200
    assert twin.json()["completeness"]["completeness_pct"] > 0

    sim = client.post(
        "/api/v1/patient/lifestyle/simulate",
        headers=_hdr("pat_a"),
        json={"daily_steps": 10000, "sleep_hours": 8, "exercise_frequency": "regular", "diet_quality": "mediterranean"},
    )
    assert sim.status_code == 200
    assert "simulated_state" in sim.json()

    # 7. Dashboard, History, Notifications, Profile & Emergency Contact
    dash = client.get("/api/v1/patient/dashboard", headers=_hdr("pat_a"))
    assert dash.status_code == 200
    assert dash.json()["stats"]["total_reports"] == 2
    assert dash.json()["stats"]["upcoming_appointments"] == 1

    assert client.put(
        "/api/v1/patient/emergency-contact",
        headers=_hdr("pat_a"),
        json={"name": "Ramesh Kumar", "relationship": "Spouse", "phone": "+919876543210"},
    ).json()["name"] == "Ramesh Kumar"
