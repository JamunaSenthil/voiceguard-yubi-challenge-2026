# System Architecture

## 1. End-to-End Verification Pipeline

Every call ingested into the platform traverses an independent, deterministic + NLP pipeline:

```text
Audio / Transcript Input
   │
   ▼
[1] Speech Transcription & Acoustic Parsing (transcription.py)
   │  • WAV PCM header & RMS energy inspection / RIFF INFO metadata
   │  • SpeechRecognition (PocketSphinx / optional Google STT)
   │  • Structured (.txt/.json/.csv) & unstructured transcript ingestion
   ▼
[2] Speaker Identification & Conversation Segmentation (transcription.py)
   │  • Normalizes speaker roles (Agent, Customer, System)
   │  • Computes sequential [start_time_sec, end_time_sec] timestamps
   ▼
[3] Shared NLP Analysis Layer (nlp_analyzer.py)
   │  • spaCy (en_core_web_sm) lemmatization & NER (MONEY, ORG, PERSON, etc.)
   │  • Intent classification, sentiment polarity, clause-level negation guard
   │  • Cached word/char n-gram cosine similarity matcher
   ▼
[4] Parallel Verification Engines
   ├──► Policy Violation Detector (policy_detector.py)
   │      6 categories: Guarantees, Misleading Info, False Promises,
   │      Prohibited Statements, Inappropriate Recommendations, Missing Disclosures
   ├──► Privacy & Security Detector (privacy_detector.py)
   │      Credentials, SSN, Luhn-checked PAN, Bank Accounts, DOB, Email/Phone + Masking
   └──► Invariant Verification Engine (invariant_engine.py)
          Formal DB-backed rules: never_allow, always_require, conditional_require
   │
   ▼
[5] Risk Classification & Deduplication (risk_classifier.py)
   │  • Segment + canonical category fingerprinting eliminates duplicate alerts
   │  • Nonlinear risk score (0–100) and Critical/High/Medium/Low/Safe classification
   ▼
[6] Explainable AI Report Builder (explainability.py)
   │  • Exact character span highlighting, policy/invariant citation,
   │    confidence score, detection reason, and recommended corrective action
   ▼
[7] Relational Persistence & Immutable Audit Trail (models.py / security.py)
   │  • SQLite WAL / PostgreSQL transactional persistence
   │  • AuditLog entry emitted for every detected violation and review action
   ▼
[8] Live Dashboard Analytics & Workload Simulator (analytics.py / simulator.py)
```

---

## 2. Security & Reliability Design

- **Authentication**: Stateless JWT (`HS256`) with `PBKDF2-HMAC-SHA256` (200,000 iterations + per-user 16-byte cryptographic salt).
- **Role-Based Access Control (RBAC)**:
  - `admin`: User provisioning, invariant rule CRUD, system configuration, simulation & review.
  - `reviewer`: Call ingestion, audio/transcript upload, violation status adjudication (Confirm / False Positive / Mitigated), simulation execution.
  - `auditor`: Read-only access across dashboards, explorer, reports, and immutable audit logs.
- **Input & Upload Validation**: Strict file extension allowlists, 25 MB size cap, empty-payload rejection, and SHA-256 `content_hash` duplicate-submission guard on production traffic.
- **PII Protection**: Masked transcripts and masked evidence strings are computed immediately during ingestion; UI defaults to PII-masked rendering with an explicit toggle.
- **Traffic Isolation**: Production calls (`traffic_type="production"`), synthetic benchmarks (`traffic_type="simulation"`), and accuracy evaluations (`traffic_type="evaluation"`) are stored with explicit scope tags so simulated loads never distort compliance metrics.

---

## 3. Scalability Architecture for 100,000+ Calls/Day

- `100,000 calls/day` equals an average sustained rate of **1.16 calls/second** (or ~3.5–5 calls/second during peak 8-hour business windows).
- The verification pipeline disables heavy unused dependency parsing in spaCy (`disable=["parser"]`) and caches semantic reference vectors in `SemanticMatcher`, keeping per-call CPU execution under ~50 ms single-threaded.
- `simulator.py` uses a producer-consumer `asyncio.Queue` backed by `asyncio.to_thread` worker pools (or Redis queues when `REDIS_URL` is configured) with batched SQLAlchemy commits and SQLite WAL mode (`PRAGMA journal_mode=WAL`)—or PostgreSQL in clustered deployments.
