"""The projects of the repository, their settings, and a run of a project with its config file and printer."""

from dataclasses import dataclass
from pathlib import Path
from typing import Annotated

from pydantic import StringConstraints

from workshop.error import WorkshopError
from workshop.toml_file import TomlTable, read_file

REPOSITORY_NAME = "print-workshop"
PYPROJECT_FILE = "pyproject.toml"
SETTINGS_FILE = "project.toml"
PUBLIC_FOLDER = "projects"
PRIVATE_FOLDER = "private"
PROJECT_NAME_PATTERN = r"^[a-z][a-z0-9]*(-[a-z0-9]+)*$"

ImportPath = Annotated[str, StringConstraints(pattern=r"^[a-z_][a-z0-9_.]*:[A-Za-z_][A-Za-z0-9_]*$")]


class ProjectSettings(TomlTable):
    """The contents of a project's project.toml."""

    name: Annotated[str, StringConstraints(pattern=PROJECT_NAME_PATTERN)]
    description: str
    entry: ImportPath
    config: ImportPath | None = None


@dataclass(frozen=True)
class Project:
    """A project whose settings are valid."""

    folder: Path
    settings: ProjectSettings
    is_private: bool


@dataclass(frozen=True)
class Run:
    """One build, check or render of a project."""

    project: Project
    """The project that is built."""
    config_file: Path | None = None
    """The config file of a parametric project, or None without one."""
    printer_name: str | None = None
    """The name given to --printer, or None to use the printer of the local settings."""


@dataclass(frozen=True)
class BrokenProject:
    """A project whose settings cannot be read, with the reason."""

    folder: Path
    reason: str


def find_repository(start: Path) -> Path:
    """The print-workshop repository that contains `start`."""
    folder = start.resolve()
    for candidate in (folder, *folder.parents):
        if is_repository(candidate):
            return candidate
    raise WorkshopError(f"{start} is not inside the {REPOSITORY_NAME} repository. Run workshop from a folder in it")


def is_repository(folder: Path) -> bool:
    """Whether the folder is the root of the print-workshop repository."""
    try:
        settings = read_file(folder, PYPROJECT_FILE, dict[str, object])
    except WorkshopError:
        return False
    project = settings.get("project")
    return isinstance(project, dict) and project.get("name") == REPOSITORY_NAME


def find_projects(repository: Path) -> tuple[list[Project], list[BrokenProject]]:
    """All public and private projects, sorted by name. Reads settings only and never imports project code."""
    projects: dict[str, Project] = {}
    broken: list[BrokenProject] = []
    for parent in (PUBLIC_FOLDER, PRIVATE_FOLDER):
        for settings_file in sorted((repository / parent).glob(f"*/{SETTINGS_FILE}")):
            folder = settings_file.parent
            try:
                settings = read_file(repository, settings_file.relative_to(repository), ProjectSettings)
            except WorkshopError as error:
                broken.append(BrokenProject(folder, str(error)))
                continue
            if settings.name in projects:
                first = projects[settings.name].folder.relative_to(repository)
                raise WorkshopError(
                    f"project {settings.name}: {first} and {folder.relative_to(repository)} have this name. "
                    f"Rename one of them in its {SETTINGS_FILE}"
                )
            projects[settings.name] = Project(folder, settings, is_private=parent == PRIVATE_FOLDER)
    return sorted(projects.values(), key=lambda project: project.settings.name), broken


def get_project(repository: Path, name: str) -> Project:
    """The project of this name. An unknown name or a broken project is an error."""
    projects, broken = find_projects(repository)
    for project in projects:
        if project.settings.name == name:
            return project
    for project in broken:
        if project.folder.name == name:
            raise WorkshopError(project.reason)
    names = ", ".join(project.settings.name for project in projects) or "none"
    raise WorkshopError(f'project "{name}": there is no such project. Projects: {names}')
