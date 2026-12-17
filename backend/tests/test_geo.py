"""Unit tests for blanket_run.geo."""

import pytest

from blanket_run.geo import haversine_km


def test_haversine_zero_distance() -> None:
    assert haversine_km(47.6062, -122.3321, 47.6062, -122.3321) == pytest.approx(0.0)


def test_haversine_symmetry_and_known_distance() -> None:
    # Seattle, WA to Portland, OR is roughly 233 km.
    d1 = haversine_km(47.6062, -122.3321, 45.5152, -122.6784)
    d2 = haversine_km(45.5152, -122.6784, 47.6062, -122.3321)
    assert d1 == pytest.approx(d2)
    assert 230.0 < d1 < 236.0
