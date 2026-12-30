"""Notification, email template, Gmail SMTP delivery, and hashed OTP service."""

from __future__ import annotations

import hashlib
import os
import re
import secrets
import smtplib
import uuid
from datetime import datetime, timedelta, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from html import escape
from typing import Any

from fastapi import HTTPException

from backend.app.core import database as database_mod
from backend.app.repositories.mongo_repo import clean


def _db():
    return database_mod.db


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


EMAIL_TEMPLATES: dict[str, dict[str, str]] = {
    "hospital_approved": {
        "badge": "HOSPITAL PARTNER APPROVED",
        "badge_bg": "#d1fae5",
        "badge_fg": "#047857",
        "accent": "#059669",
        "subject": "HealthVerse AI — Hospital Registration Approved",
        "title": "Hospital Verified & Activated",
        "body": (
            "<p style='margin:0 0 14px;'>Congratulations! Your hospital profile is now verified and live on the <strong>HealthVerse AI</strong> network.</p>"
            "<table role='presentation' width='100%' cellspacing='0' cellpadding='0' style='background:#f8fafc;border:1px solid #e2e8f0;border-radius:10px;'>"
            "<tr><td style='padding:14px 16px;font-size:13px;color:#334155;'>"
            "<div style='margin-bottom:6px;'><strong>Hospital:</strong> {hospital_name}</div>"
            "<div><strong>City / District:</strong> {city}</div>"
            "</td></tr></table>"
        ),
    },
    "hospital_rejected": {
        "badge": "REGISTRATION UPDATE",
        "badge_bg": "#fee2e2",
        "badge_fg": "#b91c1c",
        "accent": "#dc2626",
        "subject": "HealthVerse AI — Hospital Registration Update",
        "title": "Registration Requires Attention",
        "body": (
            "<p style='margin:0 0 14px;'>Your registration for <strong>{hospital_name}</strong> received status <strong>{status}</strong>.</p>"
            "<div style='background:#fef2f2;border:1px solid #fecaca;border-radius:10px;padding:12px 14px;color:#991b1b;font-size:13px;'>"
            "<strong>Reviewer Note:</strong> {reason}</div>"
        ),
    },
    "doctor_invited": {
        "badge": "DOCTOR CLINICAL PORTAL",
        "badge_bg": "#ccfbf1",
        "badge_fg": "#0f766e",
        "accent": "#0d9488",
        "subject": "HealthVerse AI — Doctor Portal Invitation & Email Verification",
        "title": "Welcome to {hospital_name}",
        "body": (
            "<p style='margin:0 0 14px;'>You have been onboarded as a verified clinician at <strong>{hospital_name}</strong>. Activate your account below to enter your <strong>Doctor Portal</strong> directly.</p>"
            "<table role='presentation' width='100%' cellspacing='0' cellpadding='0' style='background:#f0fdfa;border:1px solid #99f6e4;border-radius:10px;margin-bottom:18px;'>"
            "<tr><td style='padding:14px 16px;font-size:13px;color:#134e4a;'>"
            "<div style='margin-bottom:6px;'><strong>Hospital:</strong> {hospital_name}</div>"
            "<div style='margin-bottom:8px;'><strong>Specialty:</strong> {specialization}</div>"
            "<div style='color:#0f766e;'>&#10003; Live OP Queue &amp; Appointments &nbsp;&bull;&nbsp; &#10003; AI Clinical Brief &amp; Consented Twin &nbsp;&bull;&nbsp; &#10003; Digital Prescriptions</div>"
            "</td></tr></table>"
            "<div style='text-align:center;margin:20px 0;'>"
            "<a href='{invite_url}' style='display:inline-block;padding:13px 26px;background:#0d9488;color:#ffffff;text-decoration:none;border-radius:10px;font-weight:700;font-size:14px;'>Verify Email &amp; Open Doctor Portal &rarr;</a>"
            "</div>"
            "<div style='background:#f8fafc;border:1px dashed #cbd5e1;border-radius:8px;padding:10px 12px;font-size:12px;color:#475569;word-break:break-all;'>"
            "<strong>Activation Options:</strong> Sign in directly with Google (1 click) or create an Email + Password.<br/>"
            "<span style='color:#64748b;'>Direct link: {invite_url}</span></div>"
        ),
    },
    "staff_invited": {
        "badge": "HOSPITAL OPERATIONS PORTAL",
        "badge_bg": "#dbeafe",
        "badge_fg": "#1d4ed8",
        "accent": "#2563eb",
        "subject": "HealthVerse AI — {role} Portal Access & Verification",
        "title": "Activate Your {role} Workspace",
        "body": (
            "<p style='margin:0 0 14px;'>You have been assigned hospital workspace access at <strong>{hospital_name}</strong>.</p>"
            "<table role='presentation' width='100%' cellspacing='0' cellpadding='0' style='background:#eff6ff;border:1px solid #bfdbfe;border-radius:10px;margin-bottom:18px;'>"
            "<tr><td style='padding:14px 16px;font-size:13px;color:#1e3a8a;'>"
            "<div style='margin-bottom:6px;'><strong>Hospital:</strong> {hospital_name}</div>"
            "<div><strong>Assigned Role:</strong> {role}</div>"
            "</td></tr></table>"
            "<div style='text-align:center;margin:20px 0;'>"
            "<a href='{invite_url}' style='display:inline-block;padding:13px 26px;background:#2563eb;color:#ffffff;text-decoration:none;border-radius:10px;font-weight:700;font-size:14px;'>Verify Email &amp; Activate Workspace &rarr;</a>"
            "</div>"
            "<div style='background:#f8fafc;border:1px dashed #cbd5e1;border-radius:8px;padding:10px 12px;font-size:12px;color:#475569;word-break:break-all;'>"
            "<strong>Sign-In Options:</strong> Continue with Google or set a workspace password.<br/>"
            "<span style='color:#64748b;'>Direct link: {invite_url}</span></div>"
        ),
    },
    "patient_invited": {
        "badge": "PATIENT HEALTH PORTAL",
        "badge_bg": "#d1fae5",
        "badge_fg": "#047857",
        "accent": "#059669",
        "subject": "HealthVerse AI — Your Patient Health Portal Is Ready",
        "title": "Welcome to HealthVerse, {patient_name}",
        "body": (
            "<p style='margin:0 0 14px;'><strong>{hospital_name}</strong> has registered your care profile in HealthVerse AI. Activate your personal <strong>Patient Health Portal</strong> below.</p>"
            "<table role='presentation' width='100%' cellspacing='0' cellpadding='0' style='background:#ecfdf5;border:1px solid #a7f3d0;border-radius:10px;margin-bottom:18px;'>"
            "<tr><td style='padding:14px 16px;font-size:13px;color:#064e3b;'>"
            "<div style='margin-bottom:6px;'><strong>Care Provider:</strong> {hospital_name}</div>"
            "<div style='color:#047857;'>&#10003; Interactive 3D HealthTwin &nbsp;&bull;&nbsp; &#10003; Encrypted Health Passport &amp; Consents &nbsp;&bull;&nbsp; &#10003; Live Queue Tracking</div>"
            "</td></tr></table>"
            "<div style='text-align:center;margin:20px 0;'>"
            "<a href='{invite_url}' style='display:inline-block;padding:13px 26px;background:#059669;color:#ffffff;text-decoration:none;border-radius:10px;font-weight:700;font-size:14px;'>Verify Email &amp; Open Patient Portal &rarr;</a>"
            "</div>"
            "<div style='background:#f8fafc;border:1px dashed #cbd5e1;border-radius:8px;padding:10px 12px;font-size:12px;color:#475569;word-break:break-all;'>"
            "<span style='color:#64748b;'>Direct link: {invite_url}</span></div>"
        ),
    },
    "appointment_confirmed": {
        "badge": "APPOINTMENT CONFIRMED",
        "badge_bg": "#ccfbf1",
        "badge_fg": "#0f766e",
        "accent": "#0d9488",
        "subject": "HealthVerse AI — Appointment Confirmed",
        "title": "Appointment Booking Confirmed",
        "body": (
            "<p style='margin:0 0 14px;'>Your upcoming consultation has been confirmed.</p>"
            "<table role='presentation' width='100%' cellspacing='0' cellpadding='0' style='background:#f8fafc;border:1px solid #e2e8f0;border-radius:10px;'>"
            "<tr><td style='padding:14px 16px;font-size:13px;color:#334155;'>"
            "<div style='margin-bottom:6px;'><strong>Doctor:</strong> {doctor_name} ({department})</div>"
            "<div style='margin-bottom:6px;'><strong>Hospital:</strong> {hospital_name}</div>"
            "<div style='margin-bottom:6px;'><strong>Scheduled Time:</strong> {scheduled_at}</div>"
            "<div><strong>Booking Reference:</strong> <code>{reference}</code></div>"
            "</td></tr></table>"
        ),
    },
    "appointment_rescheduled": {
        "badge": "SCHEDULE UPDATED",
        "badge_bg": "#fef3c7",
        "badge_fg": "#b45309",
        "accent": "#d97706",
        "subject": "HealthVerse AI — Appointment Rescheduled",
        "title": "Appointment Time Updated",
        "body": (
            "<p style='margin:0 0 14px;'>Your consultation slot has been rescheduled.</p>"
            "<table role='presentation' width='100%' cellspacing='0' cellpadding='0' style='background:#fffbeb;border:1px solid #fde68a;border-radius:10px;'>"
            "<tr><td style='padding:14px 16px;font-size:13px;color:#78350f;'>"
            "<div style='margin-bottom:6px;'><strong>Reference:</strong> <code>{reference}</code></div>"
            "<div style='margin-bottom:6px;'><strong>Hospital:</strong> {hospital_name}</div>"
            "<div><strong>New Time:</strong> {scheduled_at}</div>"
            "</td></tr></table>"
        ),
    },
    "queue_turn_ready": {
        "badge": "LIVE QUEUE CALL",
        "badge_bg": "#e0f2fe",
        "badge_fg": "#0369a1",
        "accent": "#0284c7",
        "subject": "HealthVerse AI — Your Queue Token Is Ready",
        "title": "Please Proceed to Consultation Room",
        "body": (
            "<p style='margin:0 0 14px;'>Your hospital queue token is now being called.</p>"
            "<table role='presentation' width='100%' cellspacing='0' cellpadding='0' style='background:#f0f9ff;border:1px solid #bae6fd;border-radius:10px;text-align:center;'>"
            "<tr><td style='padding:18px;'>"
            "<div style='font-size:26px;font-weight:800;color:#0c4a6e;letter-spacing:2px;'>{token}</div>"
            "<div style='font-size:13px;color:#0369a1;margin-top:4px;'>{department} &bull; {hospital_name}</div>"
            "</td></tr></table>"
        ),
    },
    "verification_otp": {
        "badge": "SECURITY CODE",
        "badge_bg": "#f1f5f9",
        "badge_fg": "#0f172a",
        "accent": "#101d35",
        "subject": "HealthVerse AI — Verification Code ({otp})",
        "title": "One-Time Verification Code",
        "body": (
            "<p style='margin:0 0 14px;'>Use the one-time security code below to verify your email. It expires in 10 minutes.</p>"
            "<div style='text-align:center;background:#f8fafc;border:1px solid #cbd5e1;border-radius:10px;padding:16px;font-size:26px;font-weight:800;letter-spacing:5px;color:#0f172a;'>{otp}</div>"
        ),
    },
    "custom": {
        "badge": "HEALTHVERSE DISPATCH",
        "badge_bg": "#e2e8f0",
        "badge_fg": "#1e293b",
        "accent": "#101d35",
        "subject": "{subject}",
        "title": "{title}",
        "body": "<div style='font-size:14px;line-height:1.65;color:#334155;'>{message}</div>",
    },
}


def _sanitize_context_for_log(context: dict[str, Any]) -> dict[str, str]:
    cleaned: dict[str, str] = {}
    for k, v in context.items():
        if k == "otp":
            continue
        raw = str(v)
        if k == "invite_url":
            cleaned[k] = re.sub(r"([?&]token=)[^&\s]+", r"\1[redacted]", raw)[:160]
        else:
            cleaned[k] = raw[:160]
    return cleaned


def render_email_html(template_key: str, context: dict[str, Any]) -> tuple[str, str]:
    tpl = EMAIL_TEMPLATES.get(template_key, EMAIL_TEMPLATES["custom"])
    safe_ctx = {k: escape(str(v)) for k, v in context.items()}
    if template_key in {"doctor_invited", "staff_invited", "patient_invited"}:
        invite_url = str(context.get("invite_url") or "").strip()
        if not invite_url or ("/accept-invite" in invite_url and "token=" not in invite_url):
            raise HTTPException(400, "Invitation emails require a valid invitation URL with token")
    defaults = {
        "hospital_name": "HealthVerse Partner Hospital",
        "city": "",
        "status": "updated",
        "reason": "Please contact platform support.",
        "specialization": "General Medicine",
        "role": "staff",
        "patient_name": "Patient",
        "doctor_name": "Assigned Doctor",
        "department": "General",
        "scheduled_at": "Scheduled Time",
        "reference": "HV-REF",
        "token": "Q-001",
        "otp": "000000",
        "invite_url": "",
        "subject": "HealthVerse AI Notification",
        "title": "HealthVerse AI Notification",
        "message": "",
    }
    merged = {**defaults, **safe_ctx}
    subject = tpl["subject"].format(**merged)
    title = tpl["title"].format(**merged)
    body = tpl["body"].format(**merged)
    badge = tpl.get("badge", "HEALTHVERSE AI")
    badge_bg = tpl.get("badge_bg", "#e2e8f0")
    badge_fg = tpl.get("badge_fg", "#0f172a")
    accent = tpl.get("accent", "#0d9488")
    html = (
        "<!doctype html><html><body style='margin:0;padding:0;background:#f1f5f9;font-family:-apple-system,BlinkMacSystemFont,Segoe UI,Inter,Arial,sans-serif;'>"
        "<table role='presentation' width='100%' cellspacing='0' cellpadding='0' style='background:#f1f5f9;padding:28px 12px;'>"
        "<tr><td align='center'>"
        "<table role='presentation' width='600' cellspacing='0' cellpadding='0' style='max-width:600px;width:100%;background:#ffffff;border:1px solid #e2e8f0;border-radius:16px;overflow:hidden;box-shadow:0 10px 25px rgba(15,23,42,0.06);'>"
        "<tr><td style='background:#101d35;padding:20px 28px;border-bottom:3px solid " + accent + ";'>"
        "<table role='presentation' width='100%' cellspacing='0' cellpadding='0'><tr>"
        "<td style='color:#ffffff;font-size:18px;font-weight:800;letter-spacing:-0.02em;'>"
        "<span style='display:inline-block;width:10px;height:10px;border-radius:999px;background:" + accent + ";margin-right:8px;vertical-align:middle;'></span>"
        "HealthVerse <span style='color:#2dd4bf;'>AI</span></td>"
        "<td align='right' style='color:#94a3b8;font-size:11px;font-weight:600;text-transform:uppercase;letter-spacing:0.08em;'>Connected Healthcare</td>"
        "</tr></table></td></tr>"
        "<tr><td style='padding:28px;color:#0f172a;'>"
        f"<div style='display:inline-block;padding:5px 12px;border-radius:999px;background:{badge_bg};color:{badge_fg};font-size:11px;font-weight:800;letter-spacing:0.06em;margin-bottom:14px;'>{badge}</div>"
        f"<h1 style='margin:0 0 14px;font-size:21px;line-height:1.3;color:#0f172a;font-weight:750;'>{title}</h1>"
        f"<div style='font-size:14px;line-height:1.65;color:#334155;'>{body}</div>"
        "</td></tr>"
        "<tr><td style='padding:16px 28px;background:#f8fafc;border-top:1px solid #e2e8f0;color:#64748b;font-size:12px;line-height:1.5;'>"
        "<strong>HealthVerse AI Platform</strong> &bull; Consent-first clinical &amp; operational coordination. "
        "Please do not forward personal activation links to anyone else."
        "</td></tr>"
        "</table></td></tr></table></body></html>"
    )
    return subject, html


def smtp_configured() -> bool:
    return bool(os.getenv("EMAIL_USER", "").strip() and os.getenv("EMAIL_APP_PASSWORD", "").strip())


def send_email_notification(
    recipient_email: str,
    template_key: str,
    context: dict[str, Any] | None = None,
    *,
    hospital_id: str | None = None,
    actor_uid: str | None = None,
    notification_type: str = "email",
) -> dict[str, Any]:
    recipient = recipient_email.strip().lower()
    if not recipient or "@" not in recipient:
        raise HTTPException(422, "Valid recipient email is required")

    ctx = context or {}
    subject, html_body = render_email_html(template_key, ctx)
    email_id = uuid.uuid4().hex
    host = os.getenv("EMAIL_HOST", "smtp.gmail.com").strip() or "smtp.gmail.com"
    port = int(os.getenv("EMAIL_PORT", "587") or "587")
    smtp_user = os.getenv("EMAIL_USER", "").strip()
    smtp_pass = os.getenv("EMAIL_APP_PASSWORD", "").replace(" ", "").strip()
    from_name = os.getenv("EMAIL_FROM_NAME", "HealthVerse AI").strip() or "HealthVerse AI"

    delivery_status = "logged_no_smtp"
    error_detail = ""
    if smtp_user and smtp_pass:
        try:
            msg = MIMEMultipart("alternative")
            msg["Subject"] = subject
            msg["From"] = f"{from_name} <{smtp_user}>"
            msg["To"] = recipient
            msg.attach(MIMEText(html_body, "html"))
            with smtplib.SMTP(host, port, timeout=10) as server:
                server.starttls()
                server.login(smtp_user, smtp_pass)
                server.sendmail(smtp_user, [recipient], msg.as_string())
            delivery_status = "sent"
        except Exception as exc:  # pragma: no cover - external SMTP network dependency
            delivery_status = "failed"
            error_detail = str(exc)[:300]

    log_doc = {
        "_id": email_id,
        "id": email_id,
        "recipient_email": recipient,
        "template_key": template_key,
        "subject": subject,
        "hospital_id": hospital_id,
        "actor_uid": actor_uid,
        "status": delivery_status,
        "error": error_detail,
        "context": _sanitize_context_for_log(ctx),
        "created_at": _now(),
    }
    _db().email_logs.insert_one(log_doc)

    notif_id = uuid.uuid4().hex
    _db().notifications.insert_one({
        "_id": notif_id,
        "id": notif_id,
        "hospital_id": hospital_id,
        "recipient_email": recipient,
        "type": notification_type,
        "template_key": template_key,
        "title": subject,
        "status": delivery_status,
        "read": False,
        "email_log_id": email_id,
        "created_at": _now(),
    })
    return {k: v for k, v in log_doc.items() if k != "_id"}


def _hash_otp(code: str, salt: str) -> str:
    return hashlib.sha256(f"{salt}:{code}".encode("utf-8")).hexdigest()


def issue_email_otp(email: str, purpose: str = "verification", hospital_id: str | None = None) -> dict[str, Any]:
    normalized = email.strip().lower()
    if not normalized or "@" not in normalized:
        raise HTTPException(422, "Valid email required for OTP")
    code = f"{secrets.randbelow(900000) + 100000}"
    salt = secrets.token_hex(8)
    otp_id = uuid.uuid4().hex
    expires_at = (datetime.now(timezone.utc) + timedelta(minutes=10)).isoformat()
    _db().email_otps.insert_one({
        "_id": otp_id,
        "id": otp_id,
        "email": normalized,
        "purpose": purpose,
        "salt": salt,
        "otp_hash": _hash_otp(code, salt),
        "attempts": 0,
        "verified": False,
        "expires_at": expires_at,
        "created_at": _now(),
    })
    email_res = send_email_notification(
        normalized,
        "verification_otp",
        {"otp": code},
        hospital_id=hospital_id,
        notification_type="otp",
    )
    return {
        "id": otp_id,
        "email": normalized,
        "purpose": purpose,
        "expires_at": expires_at,
        "delivery_status": email_res["status"],
        # Never leak raw OTP in response when SMTP is enabled; return preview only in non-SMTP local logging mode if requested.
        "smtp_configured": smtp_configured(),
    }


def verify_email_otp(email: str, code: str, purpose: str = "verification") -> dict[str, Any]:
    normalized = email.strip().lower()
    record = _db().email_otps.find_one(
        {"email": normalized, "purpose": purpose, "verified": False},
        sort=[("created_at", -1)],
    )
    if not record:
        raise HTTPException(404, "No pending OTP found")
    if record.get("attempts", 0) >= 5:
        raise HTTPException(429, "Maximum OTP verification attempts reached")
    if record.get("expires_at", "") <= _now():
        raise HTTPException(410, "OTP expired")
    if _hash_otp(code.strip(), record["salt"]) != record["otp_hash"]:
        _db().email_otps.update_one({"_id": record["_id"]}, {"$inc": {"attempts": 1}})
        raise HTTPException(400, "Invalid verification code")
    _db().email_otps.update_one({"_id": record["_id"]}, {"$set": {"verified": True, "verified_at": _now()}})
    return {"verified": True, "email": normalized, "purpose": purpose}


def list_notifications(hospital_id: str | None = None, limit: int = 100) -> dict[str, Any]:
    query = {"hospital_id": hospital_id} if hospital_id else {}
    notifications = clean(_db().notifications.find(query, {"_id": 0}).sort("created_at", -1).limit(limit))
    email_logs = clean(_db().email_logs.find(query, {"_id": 0}).sort("created_at", -1).limit(limit))
    return {
        "smtp_configured": smtp_configured(),
        "notifications": notifications,
        "email_logs": email_logs,
        "templates": [{"key": k, "subject": v["subject"], "title": v["title"]} for k, v in EMAIL_TEMPLATES.items()],
    }


def retry_email_log(email_log_id: str, hospital_id: str | None = None, base_url: str | None = None) -> dict[str, Any]:
    query: dict[str, Any] = {"_id": email_log_id}
    if hospital_id:
        query["hospital_id"] = hospital_id
    existing = _db().email_logs.find_one(query)
    if not existing:
        raise HTTPException(404, "Email log entry not found")
    template_key = existing.get("template_key", "custom")
    ctx = dict(existing.get("context") or {})
    if template_key in {"doctor_invited", "staff_invited", "patient_invited"}:
        from backend.app.modules.admin.service import refresh_invite_url_for_email

        ctx["invite_url"] = refresh_invite_url_for_email(
            existing["recipient_email"],
            hospital_id=existing.get("hospital_id") or hospital_id,
            base_url=base_url,
            template_key=template_key,
            context=ctx,
        )
    return send_email_notification(
        existing["recipient_email"],
        template_key,
        ctx,
        hospital_id=existing.get("hospital_id"),
        notification_type="email_retry",
    )
