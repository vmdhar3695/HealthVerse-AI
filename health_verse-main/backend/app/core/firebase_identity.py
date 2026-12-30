"""Firebase identity and server-owned workspace provisioning."""
from functools import lru_cache
import logging
import os
from datetime import datetime, timezone

import firebase_admin
import httpx
from firebase_admin import auth, credentials
from firebase_admin.exceptions import FirebaseError
from fastapi import HTTPException
from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2.id_token import verify_firebase_token
from pymongo import ReturnDocument

from backend.app.core.database import db

logger = logging.getLogger("uvicorn.error")


@lru_cache
def firebase_app():
    project = os.getenv("FIREBASE_PROJECT_ID", "").strip()
    if not project:
        logger.error("Firebase sign-in unavailable: FIREBASE_PROJECT_ID is unset")
        raise HTTPException(503, "Sign-in is temporarily unavailable")
    try:
        path = os.getenv("FIREBASE_CREDENTIALS_FILE", "").strip()
        credential = credentials.Certificate(path) if path else credentials.ApplicationDefault()
        credential.get_credential()
        if credential.project_id and credential.project_id != project:
            raise ValueError("Firebase credential project mismatch")
        return firebase_admin.initialize_app(credential, {"projectId": project})
    except (ValueError, OSError, GoogleAuthError) as exc:
        logger.error("Firebase sign-in unavailable: Admin credentials could not be initialized (%s)", type(exc).__name__)
        raise HTTPException(503, "Sign-in is temporarily unavailable") from exc


def verify_web_identity(token, project, api_key):
    """Verify the signed token and check current account status with Firebase."""
    request = GoogleRequest()

    def fetch_certificate(url, **kwargs):
        return request(url, timeout=6, **kwargs)

    try:
        claims = verify_firebase_token(token, fetch_certificate, audience=project)
    except (ValueError, TypeError) as exc:
        raise HTTPException(401, "Please sign in again") from exc

    uid = claims.get("sub")
    auth_time = claims.get("auth_time")
    if (claims.get("iss") != f"https://securetoken.google.com/{project}"
            or claims.get("aud") != project
            or not isinstance(uid, str) or not 0 < len(uid) <= 128
            or type(auth_time) is not int
            or (claims.get("firebase") or {}).get("tenant")):
        raise HTTPException(401, "Please sign in again")

    response = httpx.post(
        "https://identitytoolkit.googleapis.com/v1/accounts:lookup",
        params={"key": api_key}, json={"idToken": token}, timeout=6,
    )
    data = response.json()
    if not response.is_success:
        code = data.get("error", {}).get("message", "").split(":", 1)[0]
        if code in {"INVALID_ID_TOKEN", "TOKEN_EXPIRED", "USER_DISABLED", "USER_NOT_FOUND"}:
            raise HTTPException(401, "Please sign in again")
        logger.warning("Firebase account lookup failed (HTTP %s)", response.status_code)
        raise HTTPException(503, "Sign-in is temporarily unavailable")

    account = next((item for item in data.get("users", []) if item.get("localId") == uid), None)
    if not account or account.get("disabled") or auth_time < int(account.get("validSince") or 0):
        raise HTTPException(401, "Please sign in again")
    if not account.get("emailVerified") or account.get("email") != claims.get("email"):
        raise HTTPException(403, "Refresh your verified email before continuing")
    return {**claims, "uid": uid}


def verified_identity(token):
    try:
        project = os.getenv("FIREBASE_PROJECT_ID", "").strip()
        web_key = (os.getenv("FIREBASE_WEB_API_KEY") or os.getenv("VITE_FIREBASE_API_KEY") or "").strip()
        if project and web_key and not (
            os.getenv("FIREBASE_CREDENTIALS_FILE", "").strip()
            or os.getenv("GOOGLE_APPLICATION_CREDENTIALS", "").strip()
        ):
            claims = verify_web_identity(token, project, web_key)
        else:
            claims = auth.verify_id_token(token, app=firebase_app(), check_revoked=True)
    except (auth.CertificateFetchError, OSError, httpx.HTTPError, GoogleAuthError) as exc:
        logger.warning("Firebase sign-in unavailable: Firebase verification dependency failed (%s)", type(exc).__name__)
        raise HTTPException(503, "Sign-in is temporarily unavailable") from exc
    except (auth.InvalidIdTokenError, auth.ExpiredIdTokenError, auth.RevokedIdTokenError, auth.UserDisabledError, auth.UserNotFoundError, ValueError) as exc:
        raise HTTPException(401, "Please sign in again") from exc
    except FirebaseError as exc:
        logger.warning("Firebase sign-in unavailable: Firebase Admin rejected the service request (%s)", type(exc).__name__)
        raise HTTPException(503, "Sign-in is temporarily unavailable") from exc
    if not claims.get("email_verified") or not claims.get("email"):
        raise HTTPException(403, "Verify your email before continuing")
    return claims


def _link_invited_profile(uid: str, email: str, role: str, patient_id: str | None) -> None:
    if role == "doctor":
        db.doctors.update_many(
            {"email": email, "status": {"$ne": "archived"}},
            {"$set": {"user_id": uid, "email_verified": True}},
        )
    elif role == "patient" and patient_id:
        db.patient_invitations.update_many(
            {"_id": email},
            {"$set": {"claimed_by": uid, "invite_claimed": True}},
        )
        db.operational_patients.update_many(
            {"email": email, "status": {"$ne": "archived"}},
            {"$set": {"user_id": uid, "firebase_patient_id": patient_id, "email_verified": True}},
        )


def workspace_user(identity, *, provision=False):
    uid = identity["uid"]
    email = identity["email"].strip().lower()
    user = db.users.find_one({"_id": uid})
    if provision and user and user.get("role") != "super_admin":
        # If an admin/super-admin recently issued a fresh unclaimed invitation for this verified email,
        # transition the workspace role & hospital assignment to match the invited portal (doctor or admin).
        pending_invite = db.staff_invitations.find_one_and_update(
            {"_id": email, "invite_claimed": False, "role": {"$in": ["doctor", "admin"]}},
            {"$set": {"claimed_by": uid, "invite_claimed": True}},
            return_document=ReturnDocument.AFTER,
        )
        if pending_invite:
            if not db.hospitals.find_one({"_id": pending_invite.get("hospital_id"), "active": True}):
                raise HTTPException(403, "Your staff workspace is unavailable")
            new_role = pending_invite["role"]
            new_hid = pending_invite["hospital_id"]
            db.users.update_one(
                {"_id": uid},
                {"$set": {"role": new_role, "hospital_id": new_hid, "patient_id": None}},
            )
            _link_invited_profile(uid, email, new_role, None)
            user = db.users.find_one({"_id": uid})
    if provision and not user:
        role = "patient"
        hospital_id = None
        if uid == os.getenv("FIREBASE_BOOTSTRAP_ADMIN_UID", "").strip():
            role = "super_admin"
        else:
            invitation = db.staff_invitations.find_one_and_update(
                {"_id": email, "$or": [{"claimed_by": {"$exists": False}}, {"claimed_by": uid}, {"invite_claimed": False}]},
                {"$set": {"claimed_by": uid, "invite_claimed": True}}, return_document=ReturnDocument.AFTER,
            )
            if invitation:
                if invitation.get("role") not in {"doctor", "admin"} or not db.hospitals.find_one(
                    {"_id": invitation.get("hospital_id"), "active": True}
                ):
                    raise HTTPException(403, "Your staff workspace is unavailable")
                role = invitation["role"]
                hospital_id = invitation["hospital_id"]
        patient_id = f"firebase:{uid}" if role == "patient" else None
        if patient_id:
            db.patients.update_one(
                {"_id": patient_id},
                {"$setOnInsert": {"Id": patient_id, "SOURCE": "healthverse_account"}},
                upsert=True,
            )
        db.users.update_one({"_id": uid}, {"$setOnInsert": {
            "id": uid, "email": email, "role": role, "patient_id": patient_id,
            "hospital_id": hospital_id, "full_name": identity.get("name") or "",
            "created_at": datetime.now(timezone.utc).isoformat(),
        }}, upsert=True)
        _link_invited_profile(uid, email, role, patient_id)
        user = db.users.find_one({"_id": uid})
    if not user or user.get("disabled"):
        raise HTTPException(403, "Your workspace is unavailable")
    return {
        "sub": uid, "email": user["email"], "role": user["role"],
        "patient_id": user.get("patient_id"), "hospital_id": user.get("hospital_id"),
    }
