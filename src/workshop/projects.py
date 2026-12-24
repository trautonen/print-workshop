"""Finds the projects of the repository and reads their settings."""

import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints, ValidationError

from workshop.errors import WorkshopError

REPOSITORY_NAME = "print-workshop"
SETTINGS_FILE = "project.toml"
PUBLIC_FOLDER = "projects"
PRIVATE_FOLDER = "private"
PROJECT_NAME_PATTERN = r"^[a-z][a-z0-9]*(-[a-z0-9]+)*$"

ImportPath = Annotated[str, StringConstraints(pattern=r"^[a-z_][a-z0-9_.]*:[A-Za-z_][A-Za-z0-9_]*$")]


class ProjectSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: Annotated[str, StringConstraints(pattern=PROJECT_NAME_PATTERN)]
    description: str
    entry: ImportPath
    config: ImportPath | None = None


@dataclass(frozen=True)
class Project:
    folder: Path
    settings: ProjectSettings
    is_private: bool


@dataclass(frozen=True)
class BrokenProject:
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
    try:
        settings = tomllib.loads((folder / "pyproject.toml").read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError):
        return False
    return settings.get("project", {}).get("name") == REPOSITORY_NAME


def read_settings(folder: Path) -> ProjectSettings:
    try:
        return ProjectSettings.model_validate(tomllib.loads((folder / SETTINGS_FILE).read_text(encoding="utf-8")))
    except ValidationError as error:
        raise WorkshopError("\n".join(describe_validation_error(error))) from error
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        raise WorkshopError(str(error)) from error


def describe_validation_error(error: ValidationError) -> list[str]:
    """One line per wrong field. List entries count from 1: `box 2: wall: ...`."""
    lines = []
    for detail in error.errors():
        place = ""
        for key in detail["loc"]:
            place += f" {key + 1}" if isinstance(key, int) else f"{': ' if place else ''}{key}"
        # ErrorDetails types ctx as NotRequired, so the check narrows it for the type checker.
        message = str(detail["ctx"]["error"]) if detail["type"] == "value_error" and "ctx" in detail else detail["msg"]
        lines.append(f"{place}: {message}" if place else message)
    return lines


def find_projects(repository: Path) -> tuple[list[Project], list[BrokenProject]]:
    """All public and private projects, sorted by name. Reads settings only and never imports project code."""
    projects: dict[str, Project] = {}
    broken: list[BrokenProject] = []
    for parent in (PUBLIC_FOLDER, PRIVATE_FOLDER):
        for settings_file in sorted((repository / parent).glob(f"*/{SETTINGS_FILE}")):
            folder = settings_file.parent
            try:
                settings = read_settings(folder)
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
    projects, broken = find_projects(repository)
    for project in projects:
        if project.settings.name == name:
            return project
    for project in broken:
        if project.folder.name == name:
            raise WorkshopError(describe_broken_project(repository, project))
    names = ", ".join(project.settings.name for project in projects) or "none"
    raise WorkshopError(f'there is no project named "{name}". Projects: {names}')


def describe_broken_project(repository: Path, project: BrokenProject) -> str:
    settings_file = (project.folder / SETTINGS_FILE).relative_to(repository)
    return "\n".join(f"{settings_file}: {line}" for line in project.reason.splitlines())
