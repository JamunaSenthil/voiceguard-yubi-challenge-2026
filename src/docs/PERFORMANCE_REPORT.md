# Performance & Safety Evaluation Report

**Platform:** AI Voice Agent Safety & Invariant Verification Platform  
**Environment:** Windows (Localhost `127.0.0.1`), Python 3.14.2, FastAPI + SQLite (WAL mode), spaCy `en_core_web_sm` (`disable=["parser"]`)

> [!NOTE]
> All metrics below are from actual measured runs in this workspace. Simulated workload benchmarks and Locust HTTP load tests are explicitly distinguished from production call traffic.
> CPU model and memory capacity were not captured for these runs, so absolute throughput should not be compared across machines. The 13-case evaluation set and generated simulation conversations are synthetic; the sample size is too small to claim production accuracy or 10x scale performance.

---

## 1. Detection Accuracy Evaluation (`run_labeled_evaluation`)

Evaluated against the 13-case labeled ground-truth dataset (`5` compliant/safe conversations, `8` policy/privacy/invariant violation scenarios) in `src/backend/app/services/evaluator.py`:

| Metric | Measured Value |
| :--- | :--- |
| **Total Cases** | `13` (`5` Safe, `8` Violations) |
| **True Positives (TP)** | `8` |
| **True Negatives (TN)** | `5` |
| **False Positives (FP)** | `0` |
| **False Negatives (FN)** | `0` |
| **Precision** | `1.00` (`100%`) |
| **Recall** | `1.00` (`100%`) |
| **F1-Score** | `1.00` |
| **False-Positive Rate (FPR)** | `0.00%` |
| **False-Negative Rate (FNR)** | `0.00%` |
| **Error Rate** | `0.00%` |
| **Average Latency (incl. cold spaCy load)** | `132.09 ms` (warm cases: `26.68–76.06 ms`) |
| **Sequential Throughput** | `7.57 calls/sec` |

### Key Accuracy Highlights
- **Negation-Aware Policy Guards:** Safe disclaimers such as *"I cannot guarantee loan approval because every application requires full underwriting review"* (`EVAL-SAFE-01`) and *"past performance does not guarantee future results"* (`EVAL-SAFE-02`) produced `0` false positives.
- **Luhn-Validated PCI Detection:** Non-Luhn 16-digit order reference numbers (`EVAL-SAFE-03`) were not misclassified as payment card numbers.
- **Multi-Engine Coverage:** All 6 policy categories plus SSN/credential/account PII exposure were detected with `0` false negatives.

---

## 2. 100,000 Calls/Day Concurrent Simulation Benchmark

`100,000 calls/day` requires a sustained average of **`1.16 calls/sec`** (`100,000 / 86,400`).  
Measured using `execute_simulation_run` (`total_calls=500`, `concurrency=16`, `batch_size=50`, `violation_rate=0.28`, `queue_backend="async_memory_queue"`, `persist_records=False`):

| Metric | Measured Value |
| :--- | :--- |
| **Calls Processed** | `500 / 500` |
| **Failed Calls / Error Rate** | `0` (`0.00%`) |
| **Total Wall-Clock Duration** | `20.795 s` |
| **Observed Throughput** | `24.04 calls/sec` |
| **Projected 24h Capacity** | `2,077,056 calls/day` (**20.77x** the 100k/day target) |
| **Average Worker Latency** | `651.42 ms` |
| **P95 Latency** | `1,055.49 ms` |
| **P99 Latency** | `1,185.07 ms` |

---

## 3. Locust HTTP End-to-End Load Test (`src/backend/locustfile.py`)

Measured against a single-worker `uvicorn` instance (`127.0.0.1:8000`) with `16` concurrent simulated users (`-u 16 -r 4 -t 10s --only-summary`), combining JWT login, full pipeline `POST /api/v1/conversations/analyze-manual` persistence, dashboard SQL aggregation, and conversation listing:

| Endpoint | Requests | Failures | Avg (ms) | Median (ms) | Max (ms) | Req/s |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `POST /api/v1/auth/login` | `16` | `0 (0.00%)` | `923` | `980` | `1452` | `2.17` |
| `POST /api/v1/conversations/analyze-manual` | `15` | `0 (0.00%)` | `2759` | `2300` | `4731` | `2.04` |
| `GET /api/v1/analytics/dashboard` | `11` | `0 (0.00%)` | `706` | `730` | `1632` | `1.49` |
| `GET /api/v1/conversations?limit=25` | `8` | `0 (0.00%)` | `418` | `250` | `1293` | `1.09` |
| **Aggregated** | **`50`** | **`0 (0.00%)`** | **`1345`** | **`980`** | **`4731`** | **`6.79`** |

- **Zero HTTP Errors:** `0 / 50` failed requests (`0.00%` failure rate) under concurrent SQLite WAL writes and PBKDF2-SHA256 authentication.
- **Scaling Note:** For multi-node production deployments above single-host SQLite throughput, set `VASP_DATABASE_URL` to PostgreSQL and `REDIS_URL` to a Redis cluster so `simulator.py` and background workers distribute queued tasks across multiple `uvicorn` / worker replicas.
