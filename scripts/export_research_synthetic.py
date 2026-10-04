"""Run a self-contained synthetic export rehearsal; never connects to DATABASE_URL."""

from __future__ import annotations

import json
import secrets
from uuid import UUID, uuid4

from sqlalchemy import create_engine, insert
from sqlalchemy.pool import StaticPool

from apps.api.app.auth.service import AuthService
from apps.api.app.persistence.schema import learning_events, metadata
from apps.api.app.research.service import (
    ResearchConsentRequest,
    ResearchService,
    export_synthetic_research_rows,
)
from apps.api.app.sessions.service import CreateSessionRequest, SessionService


def main() -> None:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    metadata.create_all(engine)
    user_id = (
        AuthService(engine, "http://127.0.0.1:3000")
        .register("synthetic-learner@example.invalid", "SyntheticPass123")
        .user_id
    )
    session_id = UUID(
        SessionService(engine).create(
            user_id,
            CreateSessionRequest(knowledge_node_id="kmeans.assignment"),
            "synthetic-export-session",
        )["id"]
    )
    with engine.begin() as connection:
        connection.execute(
            insert(learning_events).values(
                event_id=uuid4(),
                user_id=user_id,
                session_id=session_id,
                sequence=1,
                event_type="experiment.step",
                payload={"source": "student", "experimentVersion": 2},
            )
        )
    ResearchService(engine, consent_enabled=True).put_consent(
        user_id, ResearchConsentRequest(status="granted", text_version="1.0")
    )
    rows = export_synthetic_research_rows(
        engine, {user_id}, salt=secrets.token_bytes(32), text_version="1.0"
    )
    print(
        json.dumps({"mode": "synthetic", "rowCount": len(rows), "rows": rows}, ensure_ascii=False)
    )
    engine.dispose()


if __name__ == "__main__":
    main()
