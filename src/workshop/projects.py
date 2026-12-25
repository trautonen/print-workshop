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

# Pydantic ends the location with this marker when the error is in a dict key and not in its value.
KEY_MARKER = "[key]"

# What is wrong and what to change, keyed on the Pydantic error type. Pydantic reports a missing entry of a
# fixed-length list as missing, and describe_validation_error gives it the extra key missing_entry. The templates take
# the wrong key or the list that holds it as `name`, `the value` or `the key` as `subject`, the 1-based position of the
# missing list entry as `number`, and the entries of the error's ctx.
VALIDATION_MESSAGES = {
    "missing": ("the key is missing", "Add {name}"),
    "missing_entry": ("the entry is missing", "Add entry {number} to {name}"),
    "extra_forbidden": ("there is no such key", "Remove {name} or check its spelling"),
    "greater_than": ("{subject} is not greater than {gt}", "Give a value greater than {gt}"),
    "greater_than_equal": ("{subject} is less than {ge}", "Give a value of at least {ge}"),
    "less_than": ("{subject} is not less than {lt}", "Give a value less than {lt}"),
    "less_than_equal": ("{subject} is greater than {le}", "Give a value of at most {le}"),
    "multiple_of": ("{subject} is not a multiple of {multiple_of}", "Give a multiple of {multiple_of}"),
    "literal_error": ("{subject} is not one of the choices", "Choices: {expected}"),
    "enum": ("{subject} is not one of the choices", "Choices: {expected}"),
    "string_pattern_mismatch": ('{subject} does not match the pattern "{pattern}"', "Change {name} to match it"),
    "string_too_short": ("the text is too short", "Give {name} a length of at least {min_length}"),
    "too_short": ("{subject} has too few entries", "Give {name} a length of at least {min_length}"),
    "too_long": ("{subject} has too many entries", "Give {name} a length of at most {max_length}"),
    "string_type": ("{subject} is not text", "Give {name} as text in quotes"),
    "int_parsing": ("{subject} is not a whole number", "Give a whole number"),
    "int_type": ("{subject} is not a whole number", "Give a whole number"),
    "int_from_float": ("{subject} has a fractional part", "Give a whole number"),
    "float_parsing": ("{subject} is not a number", "Give a number"),
    "float_type": ("{subject} is not a number", "Give a number"),
    "finite_number": ("{subject} is not a finite number", "Give a finite number"),
    "bool_parsing": ("{subject} is not true or false", "Give true or false"),
    "bool_type": ("{subject} is not true or false", "Give true or false"),
    "list_type": ("{subject} is not a list", "Give {name} as a list in square brackets"),
    "tuple_type": ("{subject} is not a list", "Give {name} as a list in square brackets"),
    "model_type": ("{subject} is not a table", "Give {name} as a table of keys"),
}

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
        location = detail["loc"]
        is_key = location[-1:] == (KEY_MARKER,)
        if is_key:
            location = location[:-1]
        place = ""
        for key in location:
            place += f" {key + 1}" if isinstance(key, int) else f"{': ' if place else ''}{key}"
        context = detail.get("ctx", {})
        name = next((key for key in reversed(location) if isinstance(key, str)), "the file")
        entry_number = location[-1] + 1 if location and isinstance(location[-1], int) else None
        error_type = detail["type"]
        if error_type == "missing" and entry_number is not None:
            error_type = "missing_entry"
        templates = VALIDATION_MESSAGES.get(error_type)
        if error_type == "value_error" and "error" in context:
            message = str(context["error"])
        elif templates is None:
            wrong = detail["msg"][0].lower() + detail["msg"][1:].removesuffix(".")
            message = f"{wrong}. Change the key {name}" if is_key else f"{wrong}. Change the value of {name}"
        else:
            values = {key: format_context_value(value) for key, value in context.items()}
            if "expected" in values:
                values["expected"] = values["expected"].replace("'", "").replace(" or ", ", ")
            subject = "the key" if is_key else "the value"
            message = ". ".join(templates).format(**values, name=name, subject=subject, number=entry_number)
        lines.append(f"{place}: {message}" if place else message)
    return lines


def format_context_value(value: object) -> str:
    """The value as other user messages show it: a number in the `g` format, so 0.0 as 0 and 1e20 as 1e+20."""
    if isinstance(value, int | float) and not isinstance(value, bool):
        return f"{value:g}"
    return str(value)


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
    raise WorkshopError(f'project "{name}": there is no such project. Projects: {names}')


def describe_broken_project(repository: Path, project: BrokenProject) -> str:
    settings_file = (project.folder / SETTINGS_FILE).relative_to(repository)
    return "\n".join(f"{settings_file}: {line}" for line in project.reason.splitlines())
