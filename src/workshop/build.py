"""Loads a project's code and config, and builds, checks and exports its model."""

import ctypes
import importlib
import inspect
import json
import multiprocessing
import os
import signal
import sys
import threading
import traceback
from collections.abc import Generator, Iterator, Sequence
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from contextlib import contextmanager
from dataclasses import dataclass
from functools import partial
from multiprocessing.process import BaseProcess
from multiprocessing.synchronize import Event
from pathlib import Path

from OCP.OSD import OSD_ThreadPool  # pyright: ignore[reportAttributeAccessIssue]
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
MAX_PROCESSES = 4  # Leaves CPUs free on a machine that others use too.
PR_SET_PDEATHSIG = 1  # From <linux/prctl.h>.
SEPARATE_CHECK_ADVICE = "each project on its own and pass each file in its examples/ folder with --config"
# Parts of the messages of Python and its libraries when a thread or a process does not start.
START_FAILURE_MESSAGES = ("can't start new thread", "Resource temporarily unavailable")

# The event that a failed run sets, in a process of a pool. None in every other process.
failure_event: Event | None = None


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


def results_by_run(
    repository: Path, runs: Sequence[Run], layer_height: float | None = None
) -> Generator[list[CheckResult]]:
    """The `project_results` of each run, in the order of the runs. Several runs are checked in parallel processes.

    After a run fails, no further run starts. A generator that ends before the last result kills the processes of its
    pool.
    """
    if len(runs) <= 1:
        yield from map(partial(project_results, repository, layer_height=layer_height), runs)
        return
    # A forked process would copy the threads and locks of loaded CAD libraries. macOS also spawns.
    context = multiprocessing.get_context("spawn")
    other_processes = set(multiprocessing.active_children())
    pool_processes: set[BaseProcess] = set()
    executor = None
    unyielded = len(runs)
    try:
        try:
            executor = ProcessPoolExecutor(
                min(len(runs), os.process_cpu_count() or 1, MAX_PROCESSES),
                mp_context=context,
                initializer=prepare_pool_process,
                initargs=(context.Event(),),
            )
            # The processes start while the runs are submitted.
            with one_openblas_thread_in_new_processes():
                futures = [executor.submit(results_in_pool, repository, run, layer_height) for run in runs]
        except BrokenProcessPool:
            raise
        except (OSError, RuntimeError) as error:
            raise start_failure_error(error) from error
        finally:
            pool_processes = set(multiprocessing.active_children()) - other_processes
        for future in futures:
            results = future.result()
            if results is None:
                break
            unyielded -= 1
            yield results
        # A run is left out only after another run failed. This raises the error of that run.
        for future in futures:
            future.result()
    except BrokenProcessPool as error:
        raise WorkshopError(
            "option --all: a process that checked a project ended abruptly, perhaps because the project crashes "
            "or the machine reached its limit of processes or threads. "
            f"Check {SEPARATE_CHECK_ADVICE}"
        ) from error
    finally:
        end_pool(executor, pool_processes, every_result_yielded=not unyielded)


def end_pool(executor: ProcessPoolExecutor | None, processes: set[BaseProcess], *, every_result_yielded: bool) -> None:
    """Shuts the pool down. Without every result, kills its processes and does not wait for the pool."""
    # A shutdown that waits would last as long as the slowest CAD call, and forever for a process that is stuck.
    if not every_result_yielded:
        for process in processes:
            process.kill()
    if executor is not None:
        # Waiting raises an error of its own when the thread that manages the pool did not start.
        executor.shutdown(wait=every_result_yielded, cancel_futures=True)


def start_failure_error(error: BaseException) -> WorkshopError:
    """The error to raise when a process or a thread that checks several projects does not start."""
    return WorkshopError(
        f"option --all: a process or a thread that checks the projects did not start: {error}. "
        f"Free processes and threads on this machine, or check {SEPARATE_CHECK_ADVICE}"
    )


@contextmanager
def one_openblas_thread_in_new_processes() -> Iterator[None]:
    """Limits OpenBLAS to one thread in every process that starts inside the context."""
    # Several commands share the thread limit of one machine. A process of a pool loads numpy before its initializer
    # runs, so the limit has to be in the environment that the process starts with.
    previous = os.environ.get("OPENBLAS_NUM_THREADS")
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    try:
        yield
    finally:
        if previous is None:
            del os.environ["OPENBLAS_NUM_THREADS"]
        else:
            os.environ["OPENBLAS_NUM_THREADS"] = previous


def results_in_pool(repository: Path, run: Run, layer_height: float | None) -> list[CheckResult] | None:
    """The `project_results` of the run in a process of a pool. None when another run has already failed.

    An error of the run is raised as a `WorkshopError` or a `RuntimeError`.
    """
    assert failure_event is not None
    # A pool cannot cancel a call that it has already queued for its processes.
    if failure_event.is_set():
        return None
    try:
        return project_results(repository, run, layer_height)
    except WorkshopError as error:
        failure_event.set()
        raise WorkshopError(str(error)) from error
    except BaseException as error:
        failure_event.set()
        # A library starts its threads at its first use, so a thread limit can also stop a run.
        if any(failure in str(error) for failure in START_FAILURE_MESSAGES):
            raise start_failure_error(error) from error
        # The parent process cannot unpickle every exception, such as one of a class in a project's src/ folder.
        raise RuntimeError("".join(traceback.format_exception_only(error)).strip()) from error


def prepare_pool_process(shared_failure_event: Event) -> None:
    """Stores the event a failed run sets, limits the CAD kernel to one thread and ties this process to its parent."""
    global failure_event
    failure_event = shared_failure_event
    # The first call creates the pool that meshing uses. Several commands share the thread limit of one machine.
    OSD_ThreadPool.DefaultPool_s(1)
    end_with_parent()


def end_with_parent() -> None:
    """Ends this process when the process that started it has ended.

    On Linux, the kernel kills this process as soon as the thread that started it ends. On macOS, the process ends only
    after a running CAD call has returned.
    """
    # A process of a pool otherwise stays alive when its parent is killed.
    parent = multiprocessing.parent_process()
    assert parent is not None
    if sys.platform == "linux":
        # A thread of this process could not do this during a CAD call that holds the interpreter lock.
        ctypes.CDLL(None).prctl(PR_SET_PDEATHSIG, ctypes.c_ulong(signal.SIGKILL))
        # The kernel sends no signal for a parent that ended before the request.
        if not parent.is_alive():
            os._exit(1)
        return

    def wait_for_parent() -> None:
        parent.join()
        os._exit(1)

    threading.Thread(target=wait_for_parent, daemon=True).start()


def describe_config(project: Project) -> str:
    """The JSON Schema of the project's config, and an empty object when the project takes none."""
    model = config_model(project)
    return json.dumps({} if model is None else model.model_json_schema(), indent=2)
