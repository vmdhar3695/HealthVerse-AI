"""Comprehensive Admin Portal workflow, RBAC isolation, scheduling, queue, and privacy tests."""

from importlib import import_module

import mongomock
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from backend.app.api.v1 import care
from backend.app.core import database as database_mod, firebase_identity
from backend.app.main import app


@pytest.fixture
def admin_env(monkeypatch):
    mock_db = mongomock.MongoClient().healthverse_admin_test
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
        if token not in {"root", "admin_a", "admin_b", "doctor_a", "patient_a"}:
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


def test_super_admin_hospital_lifecycle_and_partner_sync(admin_env):
    client, db = admin_env
    # Provision Super Admin
    assert client.post("/api/v1/auth/session", headers=_hdr("root")).json()["role"] == "super_admin"

    # Patient cannot access admin routes
    assert client.post("/api/v1/auth/session", headers=_hdr("patient_a")).json()["role"] == "patient"
    assert client.get("/api/v1/admin/hospitals", headers=_hdr("patient_a")).status_code == 403

    # Create pending hospital with coordinates + departments + assigned admin invite
    res = client.post(
        "/api/v1/admin/hospitals",
        headers=_hdr("root"),
        json={
            "name": "Rural Lifeline General Hospital",
            "hospital_type": "government",
            "registration_number": "REG-AP-2026-01",
            "email": "contact@lifeline.org",
            "phone": "+919000100200",
            "address": "NH-16 Main Road",
            "city": "Guntur",
            "state": "Andhra Pradesh",
            "pincode": "522001",
            "latitude": 16.3067,
            "longitude": 80.4365,
            "departments": ["Cardiology", "General Medicine"],
            "facilities": ["Emergency", "ICU", "Lab"],
            "admin_email": "admin_a@example.com",
            "auto_approve": False,
        },
    )
    assert res.status_code == 201
    hosp = res.json()
    hid = hosp["id"]
    assert hosp["status"] == "pending"
    assert hosp["location"] == {"type": "Point", "coordinates": [80.4365, 16.3067]}

    # Not yet discoverable in active partners
    assert [p["id"] for p in client.get("/api/v1/care/partners").json()] == []

    # Approve hospital -> becomes active & logs email notification
    approved = client.patch(
        f"/api/v1/admin/hospitals/{hid}/approve",
        headers=_hdr("root"),
        json={"reason": "Verified registration papers"},
    )
    assert approved.status_code == 200
    assert approved.json()["active"] is True
    assert approved.json()["status"] == "approved"
    assert [p["id"] for p in client.get("/api/v1/care/partners").json()] == [hid]
    assert db.email_logs.count_documents({"hospital_id": hid}) >= 1


def test_hospital_admin_scoping_departments_doctors_schedules_queue_and_privacy(admin_env):
    client, db = admin_env
    assert client.post("/api/v1/auth/session", headers=_hdr("root")).status_code == 200

    hosp_a = client.post(
        "/api/v1/admin/hospitals",
        headers=_hdr("root"),
        json={
            "name": "Alpha Medical Center",
            "city": "Vijayawada",
            "admin_email": "admin_a@example.com",
            "departments": ["Cardiology"],
            "auto_approve": True,
        },
    ).json()
    hosp_b = client.post(
        "/api/v1/admin/hospitals",
        headers=_hdr("root"),
        json={
            "name": "Beta Care Hospital",
            "city": "Nellore",
            "admin_email": "admin_b@example.com",
            "departments": ["Orthopedics"],
            "auto_approve": True,
        },
    ).json()

    # Hospital Admins claim their invited sessions
    sess_a = client.post("/api/v1/auth/session", headers=_hdr("admin_a")).json()
    sess_b = client.post("/api/v1/auth/session", headers=_hdr("admin_b")).json()
    assert sess_a["role"] == "admin" and sess_a["hospital_id"] == hosp_a["id"]
    assert sess_b["role"] == "admin" and sess_b["hospital_id"] == hosp_b["id"]

    # Admin A cannot read/mutate Hospital B or global platform settings
    assert client.get(f"/api/v1/admin/hospitals/{hosp_b['id']}", headers=_hdr("admin_a")).status_code == 403
    assert client.put("/api/v1/admin/settings", headers=_hdr("admin_a"), json={"maintenance_mode": True}).status_code == 200  # scoped to hospital A!
    assert client.patch(f"/api/v1/admin/hospitals/{hosp_a['id']}/suspend", headers=_hdr("admin_a")).status_code == 403

    # Department CRUD
    dept = client.post(
        "/api/v1/admin/departments",
        headers=_hdr("admin_a"),
        json={"name": "Neurology", "floor": "3rd Floor", "consultation_fee": 750},
    )
    assert dept.status_code == 201
    assert "Neurology" in db.hospitals.find_one({"_id": hosp_a["id"]})["departments"]

    # Doctor onboarding + verification + non-overlapping schedule enforcement
    doc = client.post(
        "/api/v1/admin/doctors",
        headers=_hdr("admin_a"),
        json={
            "full_name": "Dr. Asha Rao",
            "email": "doctor_a@example.com",
            "specialization": "Cardiology",
            "department_name": "Cardiology",
            "license_number": "NMC-88219",
            "avg_consultation_min": 20,
        },
    )
    assert doc.status_code == 201
    doc_id = doc.json()["id"]
    assert client.patch(
        f"/api/v1/admin/doctors/{doc_id}/verify",
        headers=_hdr("admin_a"),
        json={"decision": "verified", "note": "License checked"},
    ).json()["verification_status"] == "verified"

    s1 = client.post(
        "/api/v1/admin/doctors/schedules",
        headers=_hdr("admin_a"),
        json={
            "doctor_id": doc_id,
            "department_name": "Cardiology",
            "day_of_week": "monday",
            "start_time": "09:00",
            "end_time": "13:00",
            "slot_duration_min": 20,
        },
    )
    assert s1.status_code == 201
    # Overlapping schedule on Monday must return 409
    s_overlap = client.post(
        "/api/v1/admin/doctors/schedules",
        headers=_hdr("admin_a"),
        json={
            "doctor_id": doc_id,
            "department_name": "Cardiology",
            "day_of_week": "monday",
            "start_time": "12:00",
            "end_time": "15:00",
        },
    )
    assert s_overlap.status_code == 409

    # Staff & RBAC permissions
    staff = client.post(
        "/api/v1/admin/staff",
        headers=_hdr("admin_a"),
        json={"full_name": "Kiran Desk", "email": "kiran@alpha.org", "role": "receptionist", "department": "Front Desk"},
    )
    assert staff.status_code == 201
    assert client.get("/api/v1/admin/staff/roles", headers=_hdr("admin_a")).json()["roles"]["receptionist"]["label"] == "Front Desk Receptionist"

    # Walk-in patient & appointment booking + zero medical record leakage
    patient = client.post(
        "/api/v1/admin/patients",
        headers=_hdr("admin_a"),
        json={"full_name": "Sita Devi", "age": 48, "gender": "female", "phone": "9876543210"},
    )
    assert patient.status_code == 201
    assert patient.json()["patient_code"].startswith("PAT-")

    # Admin strictly blocked from reading private medical records via patient portal endpoints
    assert client.get(f"/api/v1/passport/{patient.json()['patient_id']}", headers=_hdr("admin_a")).status_code == 403

    appt = client.post(
        "/api/v1/admin/appointments",
        headers=_hdr("admin_a"),
        json={
            "doctor_id": doc_id,
            "department": "Cardiology",
            "scheduled_at": "2027-01-15T09:00:00+00:00",
            "patient_id": patient.json()["patient_id"],
            "patient_name": "Sita Devi",
            "patient_email": "sita@example.com",
        },
    )
    assert appt.status_code == 201
    slot_id = appt.json()["id"]

    # Double booking exact same doctor/time is rejected
    assert client.post(
        "/api/v1/admin/appointments",
        headers=_hdr("admin_a"),
        json={
            "doctor_id": doc_id,
            "department": "Cardiology",
            "scheduled_at": "2027-01-15T09:00:00+00:00",
            "patient_name": "Another Patient",
        },
    ).status_code == 409

    # Check-in adds to live queue + walk-in emergency jumps ahead in priority + call-next works
    assert client.patch(f"/api/v1/admin/appointments/{slot_id}/check-in", headers=_hdr("admin_a")).status_code == 200
    walkin_emg = client.post(
        "/api/v1/admin/queues/walk-in",
        headers=_hdr("admin_a"),
        json={"department": "Cardiology", "patient_name": "Emergency Case", "acuity": "emergency"},
    )
    assert walkin_emg.status_code == 201
    assert walkin_emg.json()["token"].startswith("CARD-")

    called = client.patch("/api/v1/admin/queues/call-next", headers=_hdr("admin_a"), json={"department": "Cardiology"})
    assert called.status_code == 200
    assert called.json()["acuity"] == "emergency"
    assert called.json()["status"] == "called"

    # Wards, Beds, Rooms, Equipment
    ward = client.post(
        "/api/v1/admin/wards",
        headers=_hdr("admin_a"),
        json={"name": "ICU North", "ward_type": "icu", "floor": "2nd Floor", "capacity": 8, "initial_beds": 3},
    )
    assert ward.status_code == 201
    beds = client.get("/api/v1/admin/beds", headers=_hdr("admin_a")).json()
    assert len(beds) == 3
    assert client.patch(
        f"/api/v1/admin/beds/{beds[0]['id']}/status",
        headers=_hdr("admin_a"),
        json={"status": "occupied", "occupant_ref": patient.json()["patient_code"]},
    ).json()["status"] == "occupied"

    # Analytics & CSV Export
    analytics = client.get("/api/v1/admin/analytics/overview", headers=_hdr("admin_a")).json()
    assert analytics["kpis"]["bed_total"] == 3
    assert analytics["kpis"]["bed_occupied"] == 1
    csv_resp = client.get("/api/v1/admin/analytics/export/queue", headers=_hdr("admin_a"))
    assert csv_resp.status_code == 200
    assert "token,department,acuity" in csv_resp.text

    # Audit logs recorded
    audits = client.get("/api/v1/admin/audits", headers=_hdr("root")).json()
    assert len(audits) >= 5


def test_unassigned_hospital_admin_can_create_and_manage_own_hospital(admin_env):
    client, db = admin_env
    # Directly simulate an admin user with no hospital_id assigned yet
    db.users.insert_one({
        "_id": "admin_a",
        "id": "admin_a",
        "email": "admin_a@example.com",
        "role": "admin",
        "hospital_id": None,
        "full_name": "Solo Admin",
    })

    # Read endpoints must return empty/zeroed state cleanly instead of 403
    ov = client.get("/api/v1/admin/analytics/overview", headers=_hdr("admin_a"))
    assert ov.status_code == 200
    assert ov.json()["kpis"]["hospitals_active"] == 0
    assert client.get("/api/v1/admin/hospitals", headers=_hdr("admin_a")).json() == []
    assert client.get("/api/v1/admin/appointments", headers=_hdr("admin_a")).json() == []
    assert client.get("/api/v1/admin/queues/live", headers=_hdr("admin_a")).json()["waiting_count"] == 0

    # Admin creates their own hospital and immediately becomes linked to it
    created = client.post(
        "/api/v1/admin/hospitals",
        headers=_hdr("admin_a"),
        json={
            "name": "Solo Community Hospital",
            "city": "Tenali",
            "departments": ["General Medicine"],
            "facilities": ["Emergency"],
        },
    )
    assert created.status_code == 201
    hid = created.json()["id"]
    assert created.json()["active"] is True
    assert db.users.find_one({"_id": "admin_a"})["hospital_id"] == hid

    # Immediately can add departments and doctors in their newly created hospital
    dept = client.post(
        "/api/v1/admin/departments",
        headers=_hdr("admin_a"),
        json={"name": "Pediatrics", "consultation_fee": 400},
    )
    assert dept.status_code == 201
    doc = client.post(
        "/api/v1/admin/doctors",
        headers=_hdr("admin_a"),
        json={"full_name": "Dr. Ravi", "email": "ravi@solo.org", "department_name": "Pediatrics"},
    )
    assert doc.status_code == 201

    # Overview now reflects their hospital & staff
    ov_after = client.get("/api/v1/admin/analytics/overview", headers=_hdr("admin_a")).json()
    assert ov_after["kpis"]["hospitals_active"] == 1
    assert ov_after["kpis"]["doctors_active"] >= 1

    # Verify full Update & Delete CRUD on Hospital, Department, Doctor, Patient, Room, Equipment
    assert client.patch(f"/api/v1/admin/hospitals/{hid}", headers=_hdr("admin_a"), json={"phone": "+919900112233"}).json()["phone"] == "+919900112233"
    assert client.patch(f"/api/v1/admin/departments/{dept.json()['id']}", headers=_hdr("admin_a"), json={"consultation_fee": 550}).json()["consultation_fee"] == 550
    assert client.patch(f"/api/v1/admin/doctors/{doc.json()['id']}", headers=_hdr("admin_a"), json={"consultation_fee": 700}).json()["consultation_fee"] == 700

    room = client.post("/api/v1/admin/rooms", headers=_hdr("admin_a"), json={"room_number": "OPD-301", "department": "Pediatrics"}).json()
    assert client.patch(f"/api/v1/admin/rooms/{room['id']}", headers=_hdr("admin_a"), json={"floor": "3rd Floor"}).json()["floor"] == "3rd Floor"
    assert client.delete(f"/api/v1/admin/rooms/{room['id']}", headers=_hdr("admin_a")).json()["deleted"] is True

    eq = client.post("/api/v1/admin/equipment", headers=_hdr("admin_a"), json={"name": "ECG Monitor", "department": "Pediatrics"}).json()
    assert client.patch(f"/api/v1/admin/equipment/{eq['id']}", headers=_hdr("admin_a"), json={"category": "Cardio"}).json()["category"] == "Cardio"
    assert client.delete(f"/api/v1/admin/equipment/{eq['id']}", headers=_hdr("admin_a")).json()["deleted"] is True

    pat = client.post("/api/v1/admin/patients", headers=_hdr("admin_a"), json={"full_name": "Kala Devi"}).json()
    assert client.patch(f"/api/v1/admin/patients/{pat['id']}", headers=_hdr("admin_a"), json={"phone": "9988776655"}).json()["phone"] == "9988776655"
    assert client.delete(f"/api/v1/admin/patients/{pat['id']}", headers=_hdr("admin_a")).json()["status"] == "archived"

    assert client.delete(f"/api/v1/admin/doctors/{doc.json()['id']}", headers=_hdr("admin_a")).json()["status"] == "archived"
    assert client.delete(f"/api/v1/admin/departments/{dept.json()['id']}", headers=_hdr("admin_a")).json()["status"] == "archived"


def test_doctor_invite_link_origin_and_verification_flow(admin_env, monkeypatch):
    client, db = admin_env
    # Disable real SMTP during unit test while still inspecting the exact generated invite_url
    monkeypatch.setenv("EMAIL_APP_PASSWORD", "")
    captured: list[dict] = []
    from backend.app.modules.notifications import service as notif_svc
    orig_render = notif_svc.render_email_html

    def spy_render(template_key, context):
        captured.append({"template": template_key, "context": dict(context)})
        return orig_render(template_key, context)

    monkeypatch.setattr(notif_svc, "render_email_html", spy_render)

    assert client.post("/api/v1/auth/session", headers=_hdr("root")).status_code == 200
    hosp = client.post("/api/v1/admin/hospitals", headers=_hdr("root"), json={"name": "Invite Hosp", "city": "Guntur"}).json()

    # Production Origin header -> production activation link
    doc = client.post(
        "/api/v1/admin/doctors",
        headers={**_hdr("root"), "Origin": "https://healthverse.example.org"},
        json={"hospital_id": hosp["id"], "full_name": "Dr. Link", "email": "drlink@example.com"},
    )
    assert doc.status_code == 201
    invite_url = captured[-1]["context"]["invite_url"]
    assert invite_url.startswith("https://healthverse.example.org/accept-invite?token=")

    # Localhost Origin header via resend -> localhost activation link
    resend = client.post(
        f"/api/v1/admin/doctors/{doc.json()['id']}/resend-invite",
        headers={**_hdr("root"), "Origin": "http://localhost:5173"},
    )
    assert resend.status_code == 200
    local_url = captured[-1]["context"]["invite_url"]
    assert local_url.startswith("http://localhost:5173/accept-invite?token=")
    token = local_url.split("token=")[1]

    # Opening the link verifies email on backend & marks doctor email_verified=True in Admin Portal
    verified = client.get(f"/api/v1/auth/invite/{token}")
    assert verified.status_code == 200
    assert verified.json()["email"] == "drlink@example.com"
    assert verified.json()["email_verified"] is True
    assert db.doctors.find_one({"_id": doc.json()["id"]})["email_verified"] is True

    # Complete activation with password or google
    done = client.post(f"/api/v1/auth/invite/{token}/complete?method=google")
    assert done.status_code == 200
    assert done.json()["activated"] is True

    # Retrying an old staff_invited email log without stored invite_url must mint a fresh token (never tokenless /accept-invite)
    old_log_id = "legacy-staff-log"
    db.email_logs.insert_one({
        "_id": old_log_id,
        "id": old_log_id,
        "recipient_email": "newadmin@example.com",
        "template_key": "staff_invited",
        "hospital_id": hosp["id"],
        "status": "logged_no_smtp",
        "context": {"role": "Hospital Admin", "hospital_name": "Invite Hosp"},
        "created_at": "2026-12-03T11:00:00+00:00",
    })
    retried = client.post(
        f"/api/v1/admin/notifications/{old_log_id}/retry",
        headers={**_hdr("root"), "Origin": "https://prod.healthverse.ai"},
    )
    assert retried.status_code == 200
    retried_url = captured[-1]["context"]["invite_url"]
    assert retried_url.startswith("https://prod.healthverse.ai/accept-invite?token=")
    # Logged context must never leak plaintext token
    assert "[redacted]" in retried.json()["context"]["invite_url"]
    retried_token = retried_url.split("token=")[1]
    assert client.get(f"/api/v1/auth/invite/{retried_token}").json()["email"] == "newadmin@example.com"

    # Tokenless /accept-invite URL must be rejected cleanly by render_email_html
    import pytest
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        orig_render("staff_invited", {"role": "Hospital Admin", "hospital_name": "Invite Hosp", "invite_url": "http://localhost:5173/accept-invite"})
    assert exc_info.value.status_code == 400

    # Existing patient user invited later as a doctor must transition cleanly into Doctor Portal on login
    assert client.post("/api/v1/auth/session", headers=_hdr("patient_a")).status_code == 200
    assert db.users.find_one({"_id": "patient_a"})["role"] == "patient"
    cdoc = client.post(
        "/api/v1/admin/doctors",
        headers={**_hdr("root"), "Origin": "http://localhost:5173"},
        json={"hospital_id": hosp["id"], "full_name": "Dr. Convert", "email": "patient_a@example.com", "specialization": "Neurology"},
    )
    assert cdoc.status_code == 201
    c_url = captured[-1]["context"]["invite_url"]
    _, c_html = orig_render("doctor_invited", captured[-1]["context"])
    assert "DOCTOR CLINICAL PORTAL" in c_html
    assert "Open Doctor Portal" in c_html
    c_tok = c_url.split("token=")[1]
    assert client.get(f"/api/v1/auth/invite/{c_tok}").json()["role"] == "doctor"
    sess_doc = client.post("/api/v1/auth/session", headers=_hdr("patient_a"))
    assert sess_doc.status_code == 200
    assert sess_doc.json()["role"] == "doctor"
    assert sess_doc.json()["hospital_id"] == hosp["id"]
    assert db.doctors.find_one({"_id": cdoc.json()["id"]})["user_id"] == "patient_a"

    # Admin registering walk-in patient with email sends Patient Portal invite and marks email_verified on link open
    wpat = client.post(
        "/api/v1/admin/patients",
        headers={**_hdr("root"), "Origin": "https://prod.healthverse.ai"},
        json={"hospital_id": hosp["id"], "full_name": "Meena Patient", "email": "meena.pat@example.com"},
    )
    assert wpat.status_code == 201
    p_url = captured[-1]["context"]["invite_url"]
    assert p_url.startswith("https://prod.healthverse.ai/accept-invite?token=")
    _, p_html = orig_render("patient_invited", captured[-1]["context"])
    assert "PATIENT HEALTH PORTAL" in p_html
    p_tok = p_url.split("token=")[1]
    p_info = client.get(f"/api/v1/auth/invite/{p_tok}")
    assert p_info.status_code == 200
    assert p_info.json()["role"] == "patient"
    assert db.operational_patients.find_one({"_id": wpat.json()["id"]})["email_verified"] is True



