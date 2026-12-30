# HealthVerse AI — `health_verse`

Local synthetic-data research prototype (Phase 1/2 bridge on MongoDB Atlas + FastAPI + React/Vite). Not a clinical product; decision support only. Keep servers bound to `127.0.0.1` / `localhost`.

## Environment Configuration
- Root [.env](.env) holds `MONGO_URI`, `MONGO_DB`, `CORS_ORIGINS`, `DEFAULT_LAT`, `DEFAULT_LON`, and Phase 2 LLM placeholders. See [.env.example](.env.example).
- Frontend [frontend/.env](frontend/.env) holds `VITE_API_URL`, `VITE_SWAGGER_URL`, `VITE_REDOC_URL`, `VITE_DEFAULT_LAT`, `VITE_DEFAULT_LON`. See [frontend/.env.example](frontend/.env.example).

## Run on Windows (PowerShell)
```powershell
python -m pip install -r requirements.txt
python -m backend.seed
python -m ml.train
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```
In another terminal:
```powershell
cd frontend
npm install
npm run dev -- --host 127.0.0.1
```
- Frontend UI: `http://127.0.0.1:5173` (includes a direct **Open Swagger Docs** link in the top header and sidebar)
- Swagger UI: `http://127.0.0.1:8000/docs`
- ReDoc: `http://127.0.0.1:8000/redoc`

## Run Tests
```powershell
python -m pytest -v
```
