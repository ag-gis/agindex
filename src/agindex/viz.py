"""PNG visualization of an index raster.

matplotlib is an optional dependency; the import is deferred so the core CLI
still works (without --png) when matplotlib isn't installed.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np


def render_png(
    path: Path,
    data: np.ndarray,
    *,
    colormap: str = "RdYlGn",
    vmin: float | None = None,
    vmax: float | None = None,
    title: str | None = None,
) -> None:
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError as e:
        raise RuntimeError(
            "matplotlib is required for --png output. Install with: pip install agindex[viz]"
        ) from e

    finite = data[np.isfinite(data)]
    if vmin is None:
        vmin = float(np.nanpercentile(finite, 2)) if finite.size else -1.0
    if vmax is None:
        vmax = float(np.nanpercentile(finite, 98)) if finite.size else 1.0

    fig, ax = plt.subplots(figsize=(8, 8 * data.shape[0] / max(data.shape[1], 1)))
    im = ax.imshow(data, cmap=colormap, vmin=vmin, vmax=vmax, interpolation="nearest")
    ax.set_axis_off()
    if title:
        ax.set_title(title, fontsize=11)
    cbar = fig.colorbar(im, ax=ax, fraction=0.04, pad=0.02)
    cbar.ax.tick_params(labelsize=8)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150, bbox_inches="tight", pad_inches=0.1)
    plt.close(fig)
