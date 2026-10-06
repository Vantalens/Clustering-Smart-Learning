from __future__ import annotations

import hashlib
import math
from collections import Counter
from copy import deepcopy
from dataclasses import replace

import numpy as np
import pytest

from apps.api.app.algorithm import DBSCANConfiguration
from apps.api.app.algorithm import spectral as spectral_module
from apps.api.app.contrast import verify as verifier
from apps.api.app.contrast.cases import CASES
from apps.api.app.contrast.verify import CaseVerificationError, verify_case, verify_catalog


def test_all_twenty_four_draft_cases_recompute_and_replay_deterministically() -> None:
    first = verify_catalog()
    second = verify_catalog()
    assert first == second
    assert len(first) == 24
    assert Counter(case.misconception_id for case in first) == {
        f"MC-{number:02d}": 2 for number in range(1, 13)
    }
    assert {case.content_status for case in first} == {"pending_review"}
    assert {case.checker_version for case in first} == {"contrast-check-v2"}
    assert all(case.left_frame_digests and case.right_frame_digests for case in first)
    assert all(case.control_variables and case.changed_variable not in case.control_variables
               for case in first)
    assert all(len(digest) == 64 for case in first for digest in (
        case.left_configuration_digest, case.right_configuration_digest,
        *case.left_frame_digests, *case.right_frame_digests,
    ))
    assert {arm.algorithm for case in CASES for arm in (case.left, case.right)} == {
        "kmeans", "dbscan", "agglomerative", "gmm", "spectral", "fuzzy_cmeans",
    }


def test_reference_facts_and_cross_algorithm_metric_boundaries() -> None:
    verified = {case.case_id: case for case in verify_catalog()}
    assert verified["MC-01-A"].evidence == {"lowerSse": 1.0, "higherSse": 16.0}
    assert verified["MC-02-A"].evidence["rightPairAgreement"] == 1.0
    assert verified["MC-02-A"].evidence["leftPairAgreement"] < 0.5
    assert verified["MC-06-A"].evidence == {"mergeDistance": 2.0, "kmeansSse": 4.0}
    assert verified["MC-10-A"].evidence == {
        "leftPairAgreement": 1.0, "rightPairAgreement": 1.0,
    }
    assert verified["MC-12-B"].evidence["dbscanNoiseCount"] == 1
    assert verified["MC-12-B"].evidence["dbscanClusterCount"] == 2


def test_case_control_rejects_extra_parameter_and_changed_dataset() -> None:
    case = next(case for case in CASES if case.case_id == "MC-03-A")
    altered = replace(case, right=replace(
        case.right, configuration=DBSCANConfiguration(eps=0.21, min_samples=4)
    ))
    with pytest.raises(CaseVerificationError, match="并非只改变"):
        verify_case(altered)

    cross_algorithm = next(case for case in CASES if case.case_id == "MC-02-A")
    altered = replace(cross_algorithm, right=replace(
        cross_algorithm.right, points=cross_algorithm.right.points[:-1]
    ))
    with pytest.raises(CaseVerificationError, match="数据不同"):
        verify_case(altered)

    altered = replace(
        cross_algorithm, reference_groups=cross_algorithm.reference_groups[:-1]
    )
    with pytest.raises(CaseVerificationError, match="外部分组真值不完整"):
        verify_case(altered)


def test_program_check_rejects_tampered_algorithm_metric(monkeypatch) -> None:
    case = next(case for case in CASES if case.case_id == "MC-06-A")
    original = verifier._run

    def wrong_metric(arm):
        frames = original(arm)
        if arm.algorithm == "kmeans":
            frames[-1]["sse"] += 1
        return frames

    monkeypatch.setattr(verifier, "_run", wrong_metric)
    with pytest.raises(CaseVerificationError, match="SSE 重算失败"):
        verify_case(case)


def test_input_order_does_not_change_dataset_version_or_frame_evidence() -> None:
    case = next(case for case in CASES if case.case_id == "MC-09-A")
    reordered = replace(case, left=replace(case.left, points=tuple(reversed(case.left.points))))
    assert verify_case(reordered) == verify_case(case)


def test_spectral_eigenspace_rotation_preserves_case_evidence(monkeypatch) -> None:
    cases = [case for case in CASES if case.misconception_id in {"MC-09", "MC-10"}]
    baseline = {case.case_id: verify_case(case) for case in cases}
    original_eigh = np.linalg.eigh
    angle = 0.37
    rotation = np.array([
        [math.cos(angle), -math.sin(angle)],
        [math.sin(angle), math.cos(angle)],
    ])

    def rotated_eigh(matrix):
        eigenvalues, eigenvectors = original_eigh(matrix)
        if (len(eigenvalues) >= 3
                and abs(eigenvalues[0] - eigenvalues[1]) < 1e-10
                and abs(eigenvalues[1] - eigenvalues[2]) > 1e-8):
            eigenvectors = eigenvectors.copy()
            eigenvectors[:, :2] = eigenvectors[:, :2] @ rotation
            eigenvalues = eigenvalues.copy()
            eigenvalues[:2] += 1e-13
        return eigenvalues, eigenvectors

    monkeypatch.setattr(spectral_module.np.linalg, "eigh", rotated_eigh)
    assert {case.case_id: verify_case(case) for case in cases} == baseline


def test_spectral_case_digests_match_cross_platform_golden_values() -> None:
    # Locked NumPy on Windows and Linux must agree on the semantic frame evidence.
    expected = {
        "MC-09-A:left": "c602d9924f1ab0f6a869962b5a8139cad723f6519c9b59713dc877f84264c604",
        "MC-09-A:right": "591472d68fdc2f2e04d671b08a1c4eb8454f765fbc25649c785fe3afe4113cf2",
        "MC-09-B:left": "3b12cae575a931c54e974be4ed49882b540441f68f9f3597c1e62766ded19c3d",
        "MC-09-B:right": "d5ef565b107114fcc927352e93fb3e12726cc3841586b0e3dc3522cb2cf5ecd9",
        "MC-10-A:right": "6f7b42b74982bf336d0281c054187c6b1ef9bc54a6091a89891472ea988ba4a4",
        "MC-10-B:right": "c9a616550737194c1794b3534882ecc68e548a5283c1a067cc704ebf2c953a16",
    }
    actual = {}
    for case in CASES:
        if case.misconception_id not in {"MC-09", "MC-10"}:
            continue
        verified = verify_case(case)
        for side in ("left", "right"):
            if getattr(case, side).algorithm != "spectral":
                continue
            digests = getattr(verified, f"{side}_frame_digests")
            actual[f"{case.case_id}:{side}"] = hashlib.sha256(
                "".join(digests).encode("ascii")
            ).hexdigest()
    assert actual == expected


def test_spectral_digest_ignores_cluster_names_but_detects_changed_evidence() -> None:
    case = next(case for case in CASES if case.case_id == "MC-09-A")
    frames = verifier._run(case.left)
    complete = deepcopy(frames[-1])
    original = verifier._frame_digest(complete, "spectral")
    for row in complete["labels"]:
        row["clusterId"] = {"s1": "s2", "s2": "s1"}[row["clusterId"]]
    assert verifier._frame_digest(complete, "spectral") == original

    complete["labels"][0]["clusterId"] = "s3"
    assert verifier._frame_digest(complete, "spectral") != original

    graph = deepcopy(frames[1])
    original_graph = verifier._frame_digest(graph, "spectral")
    graph["edges"][0]["weight"] += 0.01
    assert verifier._frame_digest(graph, "spectral") != original_graph
    graph["unexpectedField"] = 1
    with pytest.raises(CaseVerificationError, match="字段不符合摘要契约"):
        verifier._frame_digest(graph, "spectral")

    embedding = deepcopy(frames[3])
    original_embedding = verifier._frame_digest(embedding, "spectral")
    embedding["vectors"][0]["values"][0] += 0.05
    assert verifier._frame_digest(embedding, "spectral") != original_embedding
