"""agindex command-line interface."""

from __future__ import annotations

import sys
from pathlib import Path

import click
import rasterio

from agindex import __version__
from agindex.indices import INDEX_REGISTRY, compute_index, list_indices
from agindex.io import array_stats, read_bands, write_index_geotiff


SENSOR_PRESETS: dict[str, dict[str, int]] = {
    # Defaults follow the per-sensor band ordering documented by each vendor.
    "micasense-rededge": {"blue": 1, "green": 2, "red": 3, "nir": 4, "rededge": 5},
    "dji-p4-multispectral": {"blue": 1, "green": 2, "red": 3, "rededge": 4, "nir": 5},
    "parrot-sequoia": {"green": 1, "red": 2, "rededge": 3, "nir": 4},
    "rgb": {"red": 1, "green": 2, "blue": 3},
}


def _resolve_band_map(
    preset: str | None,
    overrides: dict[str, int | None],
) -> dict[str, int]:
    base = dict(SENSOR_PRESETS[preset]) if preset else {}
    for role, idx in overrides.items():
        if idx is not None:
            base[role] = idx
    return base


@click.group(context_settings={"help_option_names": ["-h", "--help"]})
@click.version_option(__version__, prog_name="agindex")
def main() -> None:
    """Compute vegetation indices from multi-band drone/satellite GeoTIFFs.

    Run `agindex list` to see supported indices and their formulas.
    """


@main.command("list")
def list_cmd() -> None:
    """List supported indices and their formulas."""
    width = max(len(spec.name) for spec in list_indices())
    for spec in list_indices():
        click.echo(f"{spec.name.ljust(width)}  requires={list(spec.requires)}")
        click.echo(f"{' ' * width}  formula: {spec.formula}")
        click.echo(f"{' ' * width}  {spec.description}")
        click.echo()


@main.command("presets")
def presets_cmd() -> None:
    """List known sensor presets (band orderings)."""
    for name, mapping in SENSOR_PRESETS.items():
        click.echo(f"{name}: {mapping}")


@main.command("compute")
@click.argument("input", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option(
    "--index",
    "index_name",
    required=True,
    type=click.Choice(sorted(INDEX_REGISTRY.keys()), case_sensitive=False),
    help="Which vegetation index to compute.",
)
@click.option(
    "-o",
    "--out",
    "out_path",
    required=True,
    type=click.Path(dir_okay=False, path_type=Path),
    help="Output GeoTIFF path.",
)
@click.option(
    "--preset",
    type=click.Choice(sorted(SENSOR_PRESETS.keys())),
    default=None,
    help="Sensor band-ordering preset. Individual --*-band flags override it.",
)
@click.option("--red-band", type=int, default=None, help="1-indexed RED band.")
@click.option("--nir-band", type=int, default=None, help="1-indexed NIR band.")
@click.option("--rededge-band", type=int, default=None, help="1-indexed RED-EDGE band.")
@click.option("--green-band", type=int, default=None, help="1-indexed GREEN band.")
@click.option("--blue-band", type=int, default=None, help="1-indexed BLUE band.")
@click.option(
    "--png",
    "png_path",
    type=click.Path(dir_okay=False, path_type=Path),
    default=None,
    help="Also write a PNG preview with a colormap.",
)
@click.option(
    "--colormap",
    default="RdYlGn",
    show_default=True,
    help="Matplotlib colormap name for the PNG preview.",
)
@click.option(
    "--stats/--no-stats",
    default=True,
    show_default=True,
    help="Print min/max/mean/std of the result.",
)
def compute_cmd(
    input: Path,
    index_name: str,
    out_path: Path,
    preset: str | None,
    red_band: int | None,
    nir_band: int | None,
    rededge_band: int | None,
    green_band: int | None,
    blue_band: int | None,
    png_path: Path | None,
    colormap: str,
    stats: bool,
) -> None:
    """Compute INDEX from INPUT GeoTIFF and write to --out."""
    overrides = {
        "red": red_band,
        "nir": nir_band,
        "rededge": rededge_band,
        "green": green_band,
        "blue": blue_band,
    }
    band_map = _resolve_band_map(preset, overrides)

    spec = INDEX_REGISTRY[index_name.lower()]
    missing_roles = [r for r in spec.requires if r not in band_map]
    if missing_roles:
        raise click.UsageError(
            f"{spec.name} needs band(s) {missing_roles}. "
            "Provide --preset or the matching --*-band options."
        )

    with rasterio.open(input) as src:
        bands = read_bands(src, {r: band_map[r] for r in spec.requires})
        result = compute_index(index_name, bands)
        profile = src.profile

    write_index_geotiff(out_path, result, profile)
    click.echo(f"wrote {out_path}  ({spec.name}, {result.shape[1]}x{result.shape[0]})")

    if stats:
        s = array_stats(result)
        click.echo(
            f"  count={s['count']:>8d}  min={s['min']:+.4f}  "
            f"max={s['max']:+.4f}  mean={s['mean']:+.4f}  std={s['std']:.4f}"
        )

    if png_path is not None:
        from agindex.viz import render_png

        render_png(png_path, result, colormap=colormap, title=f"{spec.name} — {input.name}")
        click.echo(f"wrote {png_path}  (PNG preview, colormap={colormap})")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # surface clean errors instead of a traceback
        click.echo(f"error: {exc}", err=True)
        sys.exit(1)
