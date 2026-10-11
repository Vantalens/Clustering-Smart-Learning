from __future__ import annotations

from sqlalchemy import Connection, text

CURRENT_DATABASE_REVISION = "20261011_0008"
REQUIRED_REVISION = CURRENT_DATABASE_REVISION


def require_current_database_revision(connection: Connection, *, component: str) -> str:
    """Fail fast unless the database is at the single supported Alembic head."""
    revisions = tuple(connection.execute(text("SELECT version_num FROM alembic_version")).scalars())
    if revisions != (CURRENT_DATABASE_REVISION,):
        found = ", ".join(revisions) if revisions else "none"
        raise RuntimeError(
            f"{component} requires database migration {CURRENT_DATABASE_REVISION}; found {found}"
        )
    return revisions[0]
