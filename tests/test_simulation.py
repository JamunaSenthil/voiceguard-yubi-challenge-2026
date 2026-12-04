"""Module 8 Tests: Concurrent Queue-Based Simulation & Throughput Verification."""

from __future__ import annotations

import pytest
from sqlalchemy.orm import sessionmaker

from app.models import Conversation, SimulationRun
from app.services.simulator import execute_simulation_run


@pytest.mark.asyncio
async def test_concurrent_simulation_benchmark(test_engine, db_session):
    TestingSession = sessionmaker(bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    run = SimulationRun(
        name="Pytest Concurrency Benchmark",
        target_daily_calls=100000,
        batch_size=25,
        concurrency=8,
        queue_backend="async_memory_queue",
        status="queued",
        total_calls=60,
        created_by="admin",
    )
    db_session.add(run)
    db_session.commit()
    db_session.refresh(run)

    await execute_simulation_run(
        run.id,
        total_calls=60,
        batch_size=25,
        concurrency=8,
        violation_rate=0.35,
        persist_records=True,
        use_redis_queue=False,
        session_factory=TestingSession,
    )

    db_session.expire_all()
    finished = db_session.query(SimulationRun).filter(SimulationRun.id == run.id).first()
    assert finished is not None
    assert finished.status == "completed", finished.summary_json
    assert finished.processed_calls == 60
    assert finished.failed_calls == 0
    assert finished.error_rate == 0.0
    assert finished.throughput_cps > 0
    assert finished.projected_daily_capacity >= 100000

    sim_convs = (
        db_session.query(Conversation)
        .filter(Conversation.simulation_run_id == run.id, Conversation.traffic_type == "simulation")
        .count()
    )
    assert sim_convs == 60


@pytest.mark.asyncio
async def test_redis_queue_simulation_path(test_engine, db_session, monkeypatch):
    """Verify Redis list queue producer/worker execution using an in-memory Redis mock."""
    import sys
    import types

    store: dict[str, list[str]] = {}

    class FakePipeline:
        def __init__(self, client):
            self._client = client
            self._ops = []

        def rpush(self, key: str, value: str):
            self._ops.append((key, value))
            return self

        def execute(self):
            for key, value in self._ops:
                store.setdefault(key, []).append(value)
            return [True] * len(self._ops)

    class FakeRedisClient:
        def ping(self):
            return True

        def pipeline(self):
            return FakePipeline(self)

        def lpop(self, key: str):
            lst = store.get(key)
            return lst.pop(0) if lst else None

        def delete(self, key: str):
            store.pop(key, None)

    fake_mod = types.SimpleNamespace(
        Redis=types.SimpleNamespace(from_url=lambda *_args, **_kwargs: FakeRedisClient())
    )
    monkeypatch.setitem(sys.modules, "redis", fake_mod)
    monkeypatch.setattr("app.services.simulator.settings.redis_url", "redis://localhost:6379/0")

    TestingSession = sessionmaker(bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    run = SimulationRun(
        name="Pytest Redis Queue Benchmark",
        target_daily_calls=100000,
        batch_size=10,
        concurrency=4,
        queue_backend="redis_queue",
        status="queued",
        total_calls=20,
        created_by="admin",
    )
    db_session.add(run)
    db_session.commit()
    db_session.refresh(run)

    await execute_simulation_run(
        run.id,
        total_calls=20,
        batch_size=10,
        concurrency=4,
        violation_rate=0.4,
        persist_records=False,
        use_redis_queue=True,
        session_factory=TestingSession,
    )

    db_session.expire_all()
    finished = db_session.query(SimulationRun).filter(SimulationRun.id == run.id).first()
    assert finished is not None
    assert finished.status == "completed", finished.summary_json
    assert finished.queue_backend == "redis_queue"
    assert finished.processed_calls == 20
    assert finished.failed_calls == 0
