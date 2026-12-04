"""Module 7: Enterprise Monitoring Dashboard Analytics from Actual Processed Records."""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.models import Conversation, SimulationRun, Violation


def compute_dashboard_metrics(
    db: Session,
    *,
    traffic_type: Optional[str] = "production",
) -> dict[str, Any]:
    """Compute all dashboard KPIs, trends, latency, throughput, and FP stats from real DB rows."""
    conv_q = db.query(Conversation)
    if traffic_type and traffic_type != "all":
        conv_q = conv_q.filter(Conversation.traffic_type == traffic_type)
    conversations = conv_q.order_by(Conversation.created_at.asc()).all()

    conv_ids = [c.id for c in conversations]
    violations: list[Violation] = []
    if conv_ids:
        # Query in chunks to stay well under SQLite variable limit
        for i in range(0, len(conv_ids), 500):
            chunk = conv_ids[i : i + 500]
            violations.extend(db.query(Violation).filter(Violation.conversation_id.in_(chunk)).all())

    total_calls = len(conversations)
    compliant_calls = sum(1 for c in conversations if c.compliance_passed)
    compliance_pct = round((compliant_calls / total_calls) * 100.0, 2) if total_calls else 100.0

    total_violations = len(violations)
    critical_count = sum(1 for v in violations if v.severity == "Critical")
    high_count = sum(1 for v in violations if v.severity == "High")
    medium_count = sum(1 for v in violations if v.severity == "Medium")
    low_count = sum(1 for v in violations if v.severity == "Low")
    pii_count = sum(1 for v in violations if v.is_pii)

    latencies = sorted(c.processing_latency_ms for c in conversations if c.processing_latency_ms >= 0)
    avg_latency_ms = round(sum(latencies) / len(latencies), 2) if latencies else 0.0
    p95_latency_ms = round(latencies[int(0.95 * (len(latencies) - 1))], 2) if latencies else 0.0

    # Empirical throughput based on observed pipeline latency (or latest simulation run if simulation view)
    throughput_cps = round(1000.0 / avg_latency_ms, 2) if avg_latency_ms > 0 else 0.0
    latest_sim = (
        db.query(SimulationRun)
        .filter(SimulationRun.status == "completed")
        .order_by(SimulationRun.completed_at.desc())
        .first()
    )

    # Reviewer-verified False Positive statistics (strictly from reviewed records)
    reviewed_violations = [v for v in violations if v.status in ("confirmed", "false_positive", "mitigated")]
    false_positives = sum(1 for v in reviewed_violations if v.status == "false_positive")
    false_positive_rate = (
        round((false_positives / len(reviewed_violations)) * 100.0, 2)
        if reviewed_violations
        else 0.0
    )

    # Category distribution
    cat_counts = Counter(v.category for v in violations)
    category_distribution = [
        {"category": cat, "count": count}
        for cat, count in cat_counts.most_common()
    ]

    # Severity distribution
    severity_distribution = [
        {"severity": "Critical", "count": critical_count},
        {"severity": "High", "count": high_count},
        {"severity": "Medium", "count": medium_count},
        {"severity": "Low", "count": low_count},
    ]

    # Daily violation & call trends
    daily_map: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"date": "", "calls": 0, "violations": 0, "critical_high": 0, "compliant": 0}
    )
    conv_date_map = {}
    for c in conversations:
        day = c.created_at.strftime("%Y-%m-%d")
        conv_date_map[c.id] = day
        daily_map[day]["date"] = day
        daily_map[day]["calls"] += 1
        if c.compliance_passed:
            daily_map[day]["compliant"] += 1

    for v in violations:
        day = conv_date_map.get(v.conversation_id) or v.created_at.strftime("%Y-%m-%d")
        daily_map[day]["date"] = day
        daily_map[day]["violations"] += 1
        if v.severity in ("Critical", "High"):
            daily_map[day]["critical_high"] += 1

    daily_trends = [daily_map[k] for k in sorted(daily_map.keys())]

    # Source breakdown across production vs simulation vs evaluation
    prod_count = db.query(Conversation).filter(Conversation.traffic_type == "production").count()
    sim_count = db.query(Conversation).filter(Conversation.traffic_type == "simulation").count()
    eval_count = db.query(Conversation).filter(Conversation.traffic_type == "evaluation").count()

    return {
        "traffic_scope": traffic_type or "all",
        "kpis": {
            "total_calls_processed": total_calls,
            "compliant_calls": compliant_calls,
            "total_violations_detected": total_violations,
            "compliance_percentage": compliance_pct,
            "critical_violations": critical_count,
            "high_violations": high_count,
            "critical_and_high_violations": critical_count + high_count,
            "pii_exposures": pii_count,
            "avg_processing_latency_ms": avg_latency_ms,
            "p95_processing_latency_ms": p95_latency_ms,
            "estimated_single_worker_cps": throughput_cps,
            "reviewed_violations_count": len(reviewed_violations),
            "false_positive_count": false_positives,
            "false_positive_rate_pct": false_positive_rate,
        },
        "traffic_breakdown": {
            "production_calls": prod_count,
            "simulation_calls": sim_count,
            "evaluation_calls": eval_count,
        },
        "latest_simulation_benchmark": {
            "run_id": latest_sim.id,
            "name": latest_sim.name,
            "throughput_cps": latest_sim.throughput_cps,
            "projected_daily_capacity": latest_sim.projected_daily_capacity,
            "avg_latency_ms": latest_sim.avg_latency_ms,
            "p95_latency_ms": latest_sim.p95_latency_ms,
            "error_rate": latest_sim.error_rate,
            "completed_at": latest_sim.completed_at.isoformat() if latest_sim.completed_at else None,
        }
        if latest_sim
        else None,
        "daily_trends": daily_trends,
        "category_distribution": category_distribution,
        "severity_distribution": severity_distribution,
    }
