from __future__ import annotations

import math
from dataclasses import dataclass
from uuid import UUID

RULES_VERSION = "mastery-v1"
_DEMONSTRATION = frozenset(("explanation", "practice", "transfer"))


@dataclass(frozen=True, slots=True)
class EvidenceSignal:
    id: UUID
    source_id: UUID
    category: str
    score: float
    assisted: bool


@dataclass(frozen=True, slots=True)
class ProjectedMastery:
    lower: float
    upper: float
    evidence_ids: tuple[UUID, ...]


def project_mastery(signals: list[EvidenceSignal]) -> ProjectedMastery | None:
    """Project only corroborated, server-verified evidence into a bounded interval."""
    if any(not math.isfinite(signal.score) or not 0 <= signal.score <= 1 for signal in signals):
        raise ValueError("Evidence scores must be finite values from 0 to 1")
    categories = {signal.category for signal in signals}
    if (
        len({signal.source_id for signal in signals}) < 2
        or len(categories) < 2
        or not categories.intersection(_DEMONSTRATION)
        or not any(not signal.assisted for signal in signals)
    ):
        return None

    category_means: dict[str, float] = {}
    for category in sorted(categories):
        subset = [signal for signal in signals if signal.category == category]
        denominator = sum(0.5 if signal.assisted else 1.0 for signal in subset)
        category_means[category] = sum(
            signal.score * (0.5 if signal.assisted else 1.0) for signal in subset
        ) / denominator
    denominator = sum(2 if category == "transfer" else 1 for category in category_means)
    mean = sum(
        value * (2 if category == "transfer" else 1)
        for category, value in category_means.items()
    ) / denominator
    half_width = 0.1 if len(categories) >= 3 else 0.2
    lower = max(0.0, round(mean - half_width, 3))
    upper = min(1.0, round(mean + half_width, 3))
    if any(signal.assisted for signal in signals) and not any(
        signal.category == "transfer" and not signal.assisted for signal in signals
    ):
        upper = min(upper, 0.75)
    lower = min(lower, upper)
    return ProjectedMastery(lower, upper, tuple(signal.id for signal in signals))
