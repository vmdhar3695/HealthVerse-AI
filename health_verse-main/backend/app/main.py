"""HealthVerse AI FastAPI application entrypoint."""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pymongo.errors import PyMongoError

from backend.app.api.v1.router import router as v1_router
from backend.app.core.config import CORS_ORIGINS

app = FastAPI(
    title="HealthVerse AI — Integrated Healthcare Ecosystem API",
    description=(
        "Modular FastAPI backend for HealthTwin (calibrated longitudinal risk, SHAP, trend forecasting, "
        "dual-mode what-if simulation), Digital Health Passport (PDF extraction, grounded English/Telugu "
        "summaries, HL7 FHIR R4), Rural Healthcare Access, Smart Hospital Queue Optimization, and "
        "Privacy-by-Design RBAC/Consent."
    ),
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.exception_handler(PyMongoError)
async def database_unavailable(request: Request, exc: PyMongoError):
    logging.getLogger("uvicorn.error").warning(
        "Database request failed (%s, code=%s)", type(exc).__name__, getattr(exc, "code", None)
    )
    return JSONResponse(status_code=503, content={
        "detail": "Workspace data is temporarily unavailable",
        "code": "workspace_data_unavailable",
    })


@app.middleware("http")
async def protect_sensitive_responses(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/api"):
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
    return response


app.include_router(v1_router, prefix="/api/v1")
app.include_router(v1_router, prefix="/api", include_in_schema=False)


@app.get("/", tags=["System"])
def root():
    return {
        "name": "HealthVerse AI API",
        "version": "1.0.0",
        "api_v1_prefix": "/api/v1",
        "swagger_ui": "/docs",
        "redoc": "/redoc",
        "openapi_json": "/openapi.json",
        "health": "/api/v1/health",
    }
