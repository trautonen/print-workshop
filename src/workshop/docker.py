"""Runs docker, the command-line tool of Docker, and checks that it is ready to use."""

from pathlib import Path

from workshop.process import checked_output, run_command


def check_docker(folder: Path) -> None:
    """Stops with a message when Docker is not installed or its daemon does not answer."""
    run_docker(
        folder,
        "version",
        "--format",
        "{{.Server.Version}}",
        advice="Start Docker Desktop or the Docker service and run the command again",
    )


def run_docker(folder: Path, *arguments: str, advice: str, own_process_group: bool = False) -> str:
    """Runs docker in the folder and returns its standard output.

    The error for a failure gives the `advice`, followed by what docker wrote to its standard error.
    With `own_process_group`, docker does not get the Ctrl-C of the terminal.
    """
    command = ("docker", *arguments)
    finished = run_command(
        folder,
        *command,
        install_advice="Install Docker Desktop on macOS or Docker Engine on Linux",
        own_process_group=own_process_group,
    )
    return checked_output(finished, command, advice=advice)


def create_container(folder: Path, *arguments: str, advice: str) -> str:
    """Creates a container from a local image and returns its id. The `arguments` are those of `docker create`.

    Ctrl-C in the terminal does not reach docker.
    """
    created = run_docker(folder, "create", "--pull", "never", *arguments, advice=advice, own_process_group=True)
    return created.strip()


def remove_container(folder: Path, container: str, *, advice: str) -> None:
    """Removes the container, also when it runs.

    Ctrl-C in the terminal does not reach docker.
    """
    run_docker(folder, "rm", "--force", container, advice=advice, own_process_group=True)
