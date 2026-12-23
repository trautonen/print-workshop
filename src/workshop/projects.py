"""Finds the projects of a clone and reads their settings."""

import tomllib
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, StringConstraints, ValidationError

from workshop.errors import WorkshopError

DISTRIBUTION_NAME = "print-workshop"
SETTINGS_FILE = "project.toml"
PUBLIC_FOLDER = "projects"
PRIVATE_FOLDER = "private"
NOZZLE_DIAMETERS = (0.2, 0.4, 0.6, 0.8)
PROJECT_NAME_PATTERN = r"^[a-z][a-z0-9]*(-[a-z0-9]+)*$"

ImportPath = Annotated[str, StringConstraints(pattern=r"^[a-z_][a-z0-9_.]*:[A-Za-z_][A-Za-z0-9_]*$")]


def check_nozzle_diameter(diameter: float) -> float:
    if diameter not in NOZZLE_DIAMETERS:
        raise ValueError(f"Input should be one of {', '.join(map(str, NOZZLE_DIAMETERS))}")
    return diameter


NozzleDiameter = Annotated[float, AfterValidator(check_nozzle_diameter)]


class Filament(StrEnum):
    PLA = "pla"
    PETG = "petg"


class Status(StrEnum):
    DRAFT = "draft"
    PRINTED = "printed"


class ProjectSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: Annotated[str, StringConstraints(pattern=PROJECT_NAME_PATTERN)]
    description: str
    entry: ImportPath
    parameters: ImportPath | None = None
    web: bool = False
    printer: Literal["x2d"]
    nozzle_diameter: NozzleDiameter
    filament: Filament
    status: Status = Status.DRAFT


@dataclass(frozen=True)
class Project:
    folder: Path
    settings: ProjectSettings
    is_private: bool


@dataclass(frozen=True)
class BrokenProject:
    folder: Path
    reason: str


def find_clone(start: Path) -> Path:
    """The print-workshop clone that contains `start`."""
    folder = start.resolve()
    for candidate in (folder, *folder.parents):
        if is_clone(candidate):
            return candidate
    raise WorkshopError(f"{start} is not inside a {DISTRIBUTION_NAME} clone")


def is_clone(folder: Path) -> bool:
    try:
        settings = tomllib.loads((folder / "pyproject.toml").read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError):
        return False
    return settings.get("project", {}).get("name") == DISTRIBUTION_NAME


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
        lines.append(f"{place}: {detail['msg']}" if place else detail["msg"])
    return lines


def find_projects(clone: Path) -> tuple[list[Project], list[BrokenProject]]:
    """All public and private projects, sorted by name. Reads settings only and never imports project code."""
    projects: dict[str, Project] = {}
    broken: list[BrokenProject] = []
    for parent in (PUBLIC_FOLDER, PRIVATE_FOLDER):
        for settings_file in sorted((clone / parent).glob(f"*/{SETTINGS_FILE}")):
            folder = settings_file.parent
            try:
                settings = read_settings(folder)
            except WorkshopError as error:
                broken.append(BrokenProject(folder, str(error)))
                continue
            if settings.name in projects:
                first = projects[settings.name].folder.relative_to(clone)
                raise WorkshopError(f"{first} and {folder.relative_to(clone)} have the same name, {settings.name}")
            projects[settings.name] = Project(folder, settings, is_private=parent == PRIVATE_FOLDER)
    return sorted(projects.values(), key=lambda project: project.settings.name), broken


def get_project(clone: Path, name: str) -> Project:
    projects, broken = find_projects(clone)
    for project in projects:
        if project.settings.name == name:
            return project
    for project in broken:
        if project.folder.name == name:
            raise WorkshopError(describe_broken_project(clone, project))
    names = ", ".join(project.settings.name for project in projects) or "none"
    raise WorkshopError(f"there is no project named {name}. Projects: {names}")


def describe_broken_project(clone: Path, project: BrokenProject) -> str:
    settings_file = (project.folder / SETTINGS_FILE).relative_to(clone)
    return "\n".join(f"{settings_file}: {line}" for line in project.reason.splitlines())
