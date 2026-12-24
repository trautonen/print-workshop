"""Reads the TOML files of the repository."""

import tomllib
from pathlib import Path

from pydantic import TypeAdapter, ValidationError

from workshop.errors import WorkshopError
from workshop.projects import describe_validation_error


def read_file[T](repository: Path, file: Path, kind: type[T]) -> T:
    """The content of a file as this type. An error names the file and the wrong field."""
    place = file.relative_to(repository)
    try:
        return TypeAdapter(kind).validate_python(tomllib.loads(file.read_text(encoding="utf-8")))
    except ValidationError as error:
        raise WorkshopError("\n".join(f"{place}: {line}" for line in describe_validation_error(error))) from error
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        raise WorkshopError(f"{place}: {error}") from error
