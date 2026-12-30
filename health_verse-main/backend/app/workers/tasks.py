"""Background worker task stubs (ready for Celery/Redis when asynchronous jobs are enabled)."""

from __future__ import annotations

from ml.healthtwin.evaluate import run_all


def run_evaluation_job() -> dict:
    return run_all(retrain_models=False)
