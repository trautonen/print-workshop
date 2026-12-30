"""Loads a project's code and config, and builds, checks and exports its model."""

import importlib
import inspect
import json
import sys
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel

from workshop.check import CheckResult, measure_results, part_results
from workshop.error import WorkshopError
from workshop.export import write_assembly, write_part
from workshop.joint_check import joint_results
from workshop.mesh import PartMesh, mesh_part
from workshop.model import Model
from workshop.printer import Printer, printer_for
from workshop.project import Project, Run, example_config_files
from workshop.toml_file import read_file

BUILD_FOLDER = "build"


@dataclass(frozen=True)
class BuiltProject:
    """What a build of a project wrote and found."""

    files: list[Path]
    meshes: list[PartMesh]
    """The mesh of each part, as it was written and checked."""
    results: list[CheckResult]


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


def load_config(run: Run) -> BaseModel | None:
    """The config that the run's config file holds. None when the project takes no config."""
    model = config_model(run.project)
    name = run.project.settings.name
    if model is None:
        if run.config_file is not None:
            raise WorkshopError(f"project {name}: the project takes no config file. Leave out --config")
        return None
    if run.config_file is None:
        examples = ", ".join(f"examples/{example.name}" for example in example_config_files(run.project)) or "none"
        raise WorkshopError(
            f"project {name}: the project needs a config file. Pass one with --config. Examples: {examples}"
        )
    return read_file(Path.cwd(), run.config_file, model)


def build_model(run: Run, printer: Printer) -> Model:
    """The model that the project's build function returns for its config, and for the printer if it takes one."""
    project = run.project
    config = load_config(run)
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


def output_folder(repository: Path, run: Run) -> Path:
    """The folder that a build of the run writes to."""
    folder = repository / BUILD_FOLDER / run.project.settings.name
    return folder if run.config_file is None else folder / run.config_file.stem


def build_project(repository: Path, run: Run) -> BuiltProject:
    """Writes the files and checks the same meshes. The files are written even when a check fails."""
    printer = printer_for(repository, run.project.folder, run.printer_name)
    model = build_model(run, printer)
    folder = output_folder(repository, run)
    folder.mkdir(parents=True, exist_ok=True)
    files, meshes, results = [], [], []
    for part in model.parts:
        mesh = mesh_part(part)
        meshes.append(mesh)
        files += write_part(mesh, folder)
        results += part_results(mesh, printer)
    results += joint_results(model)
    return BuiltProject([*files, write_assembly(model, folder)], meshes, results)


def project_results(repository: Path, run: Run, layer_height: float | None = None) -> list[CheckResult]:
    """The results of checking a model built in memory, so that they never depend on old files.

    A `layer_height` replaces the layer heights of every part in the measurement of its largest overhang.
    """
    printer = printer_for(repository, run.project.folder, run.printer_name)
    model = build_model(run, printer)
    results = []
    for part in model.parts:
        mesh = mesh_part(part)
        results += part_results(mesh, printer) + measure_results(mesh, layer_height)
    return results + joint_results(model)


def describe_config(project: Project) -> str:
    """The JSON Schema of the project's config, and an empty object when the project takes none."""
    model = config_model(project)
    return json.dumps({} if model is None else model.model_json_schema(), indent=2)
