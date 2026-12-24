"""Loads a project's code and config, and builds, checks and exports its model."""

import importlib
import inspect
import json
import sys
import tomllib
from pathlib import Path

from pydantic import BaseModel, ValidationError

from workshop.checks import CheckResult, check_part
from workshop.errors import WorkshopError
from workshop.export import write_assembly, write_part
from workshop.joint_checks import check_joints
from workshop.meshes import mesh_part
from workshop.model import Model
from workshop.printers import Printer, printer_for
from workshop.projects import Project, describe_validation_error

BUILD_FOLDER = "build"


def import_from_project(project: Project, import_path: str) -> object:
    """The object that `module.path:name` in the project's src/ folder names."""
    source = (project.folder / "src").resolve()
    if str(source) not in sys.path:
        sys.path.insert(0, str(source))
    module_name, name = import_path.split(":")
    module = importlib.import_module(module_name)
    if module.__file__ is None or not Path(module.__file__).resolve().is_relative_to(source):
        raise WorkshopError(f"{project.settings.name}: another package is already named {module_name}")
    if not hasattr(module, name):
        raise WorkshopError(f"{project.settings.name}: {module_name} has no {name}")
    return getattr(module, name)


def config_model(project: Project) -> type[BaseModel] | None:
    if project.settings.parameters is None:
        return None
    model = import_from_project(project, project.settings.parameters)
    if not (isinstance(model, type) and issubclass(model, BaseModel)):
        raise WorkshopError(f"{project.settings.name}: {project.settings.parameters} is not a Pydantic model")
    return model


def example_configs(project: Project) -> list[Path]:
    return sorted((project.folder / "examples").glob("*.toml"))


def load_config(project: Project, path: Path | None) -> BaseModel | None:
    model = config_model(project)
    name = project.settings.name
    if model is None:
        if path is not None:
            raise WorkshopError(f"{name} takes no config file")
        return None
    if path is None:
        examples = ", ".join(f"examples/{example.name}" for example in example_configs(project)) or "none"
        raise WorkshopError(f"{name} needs a config file: --config <file.toml>. Its examples: {examples}")
    try:
        return model.model_validate(tomllib.loads(path.read_text(encoding="utf-8")))
    except ValidationError as error:
        raise WorkshopError("\n".join(f"{path}: {line}" for line in describe_validation_error(error))) from error
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        raise WorkshopError(f"{path}: {error}") from error


def build_model(project: Project, config: Path | None, printer: Printer) -> Model:
    """Calls the project's build function with its config, and with the printer if it has a parameter of that name."""
    parameters = load_config(project, config)
    build = import_from_project(project, project.settings.entry)
    if not callable(build):
        raise WorkshopError(f"{project.settings.name}: {project.settings.entry} is not a function")
    arguments = [] if parameters is None else [parameters]
    options = {"printer": printer} if "printer" in inspect.signature(build).parameters else {}
    model = build(*arguments, **options)
    if not isinstance(model, Model):
        raise WorkshopError(f"{project.settings.name}: {project.settings.entry} must return a Model")
    return model


def output_folder(repository: Path, project: Project, config: Path | None) -> Path:
    folder = repository / BUILD_FOLDER / project.settings.name
    return folder if config is None else folder / config.stem


def build_project(
    repository: Path, project: Project, config: Path | None, printer_name: str | None = None
) -> tuple[list[Path], list[CheckResult]]:
    """Writes the files and checks the same meshes. The files are written even when a check fails."""
    printer = printer_for(repository, project.folder, printer_name)
    model = build_model(project, config, printer)
    folder = output_folder(repository, project, config)
    folder.mkdir(parents=True, exist_ok=True)
    files, results = [], []
    for part in model.parts:
        mesh = mesh_part(part)
        files += write_part(mesh, folder)
        results += check_part(mesh, printer)
    results += check_joints(model)
    return [*files, write_assembly(model, folder)], results


def check_project(
    repository: Path, project: Project, config: Path | None, printer_name: str | None = None
) -> list[CheckResult]:
    """Builds the model in memory, so that the result never depends on old files."""
    printer = printer_for(repository, project.folder, printer_name)
    model = build_model(project, config, printer)
    results = [result for part in model.parts for result in check_part(mesh_part(part), printer)]
    return results + check_joints(model)


def describe_parameters(project: Project) -> str:
    model = config_model(project)
    return json.dumps({} if model is None else model.model_json_schema(), indent=2)
