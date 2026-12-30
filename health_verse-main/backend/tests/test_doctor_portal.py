"""End-to-end Doctor Portal integration tests spanning Admin, Doctor, and Patient workflows."""

from importlib import import_module

import mongomock
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from fpdf import FPDF

from backend.app.api.v1 import care
from backend.app.core import database as database_mod, firebase_identity
from backend.app.main import app


@pytest.fixture
def doctor_env(monkeypatch):
    mock_db = mongomock.MongoClient().healthverse_doctor_test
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
    monkeypatch.setattr(care, "CORS_ORIGINS", ["http://localhost:5173"])

    def verify(token):
        if token not in {"root", "admin_1", "doc_1", "doc_2", "patient_1"}:
            raise HTTPException(401, "Invalid identity")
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


def _hdr(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _sample_pdf() -> bytes:
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    pdf.cell(0, 10, "Blood Glucose Fasting: 142 mg/dL (Ref: 70-100)", ln=True)
    pdf.cell(0, 10, "HbA1c: 7.4 %", ln=True)
    out = pdf.output(dest="S")
    return out.encode("latin-1") if isinstance(out, str) else bytes(out)


def test_full_admin_doctor_patient_clinical_workflow(doctor_env):
    client, db = doctor_env
    assert client.post("/api/v1/auth/session", headers=_hdr("root")).json()["role"] == "super_admin"

    # 1. Admin creates hospital + Cardiology department + invites Doc 1 and Doc 2
    hosp = client.post(
        "/api/v1/admin/hospitals",
        headers=_hdr("root"),
        json={
            "name": "City Heart Institute",
            "city": "Guntur",
            "departments": ["Cardiology"],
            "admin_email": "admin_1@example.com",
            "auto_approve": True,
        },
    ).json()
    hid = hosp["id"]
    assert client.post("/api/v1/auth/session", headers=_hdr("admin_1")).json()["role"] == "admin"

    doc1_res = client.post(
        "/api/v1/admin/doctors",
        headers=_hdr("admin_1"),
        json={"full_name": "Dr. Phani", "email": "doc_1@example.com", "specialization": "Cardiology", "department_name": "Cardiology", "license_number": "NMC-5501"},
    )
    assert doc1_res.status_code == 201
    assert client.post(
        "/api/v1/admin/doctors",
        headers=_hdr("admin_1"),
        json={"full_name": "Dr. Other", "email": "doc_2@example.com", "specialization": "Cardiology", "department_name": "Cardiology"},
    ).status_code == 201

    # 2. Doctor 1 & Doctor 2 log in; Patient 1 logs in and uploads a lab PDF report
    assert client.post("/api/v1/auth/session", headers=_hdr("doc_1")).json()["role"] == "doctor"
    assert client.post("/api/v1/auth/session", headers=_hdr("doc_2")).json()["role"] == "doctor"
    pat_sess = client.post("/api/v1/auth/session", headers=_hdr("patient_1")).json()
    assert pat_sess["role"] == "patient"
    pid = pat_sess["patient_id"]

    # Patient blocked from accessing doctor portal routes
    assert client.get("/api/v1/doctor/dashboard", headers=_hdr("patient_1")).status_code == 403

    # Patient uploads PDF report to Health Passport
    upload = client.post(
        f"/api/v1/documents/{pid}",
        headers=_hdr("patient_1"),
        files={"file": ("glucose_lab.pdf", _sample_pdf(), "application/pdf")},
    )
    assert upload.status_code == 200
    report_id = upload.json()["id"]

    # 3. Doctor 1 opens a slot -> Patient 1 books it -> Admin checks Patient 1 in
    slot = client.post(
        "/api/v1/care/slots",
        headers=_hdr("doc_1"),
        json={"doctor_id": "doc_1", "department": "Cardiology", "scheduled_at": "2027-02-01T10:00:00+00:00"},
    ).json()
    slot_id = slot["id"]
    assert client.post(f"/api/v1/care/slots/{slot_id}/book", headers=_hdr("patient_1")).status_code == 200

    # Admin checks in patient -> creates queue entry & sets slot checked_in
    assert client.patch(f"/api/v1/admin/appointments/{slot_id}/check-in", headers=_hdr("admin_1")).status_code == 200

    # Doctor 1 sees the appointment and live queue entry; Doctor 2 cannot modify Doctor 1's appointment!
    assert len(client.get("/api/v1/doctor/appointments", headers=_hdr("doc_1")).json()) == 1
    assert client.patch(f"/api/v1/doctor/appointments/{slot_id}/confirm", headers=_hdr("doc_2")).status_code == 404

    q = client.get("/api/v1/doctor/queue/today", headers=_hdr("doc_1")).json()
    assert q["waiting_count"] == 1
    qid = q["entries"][0]["id"]
    assert client.patch(f"/api/v1/doctor/queue/{qid}/call", headers=_hdr("doc_1")).json()["status"] == "called"

    # 4. Consent enforcement: BEFORE consent, Doctor 1 cannot open medical records or AI summary (403)
    assert client.get(f"/api/v1/doctor/patients/{pid}/records", headers=_hdr("doc_1")).status_code == 403
    assert client.post("/api/v1/doctor/ai/patient-summary", headers=_hdr("doc_1"), json={"patientId": pid}).status_code == 403

    # Patient grants consent to Doctor 1
    consent = client.post(
        "/api/v1/consents",
        headers=_hdr("patient_1"),
        json={"patient_id": pid, "grantee_email": "doc_1@example.com", "grantee_role": "doctor", "scope": "passport_and_twin_read"},
    )
    assert consent.status_code == 200

    # Doctor 1 now reviews report, reads original PDF, runs AI summary & grounded Q&A
    assert client.get(f"/api/v1/doctor/patients/{pid}/records", headers=_hdr("doc_1")).status_code == 200
    assert client.get(f"/api/v1/doctor/reports/{report_id}/file", headers=_hdr("doc_1")).content.startswith(b"%PDF-")
    # Need passport_read_and_verify OR let's grant verify scope too when testing lab review:
    client.post(
        "/api/v1/consents",
        headers=_hdr("patient_1"),
        json={"patient_id": pid, "grantee_email": "doc_1@example.com", "grantee_role": "doctor", "scope": "passport_read_and_verify"},
    )
    rev = client.patch(
        f"/api/v1/doctor/reports/{report_id}/review",
        headers=_hdr("doc_1"),
        json={"review_status": "reviewed", "comment": "Fasting glucose elevated; advise repeat"},
    )
    assert rev.status_code == 200
    assert rev.json()["labs_verified"] is True

    ai_sum = client.post("/api/v1/doctor/ai/patient-summary", headers=_hdr("doc_1"), json={"patientId": pid}).json()
    assert ai_sum["requiresDoctorReview"] is True
    assert report_id in ai_sum["sources"]

    ai_qa = client.post(
        "/api/v1/doctor/ai/ask",
        headers=_hdr("doc_1"),
        json={"patientId": pid, "question": "What is the Blood Glucose Fasting value?", "reportIds": [report_id]},
    ).json()
    assert ai_qa["requiresDoctorReview"] is True

    # 5. Consultation draft -> vitals -> finalise -> immutable protection + addendum
    consult = client.post(
        "/api/v1/doctor/consultations",
        headers=_hdr("doc_1"),
        json={
            "patientId": pid,
            "appointmentId": slot_id,
            "chiefComplaint": "Elevated fasting glucose",
            "symptoms": ["Fatigue"],
            "vitals": {"bloodPressure": "124/82", "heartRate": 76},
            "diagnosis": ["Impaired Fasting Glucose"],
            "treatmentPlan": "Dietary adjustment and follow-up HbA1c",
        },
    ).json()
    cid = consult["id"]
    assert consult["status"] == "DRAFT"
    fin = client.post(f"/api/v1/doctor/consultations/{cid}/finalise", headers=_hdr("doc_1")).json()
    assert fin["status"] == "FINALISED"
    # Finalised consultations cannot be overwritten directly
    assert client.patch(f"/api/v1/doctor/consultations/{cid}", headers=_hdr("doc_1"), json={"notes": "Overwrite"}).status_code == 409
    assert client.post(f"/api/v1/doctor/consultations/{cid}/addendum", headers=_hdr("doc_1"), json={"note": "Addendum: recheck in 4 weeks"}).json()["status"] == "AMENDED"

    # Linked appointment & queue now reflect completion!
    assert db.appointment_slots.find_one({"_id": slot_id})["status"] == "completed"
    assert db.queue_entries.find_one({"_id": qid})["status"] == "completed"

    # 6. Prescription -> Finalise syncs to Patient Passport & generates valid PDF
    rx = client.post(
        "/api/v1/doctor/prescriptions",
        headers=_hdr("doc_1"),
        json={
            "patientId": pid,
            "consultationId": cid,
            "medicines": [{"name": "Vitamin D3", "dosage": "1000 IU", "frequency": "Once daily", "duration": "30 days", "route": "Oral"}],
        },
    ).json()
    rx_fin = client.post(f"/api/v1/doctor/prescriptions/{rx['id']}/finalise", headers=_hdr("doc_1")).json()
    assert rx_fin["status"] == "ACTIVE"
    pdf_resp = client.get(f"/api/v1/doctor/prescriptions/{rx['id']}/pdf", headers=_hdr("doc_1"))
    assert pdf_resp.status_code == 200 and pdf_resp.content.startswith(b"%PDF-")

    # Patient Passport sees the consultation and prescribed medicine!
    passport = client.get(f"/api/v1/passport/{pid}", headers=_hdr("patient_1")).json()
    assert any("Vitamin D3" in m.get("DESCRIPTION", "") for m in passport["medications"])
    assert any("Impaired Fasting Glucose" in c.get("DESCRIPTION", "") for c in passport["consultations"])

    # 7. Follow-up creates shared appointment & Doctor Leave Request flows to Admin approval!
    fu = client.post(
        "/api/v1/doctor/follow-ups",
        headers=_hdr("doc_1"),
        json={"patientId": pid, "consultationId": cid, "followUpDate": "2027-03-01", "reason": "Repeat HbA1c"},
    ).json()
    fu_appt = client.post(f"/api/v1/doctor/follow-ups/{fu['id']}/appointment", headers=_hdr("doc_1"), json={"scheduled_at": "2027-03-01T10:00:00+00:00"})
    assert fu_appt.status_code == 201

    leave = client.post(
        "/api/v1/doctor/leave-requests",
        headers=_hdr("doc_1"),
        json={"start_date": "2027-04-10", "end_date": "2027-04-12", "reason": "Medical conference"},
    ).json()
    assert len(client.get("/api/v1/admin/leave-requests", headers=_hdr("admin_1")).json()) == 1
    assert client.patch(f"/api/v1/admin/leave-requests/{leave['id']}/approved", headers=_hdr("admin_1")).json()["status"] == "approved"
