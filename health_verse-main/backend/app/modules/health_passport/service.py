"""Digital Health Passport: medical timeline and HL7 FHIR R4 Bundle export."""

from __future__ import annotations

from datetime import datetime, timezone
import uuid

from backend.app.core.database import db
from backend.app.repositories.mongo_repo import clean, get_patient_or_404


def get_passport_records(pid: str, limit: int = 100) -> dict:
    get_patient_or_404(pid)
    timeline = {
        c: clean(
            db[c]
            .find({"PATIENT": pid}, {"_id": 0})
            .sort("DATE" if c == "observations" else "START", -1)
            .limit(limit)
        )
        for c in ["observations", "conditions", "encounters", "medications"]
    }

    timeline["consultations"] = [
        {"START": visit["service_completed_at"], "DESCRIPTION": visit["consultation_note"]}
        for visit in db.appointment_slots.find(
            {"patient_id": pid, "status": "completed", "consultation_note": {"$exists": True}},
            {"_id": 0, "service_completed_at": 1, "consultation_note": 1},
        ).sort("service_completed_at", -1).limit(limit)
    ]
    for c in db.consultations.find(
        {"patient_id": pid, "status": {"$in": ["FINALISED", "AMENDED"]}},
        {"_id": 0, "finalised_at": 1, "chief_complaint": 1, "diagnosis": 1, "treatment_plan": 1, "doctor_name": 1},
    ).sort("finalised_at", -1).limit(limit):
        timeline["consultations"].append({
            "START": c.get("finalised_at"),
            "DESCRIPTION": f"{c.get('doctor_name', 'Physician')}: {', '.join(c.get('diagnosis') or [])} — {c.get('treatment_plan') or c.get('chief_complaint', '')}",
        })
    timeline["observations"] = sorted(
        [*timeline["observations"], *verified_report_observations(pid)], key=lambda obs: obs.get("DATE", ""), reverse=True
    )[:limit]
    return timeline


def verified_report_observations(pid):
    return [
        {"DATE": lab.get("measurement_date") or report["uploaded_at"], "CODE": lab["code"], "VALUE": lab["value"], "UNITS": lab["unit"],
         "DESCRIPTION": lab["label"], "SOURCE": "verified_report", "SOURCE_DOCUMENT": report["id"], "SOURCE_PAGE": lab["page"], "DATE_KIND": "measurement" if lab.get("measurement_date") else "uploaded"}
        for report in db.documents.find(
            {"patient": pid, "labs_verified": True}, {"_id": 0, "id": 1, "uploaded_at": 1, "extracted_labs": 1}
        ).sort("uploaded_at", -1).limit(100)
        for lab in report.get("extracted_labs", []) if lab.get("verified")
    ]


def export_fhir_r4_bundle(pid: str) -> dict:
    patient = get_patient_or_404(pid)
    passport_data = get_passport_records(pid, limit=25)
    consents = clean(db.consents.find({"patient_id": pid}, {"_id": 0}))

    resource_id = str(uuid.uuid5(uuid.NAMESPACE_URL, pid)) if ":" in pid else pid
    gender = {"F": "female", "M": "male"}.get(patient.get("GENDER"), "unknown")
    birth_date = patient.get("BIRTHDATE")
    entries = [
        {
            "resource": {
                "resourceType": "Patient",
                "id": resource_id,
                "gender": gender,
                **({"birthDate": str(birth_date)[:10]} if birth_date else {}),
                **({"address": [{k: v for k, v in {"city": patient.get("CITY"), "state": patient.get("STATE")}.items() if v}]} if patient.get("CITY") or patient.get("STATE") else {}),
            }
        }
    ]

    for idx, obs in enumerate(passport_data.get("observations", [])):
        try:
            val_comp = {"valueQuantity": {"value": float(obs["VALUE"]), "unit": obs.get("UNITS") or ""}}
        except (TypeError, ValueError):
            val_comp = {"valueString": str(obs.get("VALUE", ""))}
        entries.append(
            {
                "resource": {
                    "resourceType": "Observation",
                    "id": f"obs-{idx}",
                    "status": "preliminary" if obs.get("SOURCE") == "user_app" else "final",
                    "code": {"coding": [{"system": "http://loinc.org", "code": obs.get("CODE"), "display": obs.get("DESCRIPTION")}]},
                    "subject": {"reference": f"Patient/{resource_id}"},
                    **({"effectiveDateTime": obs["DATE"]} if obs.get("DATE") and obs.get("DATE_KIND") != "uploaded" else {}),
                    **val_comp,
                }
            }
        )

    for idx, cond in enumerate(passport_data.get("conditions", [])):
        entries.append(
            {
                "resource": {
                    "resourceType": "Condition",
                    "id": f"cond-{idx}",
                    "clinicalStatus": {"coding": [{"code": "resolved" if cond.get("STOP") else "active"}]},
                    "code": {"coding": [{"system": "http://snomed.info/sct", "code": cond.get("CODE"), "display": cond.get("DESCRIPTION")}]},
                    "subject": {"reference": f"Patient/{resource_id}"},
                    "onsetDateTime": cond.get("START"),
                }
            }
        )

    for idx, enc in enumerate(passport_data.get("encounters", [])):
        entries.append(
            {
                "resource": {
                    "resourceType": "Encounter",
                    "id": enc.get("Id") or f"enc-{idx}",
                    "status": "finished",
                    "class": {"code": enc.get("ENCOUNTERCLASS", "AMB")},
                    "type": [{"text": enc.get("DESCRIPTION")}],
                    "subject": {"reference": f"Patient/{resource_id}"},
                    "period": {"start": enc.get("START"), "end": enc.get("STOP")},
                }
            }
        )

    for idx, med in enumerate(passport_data.get("medications", [])):
        entries.append(
            {
                "resource": {
                    "resourceType": "MedicationRequest",
                    "id": f"med-{idx}",
                    "status": "stopped" if med.get("STOP") else "active",
                    "intent": "order",
                    "medicationCodeableConcept": {
                        "coding": [{"system": "http://www.nlm.nih.gov/research/umls/rxnorm", "code": med.get("CODE"), "display": med.get("DESCRIPTION")}]
                    },
                    "subject": {"reference": f"Patient/{resource_id}"},
                    "authoredOn": med.get("START"),
                }
            }
        )

    for idx, c in enumerate(consents[:10]):
        entries.append(
            {
                "resource": {
                    "resourceType": "Consent",
                    "id": c.get("id") or f"consent-{idx}",
                    "status": "active" if c.get("active") else "inactive",
                    "patient": {"reference": f"Patient/{resource_id}"},
                    "dateTime": c.get("created_at"),
                }
            }
        )

    return {
        "resourceType": "Bundle",
        "type": "collection",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "total": len(entries),
        "entry": entries,
    }
