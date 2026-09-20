# Pothole AI

Pothole AI is a phone-ready proof of concept for capturing a real road image, asking a vision model for a conservative pothole assessment, acquiring the phone's actual GPS location, and creating a **mock** civic complaint. It does not contact any government system.

## Architecture

React/Vite uses the browser camera and geolocation APIs. The captured JPEG is uploaded to FastAPI. FastAPI validates and stores evidence under `backend/uploads`, calls OpenAI vision only on the server, stores results and complaints in SQLite, and returns an OpenStreetMap/Leaflet-compatible location workflow. Reverse geocoding uses best-effort Nominatim; coordinates remain usable if it fails.

## Setup

Use Python 3.11+ and Node 20+.

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Set `OPENAI_API_KEY` in `backend/.env` and leave `DEMO_MODE=false` for real vision inference. `OPENAI_MODEL` is configurable (default `gpt-4.1-mini`). For a safe offline UI/API smoke test, set `DEMO_MODE=true`; this conspicuously reports **DEMO AI MODE** and conservatively produces no real visual finding.

Start the backend:

```powershell
cd backend
.\.venv\Scripts\python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

In a second terminal:

```powershell
cd frontend
npm install
Copy-Item .env.example .env
npm run dev
```

## Test and build

```powershell
cd backend
.\.venv\Scripts\python -m pytest tests -q
cd ..\frontend
npm run build
```

Tests use an injected vision result so they never call OpenAI. They cover health, invalid upload rejection, validated image upload, positive/low-confidence decision paths, SQLite storage, complaint generation/submission, and complaint history.

## Phone test

Put the phone and computer on the same Wi-Fi. Find the computer LAN address with `ipconfig`, then set `frontend/.env` to `VITE_API_BASE_URL=http://YOUR-LAN-IP:8000`, restart Vite, and open `http://YOUR-LAN-IP:5173` on the phone. The dev servers bind to `0.0.0.0`.

Camera and GPS may require HTTPS on a LAN address, depending on the mobile browser. They work in secure/localhost contexts; for a physical LAN test that is blocked, use an HTTPS development tunnel or another secure setup. The application deliberately does not make a tunnel a dependency.

## Demo flow

1. Start Camera and grant permission; the app prefers the rear camera.
2. Capture & Detect Pothole uploads the actual canvas frame to the backend.
3. For a high-confidence positive result, use Get current GPS location.
4. Review the map and generated complaint, then Submit Complaint (Mock).
5. The result receives a `POT-YYYY-NNNN` ID and appears in history as `SUBMITTED — DEMO`.

Images without a clearly visible pothole do not enable complaint creation. Severity is an AI-assisted visual assessment, not an engineering measurement.

## Dataset

`pothole_dataset/annotations` contains Pascal VOC XML annotations referring to `images/potholes*.png`. At inspection time the extracted `images` directory was not present; the original dataset was left untouched. Dataset annotations are not read or used during runtime prediction.

## API

- `GET /api/health`, `GET /api/stats`
- `POST /api/analyze` (multipart `image`)
- `GET /api/detections`, `GET /api/detections/{id}`
- `GET /api/reverse-geocode?latitude=&longitude=`
- `POST /api/complaints/generate`
- `GET /api/complaints`
- `POST /api/complaints/{id}/submit`

Uploads accept JPEG, PNG, and WebP only and are size-limited. API keys stay exclusively in `backend/.env`.
