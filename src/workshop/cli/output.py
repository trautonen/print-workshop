"""The error messages and counts that the commands print."""

from collections.abc import Iterator
from contextlib import contextmanager

import typer

from workshop.error import WorkshopError


@contextmanager
def error_messages() -> Iterator[None]:
    """Shows a WorkshopError as a message and exits with 1."""
    try:
        yield
    except WorkshopError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(1) from error


def count(number: int, noun: str) -> str:
    """The number with the noun, which is plural unless the number is 1."""
    return f"{number} {noun}" if number == 1 else f"{number} {noun}s"
