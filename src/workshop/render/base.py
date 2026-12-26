"""Checks out the base ref of a comparison and builds a project in it."""

import shutil
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass, replace
from pathlib import Path

from workshop.build import output_folder
from workshop.error import FIX_CAUSE_ADVICE, WorkshopError
from workshop.git import repository_top, run_git
from workshop.model import ASSEMBLY_NAME
from workshop.printer import LOCAL_SETTINGS_FILE, PRINTERS_FOLDER, printer_names
from workshop.project import SETTINGS_FILE, ProjectSettings, Run
from workshop.toml_file import read_file
from workshop.uv import run_uv


@dataclass(frozen=True)
class ComparisonBase:
    """The base that a run is compared with."""

    checkout_folder: Path
    """The folder of its checkout."""
    ref: str
    """The ref that it was checked out from."""


@contextmanager
def base_checkout(repository: Path, ref: str) -> Iterator[Path]:
    """Checks out the commit that `ref` names in a temporary worktree, and removes the worktree afterwards."""
    # This fails outside a git repository, where the next command would blame the ref.
    repository_top(repository)
    commit = run_git(
        repository,
        "rev-parse",
        "--verify",
        "--end-of-options",
        f"{ref}^{{commit}}",
        advice="Check that the ref given to --against exists",
    ).strip()
    with tempfile.TemporaryDirectory() as temporary:
        folder = Path(temporary) / "base"
        run_git(
            repository,
            "worktree",
            "add",
            "--detach",
            str(folder),
            commit,
            advice=FIX_CAUSE_ADVICE,
        )
        try:
            yield folder
        finally:
            # An error raised here would hide the error of the comparison.
            with suppress(WorkshopError):
                # The build leaves an untracked .venv and build/ behind, so removing it needs --force.
                run_git(repository, "worktree", "remove", "--force", str(folder), advice=FIX_CAUSE_ADVICE)


def readable_base_settings(settings_file: Path) -> ProjectSettings | None:
    """The settings of a project in the base, or None when the file cannot be used.

    The file cannot be used when it cannot be read, is not valid TOML or has values that do not validate. The base's own
    build judges such a file.
    """
    try:
        return read_file(settings_file.parent, settings_file.name, ProjectSettings)
    except WorkshopError:
        return None


def config_file_for_base(repository: Path, checkout_folder: Path, config_file: Path) -> Path:
    """The place in the base of a config file of the repository. A file from outside the repository is used as it is."""
    config_file = config_file.resolve()
    return (
        checkout_folder / config_file.relative_to(repository) if config_file.is_relative_to(repository) else config_file
    )


def empty_base_reason(repository: Path, base: ComparisonBase, run: Run) -> str | None:
    """Why the base has nothing to compare the project with and what to change, or None when no such reason is found."""
    project, config_file = run.project, run.config_file
    project_folder = project.folder.relative_to(repository)
    settings_file = base.checkout_folder / project_folder / SETTINGS_FILE
    if not settings_file.is_file():
        return (
            f"there is no project in {project_folder} at {base.ref}, so every part is reported as added. "
            "Compare with a ref that has the project"
        )
    settings = readable_base_settings(settings_file)
    if settings is not None and settings.name != project.settings.name:
        return (
            f"its name at {base.ref} is {settings.name}, so every part is reported as added. "
            "Restore that name to compare the geometry"
        )
    if config_file is not None:
        if settings is not None and settings.config is None:
            return (
                f"it takes no config file at {base.ref} and takes one in the working tree, "
                "so every part is reported as added. Compare with a ref where the project takes a config file"
            )
        base_config_file = config_file_for_base(repository, base.checkout_folder, config_file)
        if not base_config_file.is_file():
            return (
                f"the config file {base_config_file.relative_to(base.checkout_folder)} does not exist at {base.ref}, "
                "so every part is reported as added. Compare with a ref that has the file, "
                "or pass a copy of the file from outside the repository to --config"
            )
    elif settings is not None and settings.config is not None:
        return (
            f"it takes a config file at {base.ref} and none in the working tree, so every part is reported as added. "
            "Compare with a ref where the project takes no config file"
        )
    return None


def build_base(repository: Path, base: ComparisonBase, run: Run) -> Path:
    """Builds the project in the base checkout with the base's own code and returns its output folder.

    Copies the local settings into the base, and the printers of the working tree that the base lacks. The build gets
    `--printer` when the run names a printer.
    """
    project = run.project
    project_folder = project.folder.relative_to(repository)
    arguments = ["run", "--no-dev", "workshop", "build", project.settings.name]
    base_config_file = (
        None if run.config_file is None else config_file_for_base(repository, base.checkout_folder, run.config_file)
    )
    base_run = replace(run, config_file=base_config_file)
    if base_config_file is not None:
        arguments += ["--config", str(base_config_file)]
    if run.printer_name is not None:
        arguments += ["--printer", run.printer_name]
    for relative in (Path(LOCAL_SETTINGS_FILE), project_folder / LOCAL_SETTINGS_FILE):
        if (repository / relative).is_file():
            shutil.copyfile(repository / relative, base.checkout_folder / relative)
    base_printers = base.checkout_folder / PRINTERS_FOLDER
    base_printers.mkdir(exist_ok=True)
    for name in set(printer_names(repository)) - set(printer_names(base.checkout_folder)):
        shutil.copyfile(repository / PRINTERS_FOLDER / f"{name}.toml", base_printers / f"{name}.toml")
    build = run_uv(base.checkout_folder, *arguments)
    folder = output_folder(base.checkout_folder, base_run)
    # The build exits with 1 when a check finds a problem, and still writes its files. It writes the assembly last, so
    # a build that crashed earlier has no assembly.
    if not (folder / f"{ASSEMBLY_NAME}.step").is_file():
        is_outside_config_file = base_config_file is not None and not base_config_file.is_relative_to(
            base.checkout_folder
        )
        # The build starts an error about a config file with the path of the file.
        if is_outside_config_file and str(base_config_file) in build.standard_error:
            raise WorkshopError(
                f"config file {base_config_file}: the build of project {project.settings.name} at {base.ref} does not "
                "accept it. Compare with a newer ref, or use a config file that is in the repository both at that ref "
                f"and in the working tree:\n{build.standard_error.strip()}"
            )
        raise WorkshopError(
            f"project {project.settings.name}: the build at {base.ref} failed. "
            f"Fix the build at that ref or give another ref to --against:\n{build.standard_error.strip()}"
        )
    return folder
