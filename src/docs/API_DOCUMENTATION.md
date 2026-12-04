# REST API Documentation

Base URL: `/api/v1`  
Interactive OpenAPI Specification: `http://127.0.0.1:8000/docs`

All endpoints except `/health` and `POST /api/v1/auth/login` require `Authorization: Bearer <JWT>`.

---

## 1. Authentication & Users (`/auth`)

| Method | Endpoint | Roles | Description |
| :--- | :--- | :--- | :--- |
| `POST` | `/auth/login` | Public | Authenticate with `username` and `password`; returns JWT & user profile |
| `GET` | `/auth/me` | Any | Return currently authenticated user profile |
| `GET` | `/auth/users` | `admin` | List all platform users |
| `POST` | `/auth/users` | `admin` | Create a new user (`admin`, `reviewer`, or `auditor`) |
| `PATCH` | `/auth/users/{user_id}` | `admin` | Update role, active status, profile, or password |
| `DELETE` | `/auth/users/{user_id}` | `admin` | Delete another user account |

---

## 2. Conversations & Ingestion (`/conversations`)

| Method | Endpoint | Roles | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/conversations` | Any | Filter/search conversations (`traffic_type`, `risk_level`, `compliance_passed`, `search`) |
| `GET` | `/conversations/{id}` | Any | Retrieve full conversation, timestamped segments, and explainable violations |
| `POST` | `/conversations/analyze-manual` | `admin`, `reviewer` | Run full verification pipeline on raw transcript text |
| `POST` | `/conversations/upload-transcript` | `admin`, `reviewer` | Upload `.txt`, `.json`, or `.csv` transcript file |
| `POST` | `/conversations/upload-audio` | `admin`, `reviewer` | Upload `.wav`, `.mp3`, `.ogg`, `.flac`, or `.m4a` audio (+ optional companion transcript) |
| `PATCH` | `/conversations/{id}/review` | `admin`, `reviewer` | Submit reviewer adjudication (`confirmed`, `false_positive`, `resolved`) |
| `GET` | `/conversations/sample-audio/list` | Any | List built-in downloadable `.wav` test recordings |
| `GET` | `/conversations/sample-audio/{filename}` | Any | Download sample `.wav` recording |

---

## 3. Violations & Privacy (`/violations`)

| Method | Endpoint | Roles | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/violations` | Any | Filter alerts by `traffic_type`, `severity`, `category`, `source_engine`, `is_pii`, `status` |
| `GET` | `/violations/privacy-summary` | Any | Aggregated PII/PCI/credential exposure counts and masked feed |
| `PATCH` | `/violations/{id}/status` | `admin`, `reviewer` | Mark alert `open`, `confirmed`, `false_positive`, or `mitigated` |
| `GET` | `/violations/export/csv` | Any | Download CSV report of filtered violations (PII evidence masked) |

---

## 4. Invariant Verification Rules (`/invariants`)

| Method | Endpoint | Roles | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/invariants` | Any | List all built-in and custom invariant rules |
| `POST` | `/invariants` | `admin` | Create a new invariant rule (`never_allow`, `always_require`, `conditional_require`) |
| `PATCH` | `/invariants/{id}` | `admin` | Edit rule parameters |
| `POST` | `/invariants/{id}/toggle` | `admin` | Enable or disable a rule |
| `DELETE` | `/invariants/{id}` | `admin` | Delete a custom rule (built-in rules are protected) |
| `POST` | `/invariants/test` | Any | Dry-run active invariants (or a single `rule_id`) against sample transcript text |

---

## 5. Analytics, Simulation & Audit

| Method | Endpoint | Roles | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/analytics/dashboard` | Any | Compute live KPIs, trends, latency, and FP stats from DB (`traffic_type`) |
| `POST` | `/simulation/run` | `admin`, `reviewer` | Launch async concurrent 100k/day capacity benchmark |
| `GET` | `/simulation/runs` | Any | List historical and active benchmark runs |
| `GET` | `/simulation/evaluate` | Any | Execute labeled ground-truth evaluation (Precision, Recall, F1, FPR, FNR) |
| `DELETE` | `/simulation/clear-simulated` | `admin` | Delete `traffic_type="simulation"` conversation records |
| `GET` | `/audit` | Any | Search/filter immutable audit trail |
| `GET` | `/settings` | Any | List configurable runtime settings |
| `PUT` | `/settings/{key}` | `admin` | Update system setting JSON |
| `GET` | `/settings/capabilities/status` | Any | Inspect live status of spaCy, STT, Redis, and optional LLM integrations |
