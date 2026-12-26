"""Starts external programs and reports a missing or failed one."""

import os
import subprocess
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from itertools import takewhile
from pathlib import Path

from workshop.error import WorkshopError


@dataclass(frozen=True)
class FinishedCommand:
    """A program that has run to its end."""

    exit_code: int
    standard_output: str
    standard_error: str


def command_output(
    folder: Path,
    *command: str,
    advice: str,
    install_advice: str,
    environment: Mapping[str, str] | None = None,
    standard_input: str | None = None,
) -> str:
    """Runs the program and returns its standard output unchanged.

    An exit code other than 0 raises an error that gives the `advice` and then what the program wrote to standard error.
    """
    finished = run_command(
        folder, *command, install_advice=install_advice, environment=environment, standard_input=standard_input
    )
    if finished.exit_code:
        name = " ".join(takewhile(lambda word: not word.startswith("-"), command))
        raise WorkshopError(f"command {name}: it failed. {advice}:\n{finished.standard_error.strip()}")
    return finished.standard_output


def run_command(
    folder: Path,
    *command: str,
    install_advice: str,
    environment: Mapping[str, str] | None = None,
    standard_input: str | None = None,
) -> FinishedCommand:
    """Runs the program in the folder and returns how it finished, whatever its exit code.

    The `command` is the program followed by its arguments. Without an `environment`, the program gets the current one.
    A byte of the standard output that is not UTF-8 becomes a surrogate, so that a file name still names the same file.
    In the standard error, such a byte becomes an escape, so that the text can always be shown.
    A folder or a program that the operating system refuses to start the command with raises a WorkshopError.
    """
    # Text mode would turn carriage returns into line feeds, which changes file names that git lists.
    try:
        process = subprocess.run(
            command,
            cwd=folder,
            env=environment,
            input=None if standard_input is None else standard_input.encode(),
            capture_output=True,
            check=False,
        )
    except OSError as error:
        # The file name of the error is the folder or the program that caused it. Other errors have neither.
        if error.filename == folder:
            raise WorkshopError(
                f"folder {folder}: {str(error.strerror).lower()}. Give a folder that exists and that you may open"
            ) from error
        if error.filename == command[0]:
            raise WorkshopError(f"command {command[0]}: it cannot be started. {install_advice}") from error
        raise
    return FinishedCommand(
        process.returncode,
        process.stdout.decode(errors="surrogateescape"),
        process.stderr.decode(errors="backslashreplace"),
    )


def environment_without(names: Collection[str]) -> dict[str, str]:
    """The current environment without the variables with these names."""
    return {key: value for key, value in os.environ.items() if key not in names}
