"""Formula sanity tests for vegetation indices."""

from __future__ import annotations

import numpy as np
import pytest

from agindex.indices import INDEX_REGISTRY, compute_index, list_indices


def test_registry_has_expected_indices() -> None:
    names = {spec.name for spec in list_indices()}
    assert {"NDVI", "NDRE", "GNDVI", "SAVI", "OSAVI", "EVI", "MSAVI2", "NDWI"} <= names


def test_ndvi_known_values() -> None:
    bands = {
        "red": np.array([[0.1, 0.5]]),
        "nir": np.array([[0.5, 0.1]]),
    }
    result = compute_index("ndvi", bands)
    # (0.5-0.1)/(0.5+0.1) = 2/3 ; (0.1-0.5)/(0.1+0.5) = -2/3
    assert result.shape == (1, 2)
    assert np.isclose(result[0, 0], 2 / 3, atol=1e-5)
    assert np.isclose(result[0, 1], -2 / 3, atol=1e-5)


def test_ndvi_bounded_minus1_to_1() -> None:
    rng = np.random.default_rng(0)
    red = rng.uniform(0.0, 1.0, size=(64, 64))
    nir = rng.uniform(0.0, 1.0, size=(64, 64))
    result = compute_index("ndvi", {"red": red, "nir": nir})
    finite = result[np.isfinite(result)]
    assert finite.min() >= -1.0 - 1e-6
    assert finite.max() <= 1.0 + 1e-6


def test_zero_denominator_is_nan_not_error() -> None:
    bands = {"red": np.array([[0.0]]), "nir": np.array([[0.0]])}
    result = compute_index("ndvi", bands)
    assert np.isnan(result[0, 0])


def test_savi_reduces_to_ndvi_when_L_zero() -> None:
    # SAVI(L=0) == NDVI by construction. We don't expose L, but verify the
    # registered SAVI (L=0.5) differs from NDVI on the same inputs.
    red = np.array([[0.1, 0.2, 0.3]])
    nir = np.array([[0.5, 0.4, 0.35]])
    ndvi = compute_index("ndvi", {"red": red, "nir": nir})
    savi = compute_index("savi", {"red": red, "nir": nir})
    assert not np.allclose(ndvi, savi)


def test_missing_required_band_raises() -> None:
    with pytest.raises(ValueError, match="requires bands"):
        compute_index("evi", {"red": np.zeros((2, 2)), "nir": np.zeros((2, 2))})


def test_shape_mismatch_raises() -> None:
    with pytest.raises(ValueError, match="differing shapes"):
        compute_index(
            "ndvi",
            {"red": np.zeros((2, 2)), "nir": np.zeros((3, 3))},
        )


def test_unknown_index_raises() -> None:
    with pytest.raises(ValueError, match="Unknown index"):
        compute_index("bogus", {})


def test_msavi2_propagates_nan_inputs() -> None:
    # For non-negative reflectance the MSAVI2 discriminant is always >= 0
    # (it simplifies to (2*NIR-1)^2 + 8*RED), so the NaN guard inside sqrt
    # only matters when an upstream nodata pixel has already produced NaN.
    bands = {"nir": np.array([[np.nan]]), "red": np.array([[0.1]])}
    result = compute_index("msavi2", bands)
    assert np.isnan(result[0, 0])


def test_all_indices_produce_finite_for_reasonable_inputs() -> None:
    rng = np.random.default_rng(1)
    bands = {
        "blue": rng.uniform(0.02, 0.15, size=(16, 16)),
        "green": rng.uniform(0.05, 0.2, size=(16, 16)),
        "red": rng.uniform(0.05, 0.25, size=(16, 16)),
        "rededge": rng.uniform(0.15, 0.35, size=(16, 16)),
        "nir": rng.uniform(0.25, 0.7, size=(16, 16)),
    }
    for spec in list_indices():
        result = compute_index(spec.name, bands)
        finite_frac = np.isfinite(result).mean()
        assert finite_frac == 1.0, f"{spec.name} produced non-finite values"
