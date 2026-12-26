"""Runs gh, the command-line tool of GitHub, and checks that it is ready to use."""

import re
from pathlib import Path

from workshop.error import FIX_CAUSE_ADVICE, WorkshopError
from workshop.process import command_output, environment_without

# These make gh colour its JSON even when its output is not a terminal.
FORCED_COLOUR_VARIABLES = ("CLICOLOR_FORCE", "GH_FORCE_TTY")


def check_gh(folder: Path, min_version: tuple[int, int, int]) -> None:
    """Stops with a message when gh is not installed, is not logged in, or its version is unreadable or too old."""
    minimum = ".".join(map(str, min_version))
    output = run_gh(folder, "--version", advice=FIX_CAUSE_ADVICE)
    version = re.search(r"\bgh version (\d+)\.(\d+)\.(\d+)", output)
    if version is None:
        raise WorkshopError(f"command gh: its version cannot be read. Install version {minimum} or later")
    if tuple(map(int, version.groups())) < min_version:
        raise WorkshopError(
            f"command gh: version {'.'.join(version.groups())} is too old. Install version {minimum} or later"
        )
    run_gh(folder, "auth", "status", "--active", advice="Log in with gh auth login and run the command again")


def run_gh(folder: Path, *arguments: str, advice: str, standard_input: str | None = None) -> str:
    """Runs gh in the folder, where it finds the remote and its token, and returns its standard output.

    The error for a failure gives the `advice`, followed by what gh wrote to its standard error.
    """
    return command_output(
        folder,
        "gh",
        *arguments,
        advice=advice,
        install_advice="Install the GitHub CLI from cli.github.com",
        environment=environment_without(FORCED_COLOUR_VARIABLES),
        standard_input=standard_input,
    )
