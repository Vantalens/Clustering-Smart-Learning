"""Bounded operational metrics and shared request limits, without learner payloads."""

from __future__ import annotations

import hashlib
import logging
import math
from collections import defaultdict, deque
from datetime import datetime, timezone
from threading import Lock
from uuid import UUID

from sqlalchemy import Engine, case, func, select

from .persistence.schema import (
    intervention_candidates,
    learning_events,
    observer_offsets,
    provider_call_audit,
    rate_limit_buckets,
    users,
)

logger = logging.getLogger("clustering.requests")
ACCOUNT_RATE_LIMIT_SCOPES = ("compute", "tutor", "tutor-stream")


def rate_limit_bucket_id(scope: str, subject: str) -> str:
    return scope + ":" + hashlib.sha256(subject.encode("utf-8")).hexdigest()


class RateLimiter:
    def __init__(self, engine: Engine | None):
        self.engine = engine
        self._lock = Lock()
        self._memory = {}

    def consume(
        self, scope: str, subject: str, limit: int, window: int, *, now=None,
        account_id: UUID | None = None,
    ) -> bool:
        bucket_id = rate_limit_bucket_id(scope, subject)
        if self.engine is None:
            start = int(datetime.now(timezone.utc).timestamp() if now is None else now) // window
            with self._lock:
                previous, count = self._memory.get(bucket_id, (start, 0))
                count = count + 1 if previous == start else 1
                self._memory[bucket_id] = (start, min(count, limit + 1))
                # Only the anonymous demo uses process-local limits; keep memory bounded.
                if len(self._memory) > 4096:
                    self._memory = {
                        key: value for key, value in self._memory.items() if value[0] == start
                    }
                return count <= limit
        with self.engine.begin() as connection:
            if account_id is not None:
                # Match deletion's account lock; a late request cannot recreate deleted buckets.
                status = connection.execute(
                    select(users.c.status).where(users.c.id == account_id).with_for_update()
                ).scalar_one_or_none()
                if status != "active":
                    return False
            if now is None:
                stamp = connection.execute(select(func.now())).scalar_one().timestamp()
            else:
                stamp = now
            start = int(stamp) // window
            if connection.dialect.name == "postgresql":
                from sqlalchemy.dialects.postgresql import insert
            else:
                from sqlalchemy.dialects.sqlite import insert
            query = insert(rate_limit_buckets).values(id=bucket_id, window_start=start, count=1)
            result = connection.execute(
                query.on_conflict_do_update(
                    index_elements=["id"],
                    set_={
                        "window_start": start,
                        "count": case(
                            (
                                rate_limit_buckets.c.window_start == start,
                                func.min(rate_limit_buckets.c.count + 1, limit + 1)
                                if connection.dialect.name == "sqlite"
                                else func.least(rate_limit_buckets.c.count + 1, limit + 1),
                            ),
                            else_=1,
                        ),
                    },
                ).returning(rate_limit_buckets.c.count)
            ).scalar_one()
            return result <= limit


class OperationalMetrics:
    def __init__(self):
        self._lock = Lock()
        self._counts = defaultdict(lambda: {"requests": 0, "errors": 0, "limited": 0})
        self._latency = defaultdict(lambda: deque(maxlen=1000))

    def record(self, route: str, status: int, duration_ms: float):
        with self._lock:
            counters = self._counts[route]
            counters["requests"] += 1
            counters["errors"] += int(status >= 500)
            counters["limited"] += int(status == 429)
            self._latency[route].append(round(duration_ms, 3))

    def snapshot(self, engine: Engine | None):
        with self._lock:
            routes = {
                key: {
                    **value,
                    "p95Ms": sorted(self._latency[key])[
                        max(0, math.ceil(len(self._latency[key]) * 0.95) - 1)
                    ],
                }
                for key, value in self._counts.items()
            }
        usage = {"calls": 0, "inputTokens": 0, "outputTokens": 0, "unknownCalls": 0}
        pending = backlog = 0
        if engine is not None:
            with engine.connect() as connection:
                usage_row = connection.execute(
                    select(
                        func.count(provider_call_audit.c.id),
                        func.sum(provider_call_audit.c.input_tokens),
                        func.sum(provider_call_audit.c.output_tokens),
                        func.sum(case((provider_call_audit.c.status != "known", 1), else_=0)),
                    )
                ).one()
                usage = dict(zip(usage, (int(value or 0) for value in usage_row), strict=True))
                pending = connection.execute(
                    select(func.count())
                    .select_from(intervention_candidates)
                    .where(intervention_candidates.c.status == "pending")
                ).scalar_one()
                high = (
                    select(
                        learning_events.c.session_id,
                        func.max(learning_events.c.sequence).label("last"),
                    )
                    .group_by(learning_events.c.session_id)
                    .subquery()
                )
                backlog = connection.execute(
                    select(
                        func.coalesce(
                            func.sum(
                                high.c.last
                                - func.coalesce(observer_offsets.c.last_event_sequence, 0)
                            ),
                            0,
                        )
                    ).select_from(
                        high.outerjoin(
                            observer_offsets, high.c.session_id == observer_offsets.c.session_id
                        )
                    )
                ).scalar_one()
        alerts = []
        for route, values in routes.items():
            if values["requests"] >= 20 and values["errors"] / values["requests"] > 0.01:
                alerts.append({"code": "API_ERROR_RATE", "route": route})
            if values["requests"] >= 20 and values["p95Ms"] > 500:
                alerts.append({"code": "API_P95_HIGH", "route": route})
        if backlog > 100:
            alerts.append({"code": "OBSERVER_BACKLOG"})
        if usage["unknownCalls"]:
            alerts.append({"code": "PROVIDER_USAGE_UNKNOWN"})
        return {
            "routes": routes,
            "providerUsage": usage,
            "observerBacklog": int(backlog),
            "pendingInterventions": int(pending),
            "alerts": alerts,
            "scope": "per-process API samples; shared database costs and worker offsets",
        }
