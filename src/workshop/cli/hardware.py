"""The commands that list and check the hardware catalogue."""

import json
from dataclasses import asdict
from pathlib import Path
from typing import Annotated

import typer

from workshop.cli.output import count, error_messages
from workshop.filament import Filament
from workshop.hardware import join_sizes, load_catalogue, load_fits
from workshop.project import find_repository

hardware_commands = typer.Typer(
    no_args_is_help=True, help="List and check the screws, nuts, washers and fits in hardware/."
)


@hardware_commands.command("list")
@error_messages()
def list_command() -> None:
    """List the sizes of screws, nuts and washers in mm."""
    catalogue = load_catalogue(find_repository(Path.cwd()), Filament.PLA)
    width = max((len(size.type) for size in catalogue.screws.values()), default=0)
    typer.echo("Screws")
    for key, size in catalogue.screws.items():
        line = f"  {size.type:{width}}  {size.diameter:g}  head {size.head_diameter:g} x {size.height:g}"
        if size.pilot_diameter:
            line += f", pilot hole {size.pilot_diameter:g}"
        line += f", {size.dimensions_from}"
        if catalogue.owned_lengths is not None:
            line += f", lengths {join_sizes(catalogue.owned_lengths.get(key, ()))}"
        typer.echo(line)
    typer.echo("Nuts")
    for size in catalogue.nuts.values():
        typer.echo(f"  {size.diameter:g}  {size.across_flats:g} across the flats, {size.thickness:g} thick")
    typer.echo("Washers")
    for size in catalogue.washers.values():
        typer.echo(
            f"  {size.diameter:g}  {size.inner_diameter:g} inside, {size.outer_diameter:g} outside, "
            f"{size.thickness:g} thick"
        )


@hardware_commands.command("fits")
@error_messages()
def fits_command(
    as_json: Annotated[bool, typer.Option("--json", help="Print JSON instead of a table.")] = False,
) -> None:
    """List the kinds of fit, with their clearance per side in mm."""
    fits = load_fits(find_repository(Path.cwd()))
    if as_json:
        typer.echo(json.dumps([asdict(fit) for fit in fits.values()], indent=2))
        return
    width = max(map(len, fits), default=0)
    for fit in fits.values():
        overrides = "".join(f", {filament} {clearance:.2f}" for filament, clearance in fit.filament.items())
        typer.echo(f"{fit.name:{width}}  {fit.clearance_per_side:.2f}{overrides}  {fit.use_for}")
        if fit.not_for:
            typer.echo(f"{'':{width}}        Not for: {fit.not_for}")


@hardware_commands.command("check")
@error_messages()
def check_command() -> None:
    """Check the files in hardware/."""
    catalogue = load_catalogue(find_repository(Path.cwd()), Filament.PLA)
    counts = [
        count(len(catalogue.screws), "screw size"),
        count(len(catalogue.nuts), "nut size"),
        count(len(catalogue.washers), "washer size"),
        count(len(catalogue.fits), "fit"),
    ]
    if catalogue.owned_lengths is not None:
        counts.append(count(sum(map(len, catalogue.owned_lengths.values())), "owned screw length"))
    typer.echo(f"{', '.join(counts)}, no problems")
