"""Generate a tiny synthetic 5-band multispectral GeoTIFF for demo purposes.

Band ordering follows the Micasense RedEdge convention:
    1=BLUE, 2=GREEN, 3=RED, 4=NIR, 5=REDEDGE.
Values are in 0..1 reflectance and chosen so the resulting NDVI/NDRE images
show three visually distinct zones: vigorous crop, stressed crop, bare soil.

Run with:
    python samples/generate.py

This script is committed so users can regenerate the sample from source, but
the resulting GeoTIFF is also committed for zero-setup demos.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_origin


HEIGHT = 128
WIDTH = 192
OUT_PATH = Path(__file__).parent / "field_5band.tif"


def build_zones(h: int, w: int) -> np.ndarray:
    """Three vertical zones: vigorous (left), stressed (mid), bare soil (right)."""
    zones = np.zeros((h, w), dtype=np.uint8)
    zones[:, : w // 3] = 0  # vigorous
    zones[:, w // 3 : 2 * w // 3] = 1  # stressed
    zones[:, 2 * w // 3 :] = 2  # bare
    return zones


def synthesize(seed: int = 42) -> np.ndarray:
    rng = np.random.default_rng(seed)
    zones = build_zones(HEIGHT, WIDTH)

    # Per-zone mean reflectance per band (B, G, R, NIR, RE).
    # Vigorous canopy: low R, high NIR, mid RE.
    # Stressed canopy: mid R, mid NIR (compressed NDVI).
    # Bare soil:       brown reflectance — R ~ NIR, no chlorophyll dip.
    means = np.array(
        [
            [0.04, 0.08, 0.05, 0.55, 0.20],  # vigorous
            [0.06, 0.10, 0.12, 0.30, 0.22],  # stressed
            [0.15, 0.18, 0.25, 0.32, 0.28],  # bare
        ],
        dtype=np.float32,
    )
    noise = rng.normal(loc=0.0, scale=0.012, size=(5, HEIGHT, WIDTH)).astype(np.float32)

    bands = np.empty((5, HEIGHT, WIDTH), dtype=np.float32)
    for b in range(5):
        bands[b] = means[zones, b] + noise[b]

    # Add a gentle horizontal gradient to NIR so each zone isn't perfectly flat.
    nir_band_idx = 3  # 0-based: band 4 in 1-indexed GeoTIFF
    gradient = np.linspace(-0.03, 0.03, WIDTH, dtype=np.float32)[None, :]
    bands[nir_band_idx] += gradient

    return np.clip(bands, 0.0, 1.0)


def write_geotiff(path: Path, data: np.ndarray) -> None:
    # 1 m pixels, arbitrary origin in UTM 32N (EPSG:32632) — purely synthetic.
    transform = from_origin(west=500000.0, north=5800000.0, xsize=1.0, ysize=1.0)
    profile = {
        "driver": "GTiff",
        "height": data.shape[1],
        "width": data.shape[2],
        "count": data.shape[0],
        "dtype": "float32",
        "crs": "EPSG:32632",
        "transform": transform,
        "compress": "deflate",
        "predictor": 3,
        "tiled": True,
        "blockxsize": 128,
        "blockysize": 128,
        "nodata": -9999.0,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(data)
        dst.set_band_description(1, "BLUE")
        dst.set_band_description(2, "GREEN")
        dst.set_band_description(3, "RED")
        dst.set_band_description(4, "NIR")
        dst.set_band_description(5, "REDEDGE")


def main() -> None:
    data = synthesize()
    write_geotiff(OUT_PATH, data)
    print(f"wrote {OUT_PATH}  shape={data.shape}  size~{OUT_PATH.stat().st_size} bytes")


if __name__ == "__main__":
    main()
