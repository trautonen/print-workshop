"""Loads a project's code and config, and builds, checks and exports its model."""

import importlib
import inspect
import json
import sys
from pathlib import Path

from pydantic import BaseModel

from workshop.check import CheckResult, part_results
from workshop.error import WorkshopError
from workshop.export import write_assembly, write_part
from workshop.joint_check import joint_results
from workshop.mesh import mesh_part
from workshop.model import Model
from workshop.printer import Printer, printer_for
from workshop.project import Project
from workshop.toml_file import read_file

BUILD_FOLDER = "build"


def import_from_project(project: Project, import_path: str) -> object:
    """The object that `module.path:name` in the project's src/ folder names."""
    source = (project.folder / "src").resolve()
    if str(source) not in sys.path:
        sys.path.insert(0, str(source))
    module_name, name = import_path.split(":")
    module = importlib.import_module(module_name)
    if module.__file__ is None or not Path(module.__file__).resolve().is_relative_to(source):
        raise WorkshopError(
            f"project {project.settings.name}: another package is already named {module_name}. "
            "Rename the package in src/ and in project.toml"
        )
    if not hasattr(module, name):
        raise WorkshopError(
            f"project {project.settings.name}: {module_name} has no {name}. Correct the path in project.toml"
        )
    return getattr(module, name)


def config_model(project: Project) -> type[BaseModel] | None:
    """The Pydantic model of the project's config. None when the project takes no config."""
    if project.settings.config is None:
        return None
    model = import_from_project(project, project.settings.config)
    if not (isinstance(model, type) and issubclass(model, BaseModel)):
        raise WorkshopError(
            f"project {project.settings.name}: {project.settings.config} is not a Pydantic model. "
            "Set config in project.toml to a Pydantic model"
        )
    return model


def example_config_files(project: Project) -> list[Path]:
    """The config files in the project's examples/ folder, sorted."""
    return sorted((project.folder / "examples").glob("*.toml"))


def load_config(project: Project, config_file: Path | None) -> BaseModel | None:
    """The config that the file holds. None when the project takes no config."""
    model = config_model(project)
    name = project.settings.name
    if model is None:
        if config_file is not None:
            raise WorkshopError(f"project {name}: the project takes no config file. Leave out --config")
        return None
    if config_file is None:
        examples = ", ".join(f"examples/{example.name}" for example in example_config_files(project)) or "none"
        raise WorkshopError(
            f"project {name}: the project needs a config file. Pass one with --config. Examples: {examples}"
        )
    return read_file(Path.cwd(), config_file, model)


def build_model(project: Project, config_file: Path | None, printer: Printer) -> Model:
    """The model that the project's build function returns for its config, and for the printer if it takes one."""
    config = load_config(project, config_file)
    build = import_from_project(project, project.settings.entry)
    if not callable(build):
        raise WorkshopError(
            f"project {project.settings.name}: {project.settings.entry} is not a function. "
            "Set entry in project.toml to the build function"
        )
    arguments = [] if config is None else [config]
    options = {"printer": printer} if "printer" in inspect.signature(build).parameters else {}
    model = build(*arguments, **options)
    if not isinstance(model, Model):
        raise WorkshopError(
            f"project {project.settings.name}: {project.settings.entry} does not return a Model. "
            "Return a Model from workshop.model"
        )
    return model


def output_folder(repository: Path, project: Project, config_file: Path | None) -> Path:
    """The folder that a build of the project with this config file writes to."""
    folder = repository / BUILD_FOLDER / project.settings.name
    return folder if config_file is None else folder / config_file.stem


def build_project(
    repository: Path, project: Project, config_file: Path | None, printer_name: str | None = None
) -> tuple[list[Path], list[CheckResult]]:
    """Writes the files and checks the same meshes. The files are written even when a check fails."""
    printer = printer_for(repository, project.folder, printer_name)
    model = build_model(project, config_file, printer)
    folder = output_folder(repository, project, config_file)
    folder.mkdir(parents=True, exist_ok=True)
    files, results = [], []
    for part in model.parts:
        mesh = mesh_part(part)
        files += write_part(mesh, folder)
        results += part_results(mesh, printer)
    results += joint_results(model)
    return [*files, write_assembly(model, folder)], results


def project_results(
    repository: Path, project: Project, config_file: Path | None, printer_name: str | None = None
) -> list[CheckResult]:
    """The results of checking a model built in memory, so that they never depend on old files."""
    printer = printer_for(repository, project.folder, printer_name)
    model = build_model(project, config_file, printer)
    results = [result for part in model.parts for result in part_results(mesh_part(part), printer)]
    return results + joint_results(model)


def describe_config(project: Project) -> str:
    """The JSON Schema of the project's config, and an empty object when the project takes none."""
    model = config_model(project)
    return json.dumps({} if model is None else model.model_json_schema(), indent=2)
