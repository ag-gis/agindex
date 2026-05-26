"""End-to-end CLI tests: compute on the bundled sample raster."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import rasterio
from click.testing import CliRunner

from agindex.cli import main


SAMPLE = Path(__file__).parent.parent / "samples" / "field_5band.tif"


def test_list_command() -> None:
    runner = CliRunner()
    res = runner.invoke(main, ["list"])
    assert res.exit_code == 0, res.output
    assert "NDVI" in res.output
    assert "MSAVI2" in res.output


def test_presets_command() -> None:
    runner = CliRunner()
    res = runner.invoke(main, ["presets"])
    assert res.exit_code == 0, res.output
    assert "micasense-rededge" in res.output


def test_ndvi_on_sample(tmp_path: Path) -> None:
    assert SAMPLE.exists(), "sample tif missing — run samples/generate.py"
    out = tmp_path / "ndvi.tif"
    runner = CliRunner()
    res = runner.invoke(
        main,
        [
            "compute",
            str(SAMPLE),
            "--index",
            "ndvi",
            "--preset",
            "micasense-rededge",
            "-o",
            str(out),
        ],
    )
    assert res.exit_code == 0, res.output
    assert out.exists()

    with rasterio.open(out) as ds:
        assert ds.count == 1
        assert ds.dtypes[0] == "float32"
        data = ds.read(1)
        # The synthetic sample has three zones; NDVI mean should sit comfortably
        # in the positive vegetation range for a meaningful chunk of pixels.
        finite = data[np.isfinite(data) & (data != ds.nodata)]
        assert finite.size > 0
        assert finite.max() > 0.5  # vigorous zone
        assert finite.min() < 0.2  # bare-soil zone


def test_missing_band_for_evi_errors(tmp_path: Path) -> None:
    # EVI needs blue; the rgb preset has blue but not nir.
    out = tmp_path / "evi.tif"
    runner = CliRunner()
    res = runner.invoke(
        main,
        [
            "compute",
            str(SAMPLE),
            "--index",
            "evi",
            "--preset",
            "rgb",
            "-o",
            str(out),
        ],
    )
    assert res.exit_code != 0
    assert "needs band" in res.output or "needs band" in (res.stderr or "")
