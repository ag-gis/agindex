"""Vegetation index formulas.

All formulas operate on float arrays already scaled to reflectance (0..1 or
arbitrary linear). Division is done with `np.errstate(invalid='ignore',
divide='ignore')` and the result is masked where the denominator is zero or
inputs are NaN.

References (formulas only; no external links shipped in code):
- NDVI:   Rouse et al., 1974
- NDRE:   Barnes et al., 2000
- GNDVI:  Gitelson et al., 1996
- SAVI:   Huete, 1988 (L = 0.5)
- OSAVI:  Rondeaux et al., 1996 (L = 0.16)
- EVI:    Huete et al., 2002 (G=2.5, C1=6, C2=7.5, L=1)
- MSAVI2: Qi et al., 1994
- NDWI:   Gao, 1996 (NIR-SWIR variant) — here implemented as McFeeters NDWI
          using GREEN and NIR, which is the common drone-band form.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import numpy as np

ArrayF = np.ndarray


@dataclass(frozen=True)
class IndexSpec:
    name: str
    requires: tuple[str, ...]
    formula: str
    description: str
    compute: Callable[..., ArrayF]


def _safe_divide(num: ArrayF, den: ArrayF) -> ArrayF:
    with np.errstate(divide="ignore", invalid="ignore"):
        out = np.true_divide(num, den)
    out = np.where(np.isfinite(out), out, np.nan)
    return out


def ndvi(nir: ArrayF, red: ArrayF) -> ArrayF:
    return _safe_divide(nir - red, nir + red)


def ndre(nir: ArrayF, rededge: ArrayF) -> ArrayF:
    return _safe_divide(nir - rededge, nir + rededge)


def gndvi(nir: ArrayF, green: ArrayF) -> ArrayF:
    return _safe_divide(nir - green, nir + green)


def savi(nir: ArrayF, red: ArrayF, L: float = 0.5) -> ArrayF:
    return _safe_divide((nir - red) * (1.0 + L), nir + red + L)


def osavi(nir: ArrayF, red: ArrayF) -> ArrayF:
    return savi(nir, red, L=0.16)


def evi(nir: ArrayF, red: ArrayF, blue: ArrayF) -> ArrayF:
    return _safe_divide(2.5 * (nir - red), nir + 6.0 * red - 7.5 * blue + 1.0)


def msavi2(nir: ArrayF, red: ArrayF) -> ArrayF:
    term = 2.0 * nir + 1.0
    inside = term * term - 8.0 * (nir - red)
    inside = np.where(inside < 0, np.nan, inside)
    return 0.5 * (term - np.sqrt(inside))


def ndwi_mcfeeters(green: ArrayF, nir: ArrayF) -> ArrayF:
    return _safe_divide(green - nir, green + nir)


INDEX_REGISTRY: dict[str, IndexSpec] = {
    "ndvi": IndexSpec(
        name="NDVI",
        requires=("nir", "red"),
        formula="(NIR - RED) / (NIR + RED)",
        description="Normalized Difference Vegetation Index — general vigor.",
        compute=lambda bands: ndvi(bands["nir"], bands["red"]),
    ),
    "ndre": IndexSpec(
        name="NDRE",
        requires=("nir", "rededge"),
        formula="(NIR - REDEDGE) / (NIR + REDEDGE)",
        description="Red-edge NDVI — sensitive to canopy nitrogen / mid-late season.",
        compute=lambda bands: ndre(bands["nir"], bands["rededge"]),
    ),
    "gndvi": IndexSpec(
        name="GNDVI",
        requires=("nir", "green"),
        formula="(NIR - GREEN) / (NIR + GREEN)",
        description="Green NDVI — chlorophyll-sensitive, holds up at higher LAI than NDVI.",
        compute=lambda bands: gndvi(bands["nir"], bands["green"]),
    ),
    "savi": IndexSpec(
        name="SAVI",
        requires=("nir", "red"),
        formula="(1 + L) * (NIR - RED) / (NIR + RED + L),  L = 0.5",
        description="Soil-Adjusted Vegetation Index — reduces bare-soil bias at low LAI.",
        compute=lambda bands: savi(bands["nir"], bands["red"], L=0.5),
    ),
    "osavi": IndexSpec(
        name="OSAVI",
        requires=("nir", "red"),
        formula="(1 + 0.16) * (NIR - RED) / (NIR + RED + 0.16)",
        description="Optimized SAVI — performs well across a range of canopy covers.",
        compute=lambda bands: osavi(bands["nir"], bands["red"]),
    ),
    "evi": IndexSpec(
        name="EVI",
        requires=("nir", "red", "blue"),
        formula="2.5 * (NIR - RED) / (NIR + 6*RED - 7.5*BLUE + 1)",
        description="Enhanced Vegetation Index — resistant to atmospheric and soil effects.",
        compute=lambda bands: evi(bands["nir"], bands["red"], bands["blue"]),
    ),
    "msavi2": IndexSpec(
        name="MSAVI2",
        requires=("nir", "red"),
        formula="0.5 * (2*NIR + 1 - sqrt((2*NIR + 1)^2 - 8*(NIR - RED)))",
        description="Modified SAVI 2 — self-adjusting soil correction, no L parameter.",
        compute=lambda bands: msavi2(bands["nir"], bands["red"]),
    ),
    "ndwi": IndexSpec(
        name="NDWI",
        requires=("green", "nir"),
        formula="(GREEN - NIR) / (GREEN + NIR)",
        description="McFeeters NDWI — surface-water delineation (drone GREEN/NIR form).",
        compute=lambda bands: ndwi_mcfeeters(bands["green"], bands["nir"]),
    ),
}


def list_indices() -> list[IndexSpec]:
    """Return every supported index spec."""
    return list(INDEX_REGISTRY.values())


def compute_index(name: str, bands: dict[str, ArrayF]) -> ArrayF:
    """Compute an index by short name (case-insensitive).

    `bands` maps band roles ('red','nir','rededge','green','blue') to float
    arrays of identical shape. Missing required bands raise ValueError so the
    CLI can map to a clean exit.
    """
    key = name.lower()
    if key not in INDEX_REGISTRY:
        raise ValueError(f"Unknown index: {name!r}. Known: {sorted(INDEX_REGISTRY)}")
    spec = INDEX_REGISTRY[key]
    missing = [b for b in spec.requires if b not in bands or bands[b] is None]
    if missing:
        raise ValueError(
            f"Index {spec.name} requires bands {list(spec.requires)}; missing: {missing}"
        )
    arrs = {b: np.asarray(bands[b], dtype=np.float64) for b in spec.requires}
    shapes = {a.shape for a in arrs.values()}
    if len(shapes) > 1:
        raise ValueError(f"Input bands have differing shapes: {shapes}")
    return spec.compute(arrs).astype(np.float32, copy=False)
