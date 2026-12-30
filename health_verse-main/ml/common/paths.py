"""Shared ML paths, clinical coding constants, and evaluation metrics."""

from __future__ import annotations

from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
SYNTHEA_DIR = ROOT / "HealthTwin" / "Cleaned_Data"
HOSPITAL_DIR = ROOT / "AIHospitalQueueOptimizer" / "Data_Cleaned"
FACILITIES_PATH = ROOT / "RuralHealthLocator" / "Data_Cleaned" / "india_healthcare_facilities_cleaned.geojson"
SCHEMES_PATH = ROOT / "RuralHealthLocator" / "Data_Raw" / "government_schemes" / "india_government_health_schemes.csv"
ARTIFACTS_DIR = ROOT / "ml" / "artifacts"
SYNTHETIC_REPORTS_DIR = ROOT / "datasets" / "synthetic_reports"

ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
