"""Digital Health Passport: medical timeline and HL7 FHIR R4 Bundle export."""

from __future__ import annotations

from datetime import datetime, timezone

from backend.app.core.database import db
from backend.app.repositories.mongo_repo import clean, get_patient_or_404


def get_passport_records(pid: str, limit: int = 100) -> dict:
    get_patient_or_404(pid)
    return {
        c: clean(
            db[c]
            .find({"PATIENT": pid}, {"_id": 0})
            .sort("DATE" if c == "observations" else "START", -1)
            .limit(limit)
        )
        for c in ["observations", "conditions", "encounters", "medications"]
    }


def export_fhir_r4_bundle(pid: str) -> dict:
    patient = get_patient_or_404(pid)
    passport_data = get_passport_records(pid, limit=25)
    consents = clean(db.consents.find({"patient_id": pid}, {"_id": 0}))

    entries = [
        {
            "resource": {
                "resourceType": "Patient",
                "id": pid,
                "gender": "female" if patient.get("GENDER") == "F" else "male",
                "birthDate": str(patient.get("BIRTHDATE", ""))[:10],
                "address": [{"city": patient.get("CITY"), "state": patient.get("STATE")}],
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
                    "status": "final",
                    "code": {"coding": [{"system": "http://loinc.org", "code": obs.get("CODE"), "display": obs.get("DESCRIPTION")}]},
                    "subject": {"reference": f"Patient/{pid}"},
                    "effectiveDateTime": obs.get("DATE"),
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
                    "subject": {"reference": f"Patient/{pid}"},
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
                    "subject": {"reference": f"Patient/{pid}"},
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
                    "subject": {"reference": f"Patient/{pid}"},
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
                    "patient": {"reference": f"Patient/{pid}"},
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
