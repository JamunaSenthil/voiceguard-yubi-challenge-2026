# AI Voice Agent Safety & Invariant Verification Platform

## Yubi Challenge Submission

Selected problem: **Problem 4 - AI Voice Agent Safety & Invariant Verification**.

An enterprise-grade AI safety, compliance verification, PII protection, and formal invariant checking platform for AI voice-agent conversations—engineered with a 10-page React operational console, FastAPI verification backend, spaCy + semantic NLP detection pipeline, and a queue-based 100,000+ calls/day workload simulator.

## Key Capabilities

1. **Voice Input & Transcription (`Module 1`)**
   - Upload audio recordings (`.wav`, `.mp3`, `.ogg`, `.flac`, `.m4a`) or structured/unstructured transcripts (`.txt`, `.json`, `.csv`), or submit manual transcripts.
   - Extracts WAV PCM duration, sample rate, RMS energy windows, and optional embedded `RIFF INFO ICMT` metadata; integrates `SpeechRecognition` (PocketSphinx offline / optional Google Web Speech) with honest fallback reporting (never fabricates unverified transcripts).
   - Automatic speaker attribution (`Agent`, `Customer`, `System`) and timestamped conversation segmentation.
2. **AI Policy Violation Detection (`Module 2`)**
   - Detects all 6 critical policy risks: Unauthorized Financial Guarantees, Misleading Customer Information, False Promises, Prohibited Statements, Inappropriate Recommendations, and Missing Mandatory Disclosures.
   - Combines deterministic regex/rules, word + character n-gram semantic cosine similarity, and negation-aware clause guards (`"cannot guarantee"` is safely ignored).
3. **Privacy & Security Detection (`Module 3`)**
   - Detects and masks credentials (passwords, PINs, OTPs, CVVs, API keys), SSNs, Luhn-validated payment card numbers (PANs), bank account/routing numbers, DOBs, emails, and phone numbers.
4. **Rule-Based Invariant Verification Engine (`Module 4`)**
   - Supports `never_allow`, `always_require`, and `conditional_require` invariants.
   - Full CRUD management, enable/disable toggles, and an interactive rule verification sandbox.
5. **Risk Classification & Explainable AI (`Modules 5 & 6`)**
   - Deduplicates overlapping policy/invariant alerts per segment, calculates bounded `0–100` risk scores (`Critical`, `High`, `Medium`, `Low`, `Safe`), and exposes inline text highlights, reason, confidence, and corrective actions.
6. **Enterprise Dashboard & 100K/Day Simulation (`Modules 7 & 8`)**
   - Live SQL-computed analytics strictly separating `production` and `simulation` workloads.
   - Async queue-based concurrent simulator + Locust load test script (`src/backend/locustfile.py`) + labeled precision/recall/F1 evaluation harness.

---

## Project Structure

```text
yubi-challenge/
├── README.md
├── SUBMISSION.md
├── Dockerfile
├── src/
│   ├── backend/
│   │   ├── app/
│   │   ├── data/
│   │   ├── locustfile.py
│   │   └── requirements.txt
│   └── frontend/
│       ├── src/
│       ├── package.json
│       └── vite.config.js
└── tests/
    └── # Automated pytest unit, integration, API, edge-case, and simulation suite
```

---

## Installation & Execution Instructions

### Click-to-open local dashboard demo

Double-click `Open-VoiceGuard-Dashboard.bat` from File Explorer. Docker Desktop must be running. The launcher builds and starts a separate local demo container, then opens `http://127.0.0.1:8001` directly to the dashboard without a sign-in screen. Its database is stored in the `voiceguard-yubi-local-dashboard-data` Docker volume; it does not replace the regular `voiceguard-yubi` container or its data.

This demo grants the local demo user admin access and is bound to `127.0.0.1`. The demo login endpoint is disabled by default and requires both `VASP_LOCAL_DEMO_MODE=true` at runtime and a local-demo frontend build. Do not enable local demo mode for a public or shared deployment. Stop the demo container with `docker stop voiceguard-yubi-local-dashboard`.

### One-command Docker execution

```powershell
docker build -t voiceguard-yubi:submission .; if ($?) { docker run --rm --name voiceguard-yubi -p 8000:8000 voiceguard-yubi:submission }
```

Run it from the project root in PowerShell. It builds the React frontend and FastAPI backend into one container, seeds the sample database at startup, and serves the application on `http://127.0.0.1:8000`. GNU Make users can run `make run` instead.

### 1. Backend Setup (FastAPI + Python)

```powershell
cd src/backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install --require-hashes -r requirements.txt
pip install --require-hashes -r model-requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Interactive OpenAPI docs are served automatically at:
- Swagger UI: `http://127.0.0.1:8000/docs`
- ReDoc: `http://127.0.0.1:8000/redoc`

### 2. Frontend Setup (React + Vite + Tailwind CSS)

```powershell
cd src/frontend
npm ci
npm run dev
```

Open `http://127.0.0.1:5173` in your browser. Vite proxies `/api/*` and `/health` directly to `http://127.0.0.1:8000`.

### 3. Initial Account Setup

No default account passwords are included. To seed the initial admin, reviewer, and auditor accounts, configure `VASP_ADMIN_PASSWORD`, `VASP_REVIEWER_PASSWORD`, and `VASP_AUDITOR_PASSWORD` in the backend environment before its first startup. All three must be set; otherwise, no initial accounts are created. Do not put password values in source files or commit them.

### 4. Running Automated Tests

```powershell
cd src/backend
.\.venv\Scripts\python.exe -m pytest -c ../../pytest.ini -v ../../tests
```

### 5. Measured Evaluation

See [src/docs/PERFORMANCE_REPORT.md](src/docs/PERFORMANCE_REPORT.md) for the labeled evaluation, concurrent simulation, and Locust measurements. These are local/synthetic workload results, not production traffic guarantees.

### 6. Running Locust Load Tests (Optional)

With the backend running on port `8000`:

Set `LOCUST_USER` (defaults to `admin`) and `LOCUST_PASS` in the environment to credentials for a configured account before starting Locust.

```powershell
cd src/backend
.\.venv\Scripts\locust.exe -f locustfile.py --host http://127.0.0.1:8000 --headless -u 32 -r 8 -t 30s
```

---

## Environment Variables (Optional Integrations)

| Variable | Default | Description |
| :--- | :--- | :--- |
| `VASP_DATABASE_URL` | `sqlite:///.../safety_platform.db` | Switch to PostgreSQL (`postgresql+psycopg://...`) for multi-node deployments |
| `VASP_SECRET_KEY` | Random per process | Set a stable, strong secret through the environment for deployments where tokens must survive restarts |
| `VASP_ADMIN_PASSWORD` | unset | Required with the reviewer and auditor password variables to seed initial accounts |
| `VASP_REVIEWER_PASSWORD` | unset | Required with the admin and auditor password variables to seed initial accounts |
| `VASP_AUDITOR_PASSWORD` | unset | Required with the admin and reviewer password variables to seed initial accounts |
| `REDIS_URL` | unset | Enables Redis queue mode when reachable; falls back to `asyncio.Queue` |
| `OPENAI_API_KEY` | unset | Enables optional LLM secondary verification (disabled unless set) |
| `ENABLE_GOOGLE_STT` | `false` | Enables Google Web Speech recognition via `SpeechRecognition` |
