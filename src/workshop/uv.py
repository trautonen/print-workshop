"""Runs uv in another checkout of the repository."""

from pathlib import Path

from workshop.process import FinishedCommand, environment_without, run_command

# These name a Python environment. uv in another checkout must use its own.
PYTHON_ENVIRONMENT_VARIABLES = ("VIRTUAL_ENV", "UV_PROJECT_ENVIRONMENT")


def run_uv(checkout_folder: Path, *arguments: str) -> FinishedCommand:
    """Runs uv in `checkout_folder` and returns how it finished, whatever its exit code.

    The process gets the current environment without PYTHON_ENVIRONMENT_VARIABLES.
    """
    environment = environment_without(PYTHON_ENVIRONMENT_VARIABLES)
    return run_command(
        checkout_folder, "uv", *arguments, install_advice="Install it from docs.astral.sh/uv", environment=environment
    )
