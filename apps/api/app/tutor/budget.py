"""Shared, fail-closed call reservations; unknown usage is never refunded."""

from __future__ import annotations

from contextlib import nullcontext
from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import Connection, Engine, func, select, update

from ..persistence.schema import provider_budgets, provider_call_audit

RESERVED_TOKENS = 17_408  # UTF-8 request byte bound + maximum output; conservative token ceiling.


class ProviderBudget:
    def __init__(self, engine: Engine, *, call_limit: int, token_limit: int):
        if not 1 <= call_limit <= 20 or token_limit < RESERVED_TOKENS:
            raise ValueError("Explicit bounded monthly call/token limits are required")
        self.engine, self.call_limit, self.token_limit = engine, call_limit, token_limit

    def reserve(self, turn_id: UUID, claim_token: UUID, model: str) -> bool:
        with self.engine.begin() as connection:
            now = connection.execute(select(func.now())).scalar_one()
            budget_id = f"deepseek:{now:%Y-%m}"
            if connection.dialect.name == "postgresql":
                from sqlalchemy.dialects.postgresql import insert
            else:
                from sqlalchemy.dialects.sqlite import insert
            connection.execute(
                insert(provider_budgets)
                .values(
                    id=budget_id,
                    call_limit=self.call_limit,
                    token_limit=self.token_limit,
                )
                .on_conflict_do_nothing(index_elements=["id"])
            )
            row = (
                connection.execute(
                    select(provider_budgets)
                    .where(
                        provider_budgets.c.id == budget_id,
                    )
                    .with_for_update()
                )
                .mappings()
                .one()
            )
            # An instance cannot silently reset or increase an established shared budget.
            if row["call_limit"] != self.call_limit or row["token_limit"] != self.token_limit:
                return False
            if (
                connection.execute(
                    select(provider_call_audit.c.id).where(
                        provider_call_audit.c.turn_id == turn_id,
                    )
                ).first()
                is not None
            ):
                return False
            reserved = connection.execute(
                update(provider_budgets)
                .where(
                    provider_budgets.c.id == budget_id,
                    provider_budgets.c.calls_reserved < self.call_limit,
                    provider_budgets.c.tokens_reserved + RESERVED_TOKENS <= self.token_limit,
                )
                .values(
                    calls_reserved=provider_budgets.c.calls_reserved + 1,
                    tokens_reserved=provider_budgets.c.tokens_reserved + RESERVED_TOKENS,
                )
            )
            if reserved.rowcount != 1:
                return False
            connection.execute(
                insert(provider_call_audit).values(
                    id=uuid4(),
                    budget_id=budget_id,
                    turn_id=turn_id,
                    claim_token=claim_token,
                    reserved_tokens=RESERVED_TOKENS,
                    model=model,
                )
            )
            return True

    def settle(
        self, turn_id: UUID, claim_token: UUID, outcome, *, disposition: str,
        connection: Connection | None = None,
    ) -> None:
        with self.engine.begin() if connection is None else nullcontext(connection) as connection:
            row = (
                connection.execute(
                    select(provider_call_audit)
                    .where(
                        provider_call_audit.c.turn_id == turn_id,
                        provider_call_audit.c.claim_token == claim_token,
                    )
                    .with_for_update()
                )
                .mappings()
                .first()
            )
            if row is None or row["status"] == "known":
                return
            value = (
                outcome.draft
                if outcome is not None and outcome.draft is not None
                else (outcome.error if outcome is not None else None)
            )
            known = getattr(value, "model", None) is not None
            received_input = getattr(value, "input_tokens", None) if known else None
            received_output = getattr(value, "output_tokens", None) if known else None
            known = known and all(
                isinstance(token, int) and not isinstance(token, bool) and token >= 0
                for token in (received_input, received_output)
            )
            if known:
                used = received_input + received_output
                if used > row["reserved_tokens"]:
                    # Protocol breach: keep the receipt and freeze all future calls.
                    connection.execute(
                        update(provider_budgets)
                        .where(
                            provider_budgets.c.id == row["budget_id"],
                        )
                        .values(calls_reserved=provider_budgets.c.call_limit)
                    )
                    disposition = "budget_overrun"
                else:
                    connection.execute(
                        update(provider_budgets)
                        .where(
                            provider_budgets.c.id == row["budget_id"],
                        )
                        .values(
                            tokens_reserved=provider_budgets.c.tokens_reserved
                            - (row["reserved_tokens"] - used)
                        )
                    )
            connection.execute(
                update(provider_call_audit)
                .where(
                    provider_call_audit.c.id == row["id"],
                )
                .values(
                    status="known" if known else "unknown",
                    input_tokens=received_input,
                    output_tokens=received_output,
                    disposition=disposition,
                    settled_at=datetime.now(timezone.utc),
                )
            )
