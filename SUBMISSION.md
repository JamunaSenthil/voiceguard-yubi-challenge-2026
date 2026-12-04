# [Problem 4 - AI Voice Agent Safety & Invariant Verification]

**Candidate Name:** Jamuna S

**Institution:** College of Engineering Guindy, Anna University 

**Roll Identifier:** 2023103567

**GitHub Repository Link:** https://github.com/JamunaSenthil/voiceguard-yubi-challenge-2026

**Target Commit Hash:** `9bff950a493abfbb632fb2e9f363ddccacdd33c7`

## 1. Problem Definition

The task is to continuously validate autonomous voice-agent conversations at 100,000 calls per day. The platform must detect policy violations, privacy exposures, and safety invariant breaches while preserving evidence, scores, and review workflows.

## 2. Solution Approach

1. Accept audio, transcript files, or manual text and convert supported audio through a best-effort offline transcription pipeline.
2. Segment speakers and timestamps.
3. Run deterministic policy and privacy detectors.
4. Evaluate `never_allow`, `always_require`, and `conditional_require` invariants.
5. Deduplicate findings, score 0-100 risk, and produce corrective explanations.
6. Persist calls, findings, audit events, dashboards, and simulation outcomes.
7. Provide RBAC review controls and an adversarial workload simulator.

Decision rationale favors deterministic regex/rules and bounded semantic similarity for auditable, low-latency findings. An optional LLM is not a correctness dependency.

## 3. User Interface

A React/Tailwind operational console contains upload, call analysis, violation review, invariant management, dashboards, audit logs, simulation, reporting, and RBAC screens.

## 4. System Architecture

FastAPI routes dispatch to independent transcription, policy, privacy, invariant, explainability, and simulation services. SQLAlchemy persists evidence; SQLite supports the one-command demo and PostgreSQL is supported through configuration. Semantic similarity uses TF-IDF/n-gram and cosine scores with negation guards. Async queue fallback and Redis integration isolate 100K/day simulation workloads.

## 5. Invariants and Edge Conditions

Tests enforce PII masking, malformed-input handling, bounded scores, invariant truth tables, deduplicated findings, production/simulation separation, authentication boundaries, and file validation. Out-of-scope or unsupported audio must return honest failure data rather than fabricated transcripts. The sanitized release's backend test suite passed 30 tests during pre-publication validation.

## 6. Empirical Benchmarks

The local report records 13 labeled cases with 1.00 precision/recall/F1, and a 500-call in-memory concurrent simulation measured at 24.04 calls/sec (20.77x the average 100,000-call/day rate). A separate 50-request Locust run recorded 0 HTTP failures and 6.79 aggregate requests/sec. These are small synthetic/local runs, not production guarantees; environment and test parameters are in `src/docs/PERFORMANCE_REPORT.md`.

## 7. Trade-Off and Scalability

SQLite and deterministic rules optimize reproducibility and auditability but need PostgreSQL and distributed queues for sustained multi-node scale. In the recorded 16-user Locust run, manual analysis was the slowest route (2.759 s average, 4.731 s maximum); NLP and serialized SQLite writes are the primary scale risks. A 10x load was not directly benchmarked. Remediation is worker sharding, Redis queues, batched writes, PostgreSQL, read replicas, caching, and horizontal API deployment behind a load balancer.

## 8. AI Assistance Audit

Copilot in VS Code was used for implementation assistance, test troubleshooting, and documentation. During the repository move, an AI-generated pytest invocation assumed the repository root was on Python's import path; collection failed with `ModuleNotFoundError: tests`. The failure was reproduced by running pytest, diagnosed as a root-path issue, and fixed by adding the project root to pytest's configured `pythonpath`; the sanitized release's backend test suite then passed 30 tests.
