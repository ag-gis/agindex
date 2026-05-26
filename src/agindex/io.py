"""Raster I/O helpers wrapping rasterio."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import rasterio
from rasterio.io import DatasetReader


def read_bands(src: DatasetReader, band_map: dict[str, int]) -> dict[str, np.ndarray]:
    """Read the requested 1-indexed bands from `src` as float64, masking nodata to NaN."""
    out: dict[str, np.ndarray] = {}
    nbands = src.count
    nodata = src.nodata
    for role, idx in band_map.items():
        if idx is None:
            continue
        if idx < 1 or idx > nbands:
            raise ValueError(
                f"Band {idx} for role {role!r} is out of range (raster has {nbands} bands)."
            )
        arr = src.read(idx).astype(np.float64)
        if nodata is not None:
            arr = np.where(arr == nodata, np.nan, arr)
        out[role] = arr
    return out


def write_index_geotiff(
    path: Path,
    data: np.ndarray,
    profile: dict,
    nodata: float = -9999.0,
) -> None:
    """Write a single-band float32 GeoTIFF preserving CRS/transform from `profile`.

    NaNs in `data` are written as `nodata`. Compression and predictor are set for
    efficient storage of continuous float rasters.
    """
    if data.ndim != 2:
        raise ValueError(f"Expected 2-D array, got shape {data.shape}")
    out = np.where(np.isfinite(data), data, nodata).astype(np.float32)
    out_profile = dict(profile)
    out_profile.update(
        dtype="float32",
        count=1,
        nodata=nodata,
        compress="deflate",
        predictor=3,
        tiled=True,
        blockxsize=256,
        blockysize=256,
    )
    out_profile.pop("photometric", None)
    path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(path, "w", **out_profile) as dst:
        dst.write(out, 1)


def array_stats(arr: np.ndarray) -> dict[str, float]:
    """Min/max/mean/std over finite values; returns NaNs if the array is empty."""
    finite = arr[np.isfinite(arr)]
    if finite.size == 0:
        nan = float("nan")
        return {"count": 0, "min": nan, "max": nan, "mean": nan, "std": nan}
    return {
        "count": int(finite.size),
        "min": float(finite.min()),
        "max": float(finite.max()),
        "mean": float(finite.mean()),
        "std": float(finite.std()),
    }
