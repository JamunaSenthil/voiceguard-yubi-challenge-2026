# Problem 4 – AI Voice Agent Safety & Invariant Verification

**Candidate Name:** Jamuna S

**Institution:** College of Engineering Guindy, Anna University

**Roll Identifier:** 2023103567

**GitHub Repository Link:** https://github.com/JamunaSenthil/voiceguard-yubi-challenge-2026

**Target Commit Hash:** `9bff950a493abfbb632fb2e9f363ddccacdd33c7`

## 1. Problem Definition

VoiceGuard validates autonomous voice-agent conversations against a target of 100,000 calls per day. It detects policy violations, privacy exposures, and safety invariant breaches while maintaining evidence, risk scores, and review workflows.

## 2. Solution Approach with Use Case

VoiceGuard accepts audio, transcript files, and manual text. It performs transcription, speaker segmentation, policy and privacy detection, invariant evaluation, finding deduplication, risk scoring, and corrective explanation.

It evaluates `never_allow`, `always_require`, and `conditional_require` invariants.

**Use case:** When a banking agent guarantees loan approval without authorization, VoiceGuard identifies the policy violation, evaluates the relevant invariant, calculates risk, and makes the finding available for review.

Deterministic rules and bounded semantic similarity provide explainable detection. An optional LLM is not required for core correctness.

## 3. User Interface Design

The React and Tailwind CSS dashboard provides conversation upload, analysis, violation review, invariant management, risk dashboards, audit logs, simulation, reporting, and role-based access control.

## 4. System Architecture & Technical Approach

FastAPI handles API requests and dispatches them to independent transcription, policy, privacy, invariant, explainability, and simulation services. SQLAlchemy manages persistence using SQLite WAL, with PostgreSQL supported through configuration.

Semantic matching uses TF-IDF/n-grams and cosine similarity with negation safeguards. Asynchronous queue processing and Redis integration support workload scaling.

## 5. Invariants, Concurrency & Edge Conditions

Tests cover PII masking, malformed inputs, bounded risk scores, invariant truth tables, duplicate findings, production/simulation separation, authentication, file validation, and adversarial bypass attempts.

Unreliable or unsupported audio is handled as inconclusive rather than producing fabricated transcripts. The complete test suite passes **47 tests**, with two dependency deprecation warnings.

## 6. Empirical Benchmarks & Performance Metrics

The local evaluation used 13 synthetic labeled cases: 5 safe and 8 violation scenarios. Precision, recall, and F1 were all 1.00.

A 500-call in-memory simulation with 16 workers achieved:

- Execution time: 20.795 seconds
- Throughput: 24.04 calls/sec
- Projected throughput: 2,077,056 calls/day
- Average worker latency: 651.42 ms
- P95 latency: 1,055.49 ms
- P99 latency: 1,185.07 ms
- Errors: 0

A separate 50-request Locust HTTP test recorded zero failures and 6.79 aggregate requests/sec. These are synthetic local results, not production guarantees. The in-memory simulation does not establish database-persisted throughput. Detailed results are in `src/docs/PERFORMANCE_REPORT.md`.

## 7. Trade-Off Analysis & Scalability Limits

SQLite and deterministic rules provide reproducibility and auditability but may limit concurrent write performance. The Locust test identified manual analysis as the slowest route, averaging 2.759 seconds with a maximum of 4.731 seconds.

A 10x workload was not directly benchmarked. Future improvements include PostgreSQL, Redis queues, worker sharding, batched writes, caching, read replicas, and horizontal API scaling.

## 8. AI Assistance Audit Log

GitHub Copilot in VS Code assisted with implementation, troubleshooting, and documentation. An initial pytest invocation failed because the repository root was missing from the Python import path. The issue was reproduced and fixed through the `pythonpath` configuration in `pytest.ini`. The final test suite passed 47 tests.
