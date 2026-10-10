"""Score supplied labeled runs, not simulated claims of human learning effectiveness."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

CONDITIONS = ("dialogue", "dialogue_state", "dialogue_state_behavior")
LABELS = tuple(f"MC-{number:02d}" for number in range(1, 13))


def evaluate(data: dict, *, allow_synthetic: bool = False):
    review = data["review"]
    synthetic = review["status"] == "synthetic"
    if synthetic and not allow_synthetic:
        raise ValueError("Synthetic evaluations require explicit opt-in")
    if not synthetic and (
        review["status"] != "approved"
        or not review.get("reviewer")
        or not review.get("reviewedAt")
        or not review.get("rubricVersion")
    ):
        raise ValueError("Teacher-frozen labels and rubric metadata are required")
    rows = data["rows"]
    if not rows:
        raise ValueError("No measured predictions were supplied")
    train = [row for row in rows if row["split"] == "train"]
    test = [row for row in rows if row["split"] == "test"]
    for field in ("participantId", "templateId"):
        if {row[field] for row in train} & {row[field] for row in test}:
            raise ValueError(f"Train/test leakage by {field}")
    keyed = {}
    for row in rows:
        if any(
            not isinstance(row[field], str) or not row[field].strip()
            for field in ("sampleId", "participantId", "templateId")
        ):
            raise ValueError("Opaque sample, participant and template IDs are required")
        if not isinstance(row["evidenceSufficient"], bool) or any(
            not isinstance(row[field], list)
            or any(not isinstance(value, str) or not value for value in row[field])
            for field in ("citationIds", "validEvidenceIds")
        ):
            raise ValueError("Measured evidence fields must be typed booleans and ID lists")
        if row["condition"] not in CONDITIONS or row["split"] not in ("train", "test"):
            raise ValueError("Unknown evaluation condition or split")
        if row["label"] not in (*LABELS, None) or row["prediction"] not in (*LABELS, None):
            raise ValueError("Unknown misconception label")
        key = (row["sampleId"], row["condition"])
        if key in keyed:
            raise ValueError("Duplicate sample-condition pair")
        keyed[key] = row
    sample_ids = {row["sampleId"] for row in test}
    for sample_id in sample_ids:
        same = [keyed.get((sample_id, condition)) for condition in CONDITIONS]
        if any(row is None for row in same) or any(
            (row["label"], row["participantId"], row["templateId"], row["split"])
            != (same[0]["label"], same[0]["participantId"], same[0]["templateId"], "test")
            for row in same
        ):
            raise ValueError("Ablation conditions must use the same held-out labeled samples")
    if not sample_ids:
        raise ValueError("Held-out test samples are required")
    reports = {}
    for condition in CONDITIONS:
        subset = [row for row in test if row["condition"] == condition]
        per_class = {}
        for label in LABELS:
            tp = sum(row["label"] == label and row["prediction"] == label for row in subset)
            fp = sum(row["label"] != label and row["prediction"] == label for row in subset)
            fn = sum(row["label"] == label and row["prediction"] != label for row in subset)
            per_class[label] = {
                "tp": tp,
                "fp": fp,
                "fn": fn,
                "f1": 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else 0,
            }
        negatives = [row for row in subset if row["label"] is None]
        citations = [
            (citation, set(row["validEvidenceIds"]))
            for row in subset
            for citation in row["citationIds"]
        ]
        insufficient = [row for row in subset if row["evidenceSufficient"] is False]
        reports[condition] = {
            "samples": len(subset),
            "perClass": per_class,
            "macroF1": sum(value["f1"] for value in per_class.values()) / len(LABELS),
            "supportedCategories": sum(
                any(row["label"] == label for row in subset) for label in LABELS
            ),
            "falsePositiveRate": sum(row["prediction"] is not None for row in negatives)
            / len(negatives)
            if negatives
            else None,
            "citationAccuracy": sum(citation in valid for citation, valid in citations)
            / len(citations)
            if citations
            else None,
            "insufficientEvidenceRefusalRate": sum(
                row["prediction"] is None for row in insufficient
            )
            / len(insufficient)
            if insufficient
            else None,
            "failures": [row["sampleId"] for row in subset if row["label"] != row["prediction"]],
        }
    return {
        "schemaVersion": "innovation-evaluation-v1",
        "evidenceKind": "synthetic" if synthetic else "teacher-labeled-offline",
        "conditions": reports,
        "learningEffectEstablished": False,
        "inputDigest": hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest(),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("input", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--allow-synthetic", action="store_true")
    args = parser.parse_args()
    result = evaluate(
        json.loads(args.input.read_text(encoding="utf-8")), allow_synthetic=args.allow_synthetic
    )
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
