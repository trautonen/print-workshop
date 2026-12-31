"""Renders each run and writes the files.

When a ref is given, it also compares the run with the base. It also prepares what the Renders section of a pull request
shows of the run.
"""

import functools
import hashlib
import json
import tempfile
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

from workshop.build import build_model, output_folder
from workshop.error import WorkshopError
from workshop.export import part_shapes, write_assembly, write_step
from workshop.model import ASSEMBLY_NAME, Model
from workshop.printer import printer_for
from workshop.project import Run, describe_run
from workshop.pull_request import ComparedRun
from workshop.render.base import ComparisonBase, base_checkout, build_base, empty_base_reason
from workshop.render.comparison import Comparison, ComparisonSettings, Status, compare_scene, markdown_table
from workshop.render.drawing import CutDrawing, RenderedScene, draw_view_sheet, render_cut, render_scene
from workshop.render.match import fill_same_space
from workshop.render.scene import PartPair, load_scenes
from workshop.render.section import CUT_VIEWS, Contact, Cut, CutPlane, Gap, Window, cut_model, format_number

RENDERS_FOLDER = "renders"
INDEX_FILE = "renders.json"


@dataclass(frozen=True)
class RunRenders:
    """The renders of one run, and their comparison with the base."""

    images: dict[str, bytes]
    """PNG files by name."""
    comparisons: list[Comparison]
    overlaps: list[PartPair]
    """The pairs of parts that share volume. The assembly is not rendered then."""
    base_overlaps: list[PartPair]
    """The pairs of parts of the base that share volume. The assembly of the base is not compared then."""


@dataclass(frozen=True)
class CutReport:
    """The files that the cut of one run wrote, and the gaps in it."""

    files: list[Path]
    gaps: list[Gap]


@dataclass(frozen=True)
class RunReport:
    """The files that one run wrote, and what its renders show."""

    run: Run
    files: list[Path]
    renders: RunRenders
    empty_base_reason: str | None
    """Why the comparison treats the base as empty and what to change, or None when it does not."""


def compared_run(repository: Path, run_report: RunReport, views: Sequence[str], *, has_heading: bool) -> ComparedRun:
    """The run as the Renders section shows it: what differs from the base, with the images that this run wrote."""
    files = {file.name: file.relative_to(repository) for file in run_report.files}
    comparisons = run_report.renders.comparisons
    differing = [item for item in comparisons if item.status != Status.UNCHANGED]
    return ComparedRun(
        f"### {describe_run(run_report.run)}" if has_heading else None,
        markdown_table(differing, views) if differing else None,
        images={item.part: files[item.image] for item in differing if item.image is not None},
        added_images={
            item.part: [files[view_file_name(item.part, view)] for view in views]
            for item in differing
            if item.status == Status.ADDED
        },
        unchanged_count=len(comparisons) - len(differing),
        views=views,
    )


def view_file_name(part: str, view: str) -> str:
    """The file name of the render of one view of a part or the assembly."""
    return f"{part}.{view}.png"


def write_head_steps(repository: Path, run: Run, folder: Path) -> None:
    """Builds the working tree's model and writes the STEP files that renders and base builds are compared on."""
    model = build_model(run, printer_for(repository, run.project.folder, run.printer_name))
    write_model_steps(model, folder)


def write_model_steps(model: Model, folder: Path) -> None:
    """Writes one STEP file per part and then the assembly into an existing folder."""
    for part in model.parts:
        write_step(part_shapes(part), part.name, folder / f"{part.name}.step")
    write_assembly(model, folder)


def write_renders(folder: Path, images: dict[str, bytes]) -> list[Path]:
    """Writes the files by name and an index with their hashes. Touches no other file in the folder."""
    folder.mkdir(parents=True, exist_ok=True)
    files = []
    for name, content in sorted(images.items()):
        path = folder / name
        path.write_bytes(content)
        files.append(path)
    index = folder / INDEX_FILE
    hashes = {name: hashlib.sha256(content).hexdigest() for name, content in sorted(images.items())}
    index.write_text(json.dumps(hashes, indent=2) + "\n", encoding="utf-8")
    return [*files, index]


def render_cut_run(repository: Path, run: Run, plane: CutPlane, window: Window | None) -> CutReport:
    """Cuts the run's model and writes the drawings into the `renders` folder of its output folder."""
    model = build_model(run, printer_for(repository, run.project.folder, run.printer_name))
    cut = cut_model(model, plane, window)
    images = draw_cut(cut, plane, window)
    return CutReport(write_renders(output_folder(repository, run) / RENDERS_FOLDER, images), cut.gaps)


def draw_cut(cut: Cut, plane: CutPlane, window: Window | None) -> dict[str, bytes]:
    """PNG files by name, of each part that the cut meets and of the assembly."""
    title = f"{plane.axis} = {format_number(plane.position)}"
    suffix = f"section-{plane.axis}{format_number(plane.position)}"
    if window is not None:
        suffix += ".close-up_" + "_".join(map(format_number, (*window.centre, window.width)))
    apart = [gap for gap in cut.gaps if gap.contact == Contact.APART]
    smallest = min(apart, key=lambda gap: gap.distance, default=None)
    images = {}
    for name, scene in {**cut.parts, ASSEMBLY_NAME: cut.assembly}.items():
        is_assembly = name == ASSEMBLY_NAME
        drawing = CutDrawing(
            scene,
            CUT_VIEWS[plane.axis],
            scene.bounds if window is None else window.bounds(plane),
            plane.drawing_axes,
            title,
            shared=cut.shared if is_assembly else (),
            gap=smallest if is_assembly else None,
        )
        images[f"{name}.{suffix}.png"] = render_cut(drawing)
    return images


def render_run(
    head_folder: Path, views: Sequence[str], base_folder: Path | None = None, *, base_ref: str = "base"
) -> RunRenders:
    """The renders of the STEP files in `head_folder`, and with `base_folder` their comparison with the files there.

    The comparison images name `base_ref` as the ref of the files in `base_folder`.
    """
    head = load_scenes(head_folder)
    base = None if base_folder is None else load_scenes(base_folder)
    overlaps = head.overlaps()
    base_overlaps = [] if base is None else base.overlaps()
    head_scenes = head.shown(is_assembly_shown=not overlaps)
    rendered_head = {
        name: RenderedScene(scene, render_scene(scene, views, scene.bounds)) for name, scene in head_scenes.items()
    }
    images = {}
    comparisons = []
    if base is not None:
        base_scenes = base.shown(is_assembly_shown=not overlaps and not base_overlaps)
        # The assembly repeats the bodies of the parts. A cache on the function itself would keep the shapes of every
        # run in memory.
        settings = ComparisonSettings(views, base_ref, functools.cache(fill_same_space))
        for name in sorted(head_scenes.keys() | base_scenes.keys()):
            comparison, image = compare_scene(name, base_scenes.get(name), rendered_head.get(name), settings)
            comparisons.append(comparison)
            if image is not None:
                images[image[0]] = image[1]
    added = {item.part for item in comparisons if item.status == Status.ADDED}
    images |= {
        view_file_name(name, view): draw_view_sheet(name, view, rendered, is_added=name in added)
        for name, rendered in rendered_head.items()
        for view in rendered.panels
    }
    return RunRenders(images, comparisons, overlaps, base_overlaps)


def render_runs(repository: Path, runs: Sequence[Run], views: Sequence[str], ref: str | None) -> Iterator[RunReport]:
    """Renders each run into the `renders` folder of its output folder, and compares with `ref` when given."""
    if ref is None:
        yield from render_each(repository, runs, views, None)
        return
    for run in runs:
        if run.project.is_private:
            raise WorkshopError(
                f"project {run.project.settings.name}: it is private, and a checkout of {ref} has no private/ folder. "
                "Render it without --against"
            )
    with base_checkout(repository, ref) as checkout_folder:
        base = ComparisonBase(checkout_folder, ref)
        yield from render_each(repository, runs, views, base)


def render_each(
    repository: Path, runs: Sequence[Run], views: Sequence[str], base: ComparisonBase | None
) -> Iterator[RunReport]:
    """Renders each run into the `renders` folder of its output folder.

    Compares it with the base checkout when one is given.
    """
    for run in runs:
        with tempfile.TemporaryDirectory() as temporary:
            head_folder = Path(temporary) / "head"
            head_folder.mkdir()
            write_head_steps(repository, run, head_folder)
            base_folder = None
            reason = None
            if base is not None:
                reason = empty_base_reason(repository, base, run)
                if reason is None:
                    base_folder = build_base(repository, base, run)
                else:
                    base_folder = Path(temporary) / "empty"
                    base_folder.mkdir()
            if base is None:
                renders = render_run(head_folder, views)
            else:
                renders = render_run(head_folder, views, base_folder, base_ref=base.ref)
        files = write_renders(output_folder(repository, run) / RENDERS_FOLDER, renders.images)
        yield RunReport(run, files, renders, reason)
