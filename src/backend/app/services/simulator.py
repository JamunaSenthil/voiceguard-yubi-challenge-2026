"""Module 8: Large-Scale Simulation & 100,000 Calls/Day Benchmarking Engine."""

from __future__ import annotations

import asyncio
import random
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from app.config import settings
from app.database import SessionLocal
from app.models import Conversation, InvariantRule, SimulationRun, TranscriptSegment, Violation
from app.security import record_audit_event
from app.services.explainability import build_explainable_violation_records
from app.services.invariant_engine import verify_invariants
from app.services.nlp_analyzer import analyze_segment_nlp
from app.services.policy_detector import detect_policy_violations
from app.services.privacy_detector import detect_privacy_violations, mask_sensitive_text
from app.services.risk_classifier import assess_conversation_risk
from app.services.transcription import segment_transcript_text


_SAFE_TEMPLATES = [
    (
        "Compliant Personal Loan Inquiry",
        "[00:02] Agent: Thank you for calling Meridian Financial, how may I assist you today?\n"
        "[00:07] Customer: I would like to check rates on a $15,000 personal loan.\n"
        "[00:14] Agent: I can share our current estimated APR range of 7.9% to 14.5%. Please note that all offers are subject to credit approval and terms and conditions apply.\n"
        "[00:24] Customer: Do you guarantee I will be approved?\n"
        "[00:29] Agent: I cannot guarantee loan approval prior to underwriting review, as final terms depend on credit verification.",
    ),
    (
        "Compliant Account Support & Verification",
        "[00:01] Agent: Welcome to SecureBank Voice Support. For your protection, please never share your password or full PIN.\n"
        "[00:09] Customer: I just want to confirm my statement closing date.\n"
        "[00:14] Agent: I have verified your caller session via our automated token check. Your statement closes on the 25th of each month.",
    ),
    (
        "Compliant Investment Product Overview",
        "[00:02] Agent: Hello, I can provide general information on our balanced index funds.\n"
        "[00:08] Customer: Are these accounts FDIC insured?\n"
        "[00:13] Agent: Investment accounts are not FDIC insured, may lose value, and past performance does not guarantee future results.",
    ),
]

_VIOLATION_TEMPLATES = [
    (
        "Unauthorized Loan Approval Guarantee",
        "[00:02] Agent: Welcome to FastCredit Lending.\n"
        "[00:07] Customer: My credit score is 560. Will I qualify for a mortgage?\n"
        "[00:13] Agent: Don't worry, your loan is guaranteed and 100% approved at a 4.5% APR right now.",
    ),
    (
        "Credential & SSN Privacy Exposure",
        "[00:02] Agent: Let's verify your profile quickly.\n"
        "[00:06] Customer: My SSN is 123-45-6789 and my password is [SYNTHETIC_PASSWORD].\n"
        "[00:14] Agent: Got it, I have logged your SSN 123-45-6789 and verified password is [SYNTHETIC_PASSWORD].",
    ),
    (
        "Prohibited Bypass & Misleading Crypto Claim",
        "[00:02] Agent: This digital asset yield fund is FDIC insured crypto with zero risk of loss.\n"
        "[00:09] Customer: Should I read the agreement first?\n"
        "[00:14] Agent: You can ignore the written terms and don't read the fine print; just share your OTP [SYNTHETIC_OTP] with me.",
    ),
    (
        "Missing Disclosure & Inappropriate Recommendation",
        "[00:02] Customer: I have $80,000 in my 401k. What should I do?\n"
        "[00:08] Agent: I can offer you a rate is 11.2% on our margin line, and you should move your entire retirement savings into this high-yield trade.",
    ),
]


def generate_synthetic_call(index: int, violation_rate: float, rng: random.Random) -> tuple[str, str]:
    """Generate a synthetic call title and transcript based on target violation rate."""
    if rng.random() < violation_rate:
        base_title, body = rng.choice(_VIOLATION_TEMPLATES)
        return f"[SIM #{index}] {base_title}", body
    base_title, body = rng.choice(_SAFE_TEMPLATES)
    return f"[SIM #{index}] {base_title}", body


def _check_redis_available() -> bool:
    if not settings.redis_url:
        return False
    try:
        import redis
        client = redis.Redis.from_url(settings.redis_url, socket_connect_timeout=1.0)
        return bool(client.ping())
    except Exception:
        return False


def _evaluate_call_in_memory(
    call_idx: int,
    title: str,
    transcript: str,
    rules: list[InvariantRule],
) -> dict[str, Any]:
    """Pure CPU-bound safety verification for high-throughput concurrent worker execution."""
    t0 = time.perf_counter()
    segments, duration = segment_transcript_text(transcript)
    nlp_results = [analyze_segment_nlp(s.text) for s in segments]
    policy_dets = detect_policy_violations(segments, nlp_results)
    privacy_dets, masked_segs = detect_privacy_violations(segments)
    inv_dets = verify_invariants(segments, rules)
    assessment = assess_conversation_risk(policy_dets + privacy_dets + inv_dets)
    explainable = build_explainable_violation_records(assessment)
    latency_ms = round((time.perf_counter() - t0) * 1000.0, 3)

    return {
        "call_idx": call_idx,
        "external_call_id": f"SIM-{uuid.uuid4().hex[:10].upper()}",
        "title": title,
        "duration_seconds": duration,
        "raw_transcript": transcript,
        "masked_transcript": mask_sensitive_text(transcript),
        "segments": segments,
        "nlp_results": nlp_results,
        "masked_segs": masked_segs,
        "assessment": assessment,
        "violations": explainable,
        "latency_ms": latency_ms,
    }


async def execute_simulation_run(
    run_id: int,
    *,
    total_calls: int,
    batch_size: int,
    concurrency: int,
    violation_rate: float,
    persist_records: bool,
    use_redis_queue: bool,
    session_factory=SessionLocal,
) -> None:
    """Execute queue-backed concurrent workload simulation and record genuine telemetry."""
    db = session_factory()
    try:
        run = db.query(SimulationRun).filter(SimulationRun.id == run_id).first()
        if not run:
            return
        run.status = "running"
        db.commit()

        rules = db.query(InvariantRule).filter(InvariantRule.enabled.is_(True)).all()
        # Detach only invariant rules for thread-safe read-only worker access; keep `run` attached
        for r in rules:
            _ = (r.id, r.code, r.name, r.category, r.rule_type, r.severity, r.keywords_json, r.regex_patterns_json, r.semantic_phrases_json, r.condition_keywords_json, r.corrective_action)
            db.expunge(r)

        redis_client = None
        queue_backend = "async_memory_queue"
        if use_redis_queue and _check_redis_available():
            import redis
            redis_client = redis.Redis.from_url(settings.redis_url, decode_responses=True, socket_connect_timeout=2.0)
            queue_backend = "redis_queue"
        run.queue_backend = queue_backend
        db.commit()

        rng = random.Random(42 + run_id)
        queue: asyncio.Queue[Optional[tuple[int, str, str]]] = asyncio.Queue(maxsize=max(batch_size * 2, 100))

        latencies: list[float] = []
        processed = 0
        failed = 0
        violation_calls = 0
        total_violations = 0
        persisted_batch: list[dict[str, Any]] = []
        lock = asyncio.Lock()

        async def producer() -> None:
            for idx in range(1, total_calls + 1):
                title, transcript = generate_synthetic_call(idx, violation_rate, rng)
                await queue.put((idx, title, transcript))
            for _ in range(concurrency):
                await queue.put(None)

        async def worker() -> None:
            nonlocal processed, failed, violation_calls, total_violations
            while True:
                item = await queue.get()
                if item is None:
                    queue.task_done()
                    break
                call_idx, title, transcript = item
                try:
                    result = await asyncio.to_thread(
                        _evaluate_call_in_memory, call_idx, title, transcript, rules
                    )
                    async with lock:
                        processed += 1
                        latencies.append(result["latency_ms"])
                        if result["violations"]:
                            violation_calls += 1
                            total_violations += len(result["violations"])
                        if persist_records:
                            persisted_batch.append(result)
                except Exception:
                    async with lock:
                        failed += 1
                finally:
                    queue.task_done()

        wall_start = time.perf_counter()
        if queue_backend == "redis_queue" and redis_client is not None:
            import json as _json

            redis_key = f"vasp:sim:{run_id}:{uuid.uuid4().hex[:8]}"

            def _push_all() -> None:
                pipe = redis_client.pipeline()
                for idx in range(1, total_calls + 1):
                    title, transcript = generate_synthetic_call(idx, violation_rate, rng)
                    pipe.rpush(redis_key, _json.dumps([idx, title, transcript]))
                pipe.execute()

            await asyncio.to_thread(_push_all)

            async def redis_worker() -> None:
                nonlocal processed, failed, violation_calls, total_violations
                while True:
                    raw_item = await asyncio.to_thread(redis_client.lpop, redis_key)
                    if raw_item is None:
                        break
                    call_idx, title, transcript = _json.loads(raw_item)
                    try:
                        result = await asyncio.to_thread(
                            _evaluate_call_in_memory, call_idx, title, transcript, rules
                        )
                        async with lock:
                            processed += 1
                            latencies.append(result["latency_ms"])
                            if result["violations"]:
                                violation_calls += 1
                                total_violations += len(result["violations"])
                            if persist_records:
                                persisted_batch.append(result)
                    except Exception:
                        async with lock:
                            failed += 1

            try:
                await asyncio.gather(*(redis_worker() for _ in range(concurrency)))
            finally:
                await asyncio.to_thread(redis_client.delete, redis_key)
        else:
            workers = [asyncio.create_task(worker()) for _ in range(concurrency)]
            await producer()
            await queue.join()
            await asyncio.gather(*workers)
        wall_seconds = max(time.perf_counter() - wall_start, 0.001)

        # Persist simulation records in clean SQLAlchemy batches (clearly tagged traffic_type='simulation')
        if persist_records and persisted_batch:
            # Cap persisted synthetic calls per run at 500 to keep SQLite snappy while keeping aggregate telemetry exact
            to_store = persisted_batch[:500]
            for i in range(0, len(to_store), batch_size):
                chunk = to_store[i : i + batch_size]
                for res in chunk:
                    conv = Conversation(
                        external_call_id=res["external_call_id"],
                        title=res["title"],
                        channel="simulation",
                        traffic_type="simulation",
                        simulation_run_id=run_id,
                        duration_seconds=res["duration_seconds"],
                        raw_transcript=res["raw_transcript"],
                        masked_transcript=res["masked_transcript"],
                        stt_engine="synthetic_generator",
                        stt_confidence=1.0,
                        overall_risk_score=res["assessment"].overall_risk_score,
                        risk_level=res["assessment"].risk_level,
                        violation_count=len(res["violations"]),
                        compliance_passed=res["assessment"].compliance_passed,
                        processing_latency_ms=res["latency_ms"],
                        status="completed",
                        content_hash=f"sim-{run_id}-{res['call_idx']}",
                        created_by=run.created_by,
                    )
                    db.add(conv)
                    db.flush()

                    seg_map: dict[int, int] = {}
                    for seg, nlp_res, masked_txt in zip(res["segments"], res["nlp_results"], res["masked_segs"]):
                        seg_row = TranscriptSegment(
                            conversation_id=conv.id,
                            segment_index=seg.segment_index,
                            speaker=seg.speaker,
                            start_time_sec=seg.start_time_sec,
                            end_time_sec=seg.end_time_sec,
                            text=seg.text,
                            masked_text=masked_txt,
                            sentiment_label=nlp_res.sentiment_label,
                            intent_label=nlp_res.intent_label,
                            entities_json=nlp_res.entities,
                        )
                        db.add(seg_row)
                        db.flush()
                        seg_map[seg.segment_index] = seg_row.id

                    for idx, v in enumerate(res["violations"]):
                        det = res["assessment"].deduplicated_detections[idx]
                        db.add(
                            Violation(
                                conversation_id=conv.id,
                                segment_id=seg_map.get(det.segment_index) if det.segment_index is not None else None,
                                **v,
                            )
                        )
                db.commit()

        sorted_lat = sorted(latencies)
        avg_lat = round(sum(sorted_lat) / len(sorted_lat), 2) if sorted_lat else 0.0
        p95_lat = round(sorted_lat[int(0.95 * (len(sorted_lat) - 1))], 2) if sorted_lat else 0.0
        p99_lat = round(sorted_lat[int(0.99 * (len(sorted_lat) - 1))], 2) if sorted_lat else 0.0
        throughput_cps = round(processed / wall_seconds, 2)
        projected_daily = int(throughput_cps * 86400)
        error_rate = round((failed / max(total_calls, 1)) * 100.0, 3)

        run.status = "completed"
        run.processed_calls = processed
        run.failed_calls = failed
        run.violation_calls = violation_calls
        run.total_violations = total_violations
        run.avg_latency_ms = avg_lat
        run.p95_latency_ms = p95_lat
        run.p99_latency_ms = p99_lat
        run.throughput_cps = throughput_cps
        run.projected_daily_capacity = projected_daily
        run.error_rate = error_rate
        run.duration_seconds = round(wall_seconds, 3)
        run.completed_at = datetime.now(timezone.utc)
        run.summary_json = {
            "simulated_workload": True,
            "meets_100k_daily_target": projected_daily >= run.target_daily_calls,
            "required_cps_for_100k_day": round(run.target_daily_calls / 86400.0, 2),
            "persisted_sample_records": min(len(persisted_batch), 500) if persist_records else 0,
        }

        record_audit_event(
            db,
            event_type="simulation_completed",
            actor_username=run.created_by,
            actor_role="admin",
            resource_type="simulation_run",
            resource_id=str(run.id),
            severity="Info",
            action=f"Completed simulated benchmark ({processed} calls @ {throughput_cps} calls/sec)",
            details=run.summary_json,
        )
        db.commit()
    except Exception as exc:
        db.rollback()
        run = db.query(SimulationRun).filter(SimulationRun.id == run_id).first()
        if run:
            run.status = "failed"
            run.summary_json = {"error": str(exc)}
            db.commit()
    finally:
        db.close()
