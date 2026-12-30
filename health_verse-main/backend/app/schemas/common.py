"""Pydantic request schemas for API v1."""

from __future__ import annotations

from typing import Literal, Optional
from pydantic import BaseModel, Field


class RegisterInput(BaseModel):
    email: str = Field(min_length=4, max_length=120)
    password: str = Field(min_length=6, max_length=128)
    role: Literal["patient", "doctor", "admin", "super_admin"] = "patient"
    patient_id: Optional[str] = None
    full_name: str = "Demo User"


class LoginInput(BaseModel):
    email: str
    password: str


class RoleUpdateInput(BaseModel):
    role: Literal["patient", "doctor", "admin", "super_admin"]


class ConsentInput(BaseModel):
    patient_id: str
    grantee_email: str = "*"
    grantee_role: Literal["doctor"] = "doctor"
    scope: str = "passport_and_twin_read"


class WhatIfInput(BaseModel):
    mode: Literal["predictive", "causal"] = "predictive"
    bmi: Optional[float] = Field(default=None, ge=12, le=70)
    sbp: Optional[float] = Field(default=None, ge=70, le=250)
    dbp: Optional[float] = Field(default=None, ge=40, le=150)
    hr: Optional[float] = Field(default=None, ge=35, le=180)
    smoking: Optional[float] = Field(default=None, ge=0, le=2)


class ObservationInput(BaseModel):
    patient_id: str
    code: str
    value: float = Field(allow_inf_nan=False)
    units: str = Field(default="", max_length=24)
    source: Literal["clinical_verified", "wearable_sync", "user_app"] = "user_app"


class WearableRecord(BaseModel):
    date: str
    daily_steps: int = Field(ge=0, le=100000)
    sleep_hours: float = Field(ge=0.0, le=24.0)
    resting_hr: float = Field(ge=30.0, le=200.0)


class WearableImportInput(BaseModel):
    patient_id: str
    device: str = "Synthetic Fitness Band"
    records: list[WearableRecord] = Field(min_length=1, max_length=90)


class QuestionInput(BaseModel):
    question: str = Field(min_length=1, max_length=500)


class VerifyLabsInput(BaseModel):
    verified: bool = True


class SchemeProfileInput(BaseModel):
    age: int = Field(ge=0, le=120, default=35)
    gender: Literal["M", "F"] = "F"
    state: str = "Andhra Pradesh"
    pregnant: bool = False
    bpl_or_eligible_family: bool = True
    ap_govt_employee: bool = False


class QueuePredictInput(BaseModel):
    stage: str = "Triage"
    patient_type: int = Field(ge=1, le=4, default=1)
    queue: int = Field(ge=0, le=100, default=3)


class QueueJoinInput(BaseModel):
    department: str = "Emergency Triage"
    stage: str = "Triage"
    patient_type: int = Field(ge=1, le=4, default=1)
    acuity: Literal["emergency", "urgent", "routine"] = "routine"
    staff_confirmed: bool = True


class QueueStatusUpdate(BaseModel):
    status: Literal["waiting", "in_consultation", "completed"]


class SimInput(BaseModel):
    arrivals: int = Field(ge=1, le=60, default=12)
    doctors: int = Field(ge=1, le=10, default=3)
    service: int = Field(ge=1, le=60, default=12)
    emergency_share: float = Field(ge=0.0, le=0.5, default=0.15)


class OptimizeInput(BaseModel):
    arrivals: int = Field(ge=1, le=60, default=15)
    service: int = Field(ge=1, le=60, default=12)
    emergency_share: float = Field(ge=0.0, le=0.5, default=0.15)
    target_emerg_wait_min: float = Field(ge=0.5, le=30.0, default=5.0)
    target_p95_wait_min: float = Field(ge=5.0, le=120.0, default=25.0)


class FacilityCategoryUpdate(BaseModel):
    cleaned_category: Literal[
        "hospital",
        "health_center",
        "clinic",
        "pharmacy",
        "diagnostic_center",
        "blood_bank",
        "doctors",
        "other_healthcare",
        "excluded",
    ]
