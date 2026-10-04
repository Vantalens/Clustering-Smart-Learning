from __future__ import annotations

import json
from pathlib import Path

import pytest

from apps.api.app.algorithm import (
    FuzzyCMeansConfiguration,
    FuzzyCMeansEngine,
    GMMConfiguration,
    GMMEngine,
    KMeansPoint,
    SpectralConfiguration,
    SpectralEngine,
)


def _assert_golden_value(actual: object, expected: object) -> None:
    if isinstance(expected, dict):
        assert isinstance(actual, dict)
        assert actual.keys() == expected.keys()
        for key, value in expected.items():
            _assert_golden_value(actual[key], value)
    elif isinstance(expected, list):
        assert isinstance(actual, list)
        assert len(actual) == len(expected)
        for actual_item, expected_item in zip(actual, expected, strict=True):
            _assert_golden_value(actual_item, expected_item)
    elif isinstance(expected, float):
        # LAPACK/BLAS may differ in the last bits of spectral eigenvectors.
        assert actual == pytest.approx(expected, rel=1e-12, abs=1e-12)
    else:
        assert actual == expected


def test_python_key_stages_match_shared_golden_fixture() -> None:
    root = Path(__file__).resolve().parents[3]
    fixture_path = root / "packages/contracts/fixtures/key-stage-frames.json"
    expected = json.loads(fixture_path.read_text(encoding="utf-8"))
    points = [
        KMeansPoint("p3", 10, 0),
        KMeansPoint("p1", 0, 0),
        KMeansPoint("p4", 10.1, 0),
        KMeansPoint("p2", 0.1, 0),
    ]
    engines = {
        "gmm": GMMEngine(
            points, GMMConfiguration(k=2, max_iterations=20, regularization=0.001), 7
        ),
        "spectral": SpectralEngine(
            points,
            SpectralConfiguration(k=2, n_neighbors=2, sigma=1, max_iterations=20),
            7,
        ),
        "fuzzy_cmeans": FuzzyCMeansEngine(
            points, FuzzyCMeansConfiguration(k=2, max_iterations=20), 7
        ),
    }
    actual = {
        name: [engine.current_frame(), *engine.run_until_terminal()]
        for name, engine in engines.items()
    }
    _assert_golden_value(actual, expected)
