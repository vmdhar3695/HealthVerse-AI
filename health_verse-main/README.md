# HealthVerse AI

HealthVerse connects patients, doctors, hospital administrators and platform administrators through one Firebase sign-in. It includes an interactive HealthTwin, a health passport, a facility directory and a partner-hospital appointment workflow.

## Run locally

1. Install Python 3.12 and Node.js 22 or newer.
2. Install dependencies with `python -m pip install -r backend/requirements.txt` and `npm ci --prefix frontend`.
3. Configure the root `.env` and `frontend/.env` from their respective example files. Existing local settings can be reused.
4. Run `python -m uvicorn backend.app.main:app --reload` and `npm run dev --prefix frontend` in separate terminals. If `HEALTHVERSE_DEV_API_TARGET` in `frontend/.env` points to port 8001, add `--port 8001` to the Uvicorn command.
5. Open http://localhost:5173. The hostname must be authorized for Firebase sign-in.

The root `.env` holds server settings. The frontend Firebase web configuration is client-visible. Local Vite loads those four public values from the root environment when frontend overrides are blank. Keep the Firebase service-account file outside the repository and set `FIREBASE_CREDENTIALS_FILE` to its path. Enable Google and Email/Password sign-in in Firebase Authentication and authorize the frontend hostname. Use the matching project ID in both environments.

## Administration and care

Set `FIREBASE_BOOTSTRAP_ADMIN_UID` to the exact Firebase user UID before that verified user first opens HealthVerse. Sign in using the shared login, then open `/administration/staff/new` directly. This workspace includes partner applications, manual partner registration and staff approvals. Invite doctors and hospital administrators before they open HealthVerse with their verified email.

Doctors or hospital administrators can publish future slots. Patients select a partner and book an available slot. Hospital staff check in the visit, and its assigned doctor starts and completes the consultation. The patient sees status changes on their appointment board. Consultation notes appear in the Health Passport, and document and HealthTwin access requires a booking relationship and the appropriate unexpired patient consent.

## Data and OpenAI

MongoDB stores account-owned records and original PDF files. Set `MONGO_URI` to your Atlas URI or a reachable local MongoDB instance. For existing facility or scheme datasets use the import commands below. Choose the database before importing.

- `python -m scripts.import_facilities`
- `python -m scripts.import_schemes`
- `python -m scripts.import_synthea` for a dedicated synthetic database

For optional OpenAI report excerpt ranking, set `OPENAI_API_KEY` and `OPENAI_MODEL` on the server. Enable `OPENAI_ENABLE_DOCUMENT_PROCESSING` after reviewing whether the deployment can send selected excerpts to the configured OpenAI account. The default performs local extractive retrieval. A vector database, map key and S3 bucket are optional for the implemented workflow. The facility map uses OpenStreetMap tiles, and displayed distances are straight-line.

## Docker

The Compose setup builds a React bundle and serves it through Nginx, which forwards the API and WebSocket paths. Put the four `VITE_FIREBASE_*` web configuration values in the root `.env` for the Docker build. Set `FIREBASE_SECRETS_DIR` to an existing local directory containing your Firebase service account and `FIREBASE_DOCKER_CREDENTIALS_FILE` to its container path under `/run/firebase`.

- Atlas: `docker compose up --build`
- Local MongoDB: set `MONGO_URI=mongodb://mongo:27017`, then run `docker compose --profile local-db up --build`.

For a deployed hostname, set `PUBLIC_ORIGIN` to the external HTTPS origin and authorize the hostname in Firebase. The supplied Compose binding serves local development on port 5173.

## Tests and research

Run `python -m pip install -r backend/requirements-dev.txt`, then `python -m pytest backend/tests/test_product.py` for the isolated product tests. Run `npm run typecheck --prefix frontend` and `npm run build --prefix frontend` for the web app.

Legacy seeded integration tests expect `DEMO_MODE=true`, `MONGO_DB=health_verse_demo`, a seeded synthetic database and existing model artifacts. Demo mode should run as a separate backend instance. Keep synthetic patient data and model evaluation separate from real accounts. See [implementation audit](docs/IMPLEMENTATION_AUDIT.md) for coverage and limitations.

The public browser smoke checks are in `frontend/tests/smoke.py`. Install Playwright with `python -m pip install playwright` and `python -m playwright install chromium`, start the frontend, then run `python frontend/tests/smoke.py`.

### Google Maps

Add a browser key for the Maps Embed API to `VITE_GOOGLE_MAPS_API_KEY` in the root `.env`, then restart Vite or rebuild the Docker frontend. Restrict the key to the Embed API and your allowed website referrers. The directory shows a selected facility in Google Maps when the key is configured, and its directions links work independently of the embedded map.

For deployments without a Firebase Admin credential file, the backend verifies tokens against the configured Firebase project and checks current account status using Firebase Auth. It reads `FIREBASE_WEB_API_KEY` or the existing `VITE_FIREBASE_API_KEY`. Use the web key for the same Firebase project and make sure it permits Firebase Auth requests from the server.
