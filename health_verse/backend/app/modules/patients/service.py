"""Patient directory and privacy-by-design user data deletion."""

from __future__ import annotations

from backend.app.core.database import db
from backend.app.core.security import log_audit
from backend.app.repositories.mongo_repo import clean, get_patient_or_404


def list_patients(limit: int = 100) -> list[dict]:
    return clean(db.patients.find({}, {"_id": 0, "Id": 1, "GENDER": 1, "BIRTHDATE": 1}).limit(limit))


def delete_user_added_data(pid: str, actor: dict | None) -> dict:
    get_patient_or_404(pid)
    docs_del = db.documents.delete_many({"patient": pid}).deleted_count
    obs_del = db.observations.delete_many({"PATIENT": pid, "SOURCE": "user_app"}).deleted_count
    twins_del = db.twin_states.delete_many({"patient": pid}).deleted_count
    consents_del = db.consents.delete_many({"patient_id": pid}).deleted_count
    log_audit(
        db,
        actor,
        "delete_personal_data",
        "patient",
        pid,
        details=f"docs={docs_del},obs={obs_del},twins={twins_del}",
    )
    return {
        "patient_id": pid,
        "deleted": {
            "documents": docs_del,
            "user_observations": obs_del,
            "twin_states": twins_del,
            "consents": consents_del,
        },
    }
