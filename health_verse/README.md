# HealthVerse AI — health_verse
Local synthetic-data research prototype. Not a clinical product. No authentication or real patient data support. Keep both servers bound to localhost.

## Run on Windows (PowerShell)
Install Python 3.11, Node.js 20+, Docker Desktop. Extract ZIP, open health_verse in VS Code.

```powershell
docker compose up -d
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m backend.seed
.\.venv\Scripts\python.exe -m ml.train
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```
In another terminal:
```powershell
cd frontend
npm install
npm run dev -- --host 127.0.0.1
```
Open http://localhost:5173 and API docs http://localhost:8000/docs. Linux/macOS: use python3 -m venv .venv and .venv/bin/python instead.

## Data
Original uploaded repository preserved in source_data except Git metadata. Seed imports all five cleaned EHR tables, nine cleaned hospital tables, cleaned point facilities and government schemes. Seed replaces these imported collections; do not use against a production database. Raw and intermediate copies are retained, not double counted. Synthetic identifiers remain; direct identity fields are excluded from Mongo import. Original files still contain synthetic identifiers.

## Research scope
Risk cohort uses one index date per patient, 365 days before last encounter, with prior disease excluded. This is retrospective synthetic research; last-encounter selection and follow-up assumptions limit generalization. Models compare calibrated logistic regression, random forest and XGBoost; insufficient outcome counts cause abstention. Hospital target is timestamp-derived stage duration, not pure wait. OPD records are imported but excluded from duration training because arrival timestamp is absent. Scheme browsing is not eligibility verification. Facility distances are straight-line. Passport retrieval uses TF-IDF and page citations, not full generative RAG. No real-world clinical validation.

## Remaining work
SHAP, DoWhy, causal intervention datasets, wearable ingestion, Docling/OCR, LangChain/RAGAS, REALM/EMERGE reproduction, authentication/consent/encryption, FHIR, live queue management, 3D twin and multilingual support are not implemented in this release. External datasets are not bundled. Do not present these as completed. Original PDFs and research documents are included for requirements traceability.
