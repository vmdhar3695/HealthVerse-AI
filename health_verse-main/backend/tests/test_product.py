"""Product workflow using an isolated MongoDB test double and simulated Firebase identities."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from importlib import import_module

import mongomock
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from fpdf import FPDF

from backend.app.api.v1 import care
from backend.app.core import firebase_identity
from backend.app.main import app
from ml.rag import generation


@pytest.fixture
def product(monkeypatch):
    database = mongomock.MongoClient().healthverse_test
    router = import_module("backend.app.api.v1.router")
    for name in (
        "backend.app.api.v1.router", "backend.app.api.v1.care", "backend.app.core.firebase_identity",
        "backend.app.modules.consent.service", "backend.app.modules.health_passport.service",
        "backend.app.modules.healthtwin.service", "backend.app.modules.rag.service",
        "backend.app.repositories.mongo_repo",
    ):
        module = import_module(name)
        if hasattr(module, "db"):
            monkeypatch.setattr(module, "db", database)
    monkeypatch.setattr(router, "DEMO_MODE", False)
    monkeypatch.setenv("FIREBASE_BOOTSTRAP_ADMIN_UID", "root")
    monkeypatch.setattr(care, "CORS_ORIGINS", ["http://localhost:5173"])

    def verify(token):
        if token not in {"root", "staff", "doctor", "patient", "other", "outside"}:
            raise HTTPException(401, "Invalid test identity")
        return {"uid": token, "email": f"{token}@example.com", "email_verified": True, "name": token.title(), "firebase": {"sign_in_provider": "google.com"}}

    monkeypatch.setattr(router, "verified_identity", verify)
    monkeypatch.setattr(firebase_identity, "verified_identity", verify)
    with TestClient(app) as client:
        yield client, database


def headers(identity):
    return {"Authorization": f"Bearer {identity}"}


def provision(client, identity, expected_role):
    response = client.post("/api/v1/auth/session", headers=headers(identity))
    assert response.status_code == 200, response.text
    assert response.json()["role"] == expected_role
    return response.json()


def test_access_is_closed_by_default(product):
    client, _ = product
    assert client.post("/api/v1/auth/demo/super_admin").status_code == 404
    assert client.get("/api/v1/patients").status_code == 401
    assert client.get("/api/v1/twin/unknown").status_code == 401
    assert client.get("/api/v1/audit-logs").status_code == 401
    account = provision(client, "patient", "patient")
    assert account["patient_id"]
    assert client.get("/api/v1/twin/another", headers=headers("patient")).status_code == 403
    twin = client.get("/api/v1/twin/" + account["patient_id"], headers=headers("patient"))
    assert twin.status_code == 200, twin.text
    assert twin.json()["state"]["age"] is None
    assert twin.json()["state"]["sbp"] is None
    assert twin.json()["risks"] == {}
    assert client.get("/api/v1/super-admin/users", headers=headers("patient")).status_code == 403


def test_verified_google_users_open_the_correct_workspace(product):
    client, database = product
    fresh = provision(client, "patient", "patient")
    assert fresh["patient_id"] == "firebase:patient"
    assert database.patients.count_documents({"_id": fresh["patient_id"]}) == 1
    hospital = {"_id": "partner-clinic", "active": True}
    database.hospitals.insert_one(hospital)
    for identity, role in (("doctor", "doctor"), ("staff", "admin")):
        database.staff_invitations.insert_one({
            "_id": f"{identity}@example.com", "role": role, "hospital_id": hospital["_id"],
        })
        staff = provision(client, identity, role)
        assert staff["hospital_id"] == hospital["_id"]
        assert staff["patient_id"] is None
        assert provision(client, identity, role) == staff
    assert provision(client, "patient", "patient") == fresh
    assert database.patients.count_documents({}) == 1


def test_booking_consent_and_live_visit(product, tmp_path):
    client, database = product
    provision(client, "root", "super_admin")
    hospital = client.post("/api/v1/care/partners", headers=headers("root"), json={"name": "Health Centre", "city": "Guntur"}).json()
    other_hospital = client.post("/api/v1/care/partners", headers=headers("root"), json={"name": "Other Centre", "city": "Guntur"}).json()
    for identity, role, hospital_id in (("staff", "admin", hospital["id"]), ("doctor", "doctor", hospital["id"]), ("outside", "admin", other_hospital["id"])):
        response = client.post("/api/v1/care/staff", headers=headers("root"), json={"email": f"{identity}@example.com", "role": role, "hospital_id": hospital_id})
        assert response.status_code == 201, response.text
        provision(client, identity, role)
    attendees = ["patient", "other"]
    for identity in attendees:
        provision(client, identity, "patient")
    when = datetime.now(timezone.utc) + timedelta(days=1)
    response = client.post("/api/v1/care/slots", headers=headers("staff"), json={"doctor_id": "doctor", "department": "Primary care", "scheduled_at": when.isoformat()})
    assert response.status_code == 201, response.text
    slot = response.json()["id"]
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda identity: client.post(f"/api/v1/care/slots/{slot}/book", headers=headers(identity)), attendees))
    assert sorted(item.status_code for item in results) == [200, 409], ([item.text for item in results], list(database.appointment_slots.find()))
    winner = attendees[0] if results[0].status_code == 200 else attendees[1]
    patient_id = "firebase:" + winner
    assert client.get("/api/v1/care/visits", headers=headers("outside")).json() == []
    assert client.patch(f"/api/v1/care/visits/{slot}", headers=headers("outside"), json={"status": "checked_in"}).status_code == 409
    assert client.get(f"/api/v1/passport/{patient_id}", headers=headers("doctor")).status_code == 403
    consent = client.post("/api/v1/consents", headers=headers(winner), json={"patient_id": patient_id, "grantee_email": "doctor@example.com"})
    assert consent.status_code == 200, consent.text
    assert client.get(f"/api/v1/passport/{patient_id}", headers=headers("doctor")).status_code == 200
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    pdf.cell(0, 10, "Glucose [2339-0]: 95 mg/dL (Date: 2026-01-01)")
    chart = tmp_path / "lab.pdf"
    pdf.output(str(chart))
    raw = chart.read_bytes()
    document = client.post(f"/api/v1/documents/{patient_id}", headers=headers(winner),
                           files={"file": ("sample.pdf", raw, "application/pdf")})
    assert document.status_code == 200, document.text
    doc_id = document.json()["id"]
    assert client.get(f"/api/v1/documents/{doc_id}/original", headers=headers(winner)).content == raw
    assert client.get(f"/api/v1/documents/{doc_id}/original", headers=headers("outside")).status_code == 403
    assert client.patch(f"/api/v1/documents/{doc_id}/verify", headers=headers("doctor"), json={"verified": True}).status_code == 403
    verify_consent = client.post("/api/v1/consents", headers=headers(winner), json={
        "patient_id": patient_id, "grantee_email": "doctor@example.com", "scope": "passport_read_and_verify",
    })
    assert verify_consent.status_code == 200, verify_consent.text
    response = client.patch(f"/api/v1/documents/{doc_id}/verify", headers=headers("doctor"), json={"verified": True})
    assert response.status_code == 200, response.text
    assert client.get(f"/api/v1/twin/{patient_id}", headers=headers(winner)).json()["state"]["glucose"] == 95
    with client.websocket_connect("/api/v1/care/live", headers={"Origin": "http://localhost:5173"}) as socket:
        socket.send_text(winner)
        assert socket.receive_json()[0]["status"] == "booked"
        assert client.patch(f"/api/v1/care/visits/{slot}", headers=headers("staff"), json={"status": "checked_in"}).status_code == 200
        socket.send_text(winner)
        assert socket.receive_json()[0]["status"] == "checked_in"
    for status in ("in_consultation", "completed"):
        response = client.patch(f"/api/v1/care/visits/{slot}", headers=headers("doctor"), json={"status": status, "consultation_note": "Follow-up discussed"})
        assert response.status_code == 200, response.text
        assert "consultation_note" not in response.json()
    passport = client.get(f"/api/v1/passport/{patient_id}", headers=headers(winner)).json()
    assert passport["consultations"][0]["DESCRIPTION"] == "Follow-up discussed"
    assert client.delete("/api/v1/consents/" + consent.json()["id"], headers=headers(winner)).status_code == 200
    assert client.delete("/api/v1/consents/" + verify_consent.json()["id"], headers=headers(winner)).status_code == 200
    assert client.get(f"/api/v1/passport/{patient_id}", headers=headers("doctor")).status_code == 403


def test_openai_output_cannot_replace_excerpts(monkeypatch):
    monkeypatch.setattr(generation, "retrieve_grounded_chunks", lambda *_: [
        {"document": "report.pdf", "page": 2, "excerpt": "Recorded value: 12 units"}
    ])
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    result = generation.grounded_qa([], "What value was recorded?")
    assert "report.pdf, p.2" in result["answer"]
    assert "12 units" in result["answer"]
    assert result["mode"] == "extractive_rrf_grounded"

@pytest.mark.parametrize("account, status", [
    ({"localId": "firebase-user", "email": "test@example.com", "emailVerified": True, "validSince": "90"}, 200),
    ({"localId": "firebase-user", "email": "test@example.com", "emailVerified": True, "validSince": "110"}, 401),
    ({"localId": "firebase-user", "email": "test@example.com", "emailVerified": True, "disabled": True}, 401),
    ({"localId": "different-user", "email": "test@example.com", "emailVerified": True}, 401),
    ({"localId": "firebase-user", "email": "different@example.com", "emailVerified": True}, 403),
])
def test_firebase_web_key_checks_current_account(monkeypatch, account, status):
    import httpx

    monkeypatch.delenv("FIREBASE_CREDENTIALS_FILE", raising=False)
    monkeypatch.delenv("GOOGLE_APPLICATION_CREDENTIALS", raising=False)
    monkeypatch.setenv("FIREBASE_WEB_API_KEY", "test-web-key")
    monkeypatch.setenv("FIREBASE_PROJECT_ID", "test-project")
    monkeypatch.setattr(firebase_identity, "verify_firebase_token", lambda token, request, audience: {
        "sub": "firebase-user", "iss": "https://securetoken.google.com/test-project", "aud": audience,
        "auth_time": 100, "email": "test@example.com", "email_verified": True,
    })
    monkeypatch.setattr(firebase_identity.httpx, "post", lambda *args, **kwargs: httpx.Response(200, json={"users": [account]}))
    if status == 200:
        assert firebase_identity.verified_identity("test-token")["uid"] == "firebase-user"
    else:
        with pytest.raises(HTTPException) as rejected:
            firebase_identity.verified_identity("test-token")
        assert rejected.value.status_code == status

def test_hospital_overview_is_tenant_scoped(product):
    client, database = product
    provision(client, "root", "super_admin")
    hospital = client.post("/api/v1/care/partners", headers=headers("root"), json={"name":"Care Centre","city":"Guntur"}).json()
    client.post("/api/v1/care/staff",headers=headers("root"),json={"email":"staff@example.com","role":"admin","hospital_id":hospital["id"]})
    provision(client,"staff","admin")
    now = datetime.now(timezone.utc).isoformat()
    database.appointment_slots.insert_many([
        {"id":"local","hospital_id":hospital["id"],"scheduled_at":now,"status":"checked_in","consultation_note":"private"},
        {"id":"remote","hospital_id":"another","scheduled_at":now,"status":"checked_in"},
    ])
    response = client.get("/api/v1/care/admin-overview",headers=headers("staff"))
    assert response.status_code == 200
    view = response.json()
    assert view["appointments"] == view["statuses"]["checked_in"] == view["trend"][-1]["count"] == 1
    assert view["queue"] == [{"id":"local","status":"checked_in"}]
    assert client.get("/api/v1/care/admin-overview",headers=headers("root")).status_code == 403


def test_partner_setup_stores_location_and_services(product):
    client, _ = product
    provision(client, "root", "super_admin")
    payload = {"name": "Care Centre", "city": "Guntur", "hospital_type": "private",
               "latitude": 16.3, "longitude": 80.4, "departments": ["General Medicine"],
               "facilities": ["Laboratory"]}
    response = client.post("/api/v1/care/partners", headers=headers("root"), json=payload)
    assert response.status_code == 201
    assert all(response.json()[key] == value for key, value in payload.items())
    payload.pop("longitude")
    assert client.post("/api/v1/care/partners", headers=headers("root"), json=payload).status_code == 422
