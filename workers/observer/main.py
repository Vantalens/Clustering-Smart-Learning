from __future__ import annotations

import json
import os
from uuid import uuid4

from sqlalchemy import Engine, and_, create_engine, exists, func, select, text

from apps.api.app.observer.service import ObserverService
from apps.api.app.persistence.revision import REQUIRED_REVISION
from apps.api.app.persistence.schema import (
    learning_events,
    learning_sessions,
    observer_offsets,
    proactive_settings,
)


def run_batch(
    engine: Engine, *, limit: int = 50, worker_id: str = "observer-local"
) -> dict[str, int]:
    """Process one bounded batch of opted-in sessions with a contiguous new event."""
    if not 1 <= limit <= 500:
        raise ValueError("OBS_MAX_SESSIONS must be between 1 and 500")
    next_sequence = func.coalesce(observer_offsets.c.last_event_sequence, 0) + 1
    with engine.connect() as connection:
        sessions = connection.execute(
            select(learning_sessions.c.user_id, learning_sessions.c.id)
            .join(
                proactive_settings,
                proactive_settings.c.user_id == learning_sessions.c.user_id,
            )
            .outerjoin(observer_offsets, observer_offsets.c.session_id == learning_sessions.c.id)
            .where(
                and_(
                    learning_sessions.c.status == "active",
                    proactive_settings.c.enabled.is_(True),
                    exists(
                        select(learning_events.c.event_id).where(
                            and_(
                                learning_events.c.session_id == learning_sessions.c.id,
                                learning_events.c.sequence == next_sequence,
                            )
                        )
                    ),
                )
            )
            .order_by(learning_sessions.c.updated_at, learning_sessions.c.id)
            .limit(limit)
        ).all()
    service = ObserverService(engine)
    result = {"examined": 0, "processed": 0, "candidate_created": 0, "leased": 0}
    for user_id, session_id in sessions:
        outcome = service.process_session(user_id, session_id, worker_id)
        result["examined"] += 1
        status = outcome["status"]
        if status in result:
            result[status] += 1
    return result


def main() -> None:
    if os.environ.get("OBSERVER_ENABLED", "false").lower() != "true":
        print(
            json.dumps(
                {"worker": "observer", "status": "disabled", "reason": "feature_flag_disabled"}
            )
        )
        return
    if os.environ.get("PERSISTENCE_MODE", "memory") != "postgres":
        print(
            json.dumps(
                {"worker": "observer", "status": "disabled", "reason": "postgres_required"}
            )
        )
        return
    database_url = os.environ.get("DATABASE_URL", "")
    if not database_url.startswith("postgresql+psycopg://"):
        raise RuntimeError("Observer worker requires a psycopg DATABASE_URL")
    try:
        limit = int(os.environ.get("OBS_MAX_SESSIONS", "50"))
    except ValueError as error:
        raise RuntimeError("OBS_MAX_SESSIONS must be an integer") from error
    worker_id = f"observer-{uuid4().hex}"
    engine = create_engine(database_url, pool_pre_ping=True)
    try:
        with engine.connect() as connection:
            revision = connection.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar_one()
        if revision != REQUIRED_REVISION:
            raise RuntimeError("Observer worker requires the current database migration")
        result = run_batch(engine, limit=limit, worker_id=worker_id)
        print(json.dumps({"worker": "observer", "status": "ok", **result}))
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
