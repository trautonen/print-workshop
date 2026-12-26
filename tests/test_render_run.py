import re
from itertools import batched, combinations
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from build123d import Box, Pos
from conftest import (
    LABELLED_BLOCK,
    PRINTER_SIZED_BLOCK,
    AddDemo,
    DemoWithBase,
    FakeGh,
    copy_demo_to_base,
    import_render,
    install_stand_ins,
    write_wide_printer,
)
from render_helper import (
    COMPARED_VIEWS,
    RENDER_MARKS,
    block_model,
    fake_build_process,
    named_blocks,
    notices,
    run,
    statuses,
    table_rows,
    table_statuses,
    use_base_folder,
    write_model,
)

from workshop.model import Model, Part

if TYPE_CHECKING:
    from workshop.render.comparison import Status

comparison_module = import_render("comparison")
drawing_module = import_render("drawing")
run_module = import_render("run")

pytestmark = RENDER_MARKS


OVERLAPPING_BLOCKS = """\
from build123d import Box, Pos
from workshop.model import Model, Part

def build() -> Model:
    names = ["first", "second", "third"]
    return Model(parts=[Part(name, Pos(2 * index, 0, 0) * Box(10, 10, 10)) for index, name in enumerate(names)])
"""


def table_images(text: str) -> dict[str, str]:
    """The Comparison column of each part in the Markdown table in `text`."""
    return {part: image for part, _, image in table_rows(text)}


def prose_lines(body: str) -> list[str]:
    """The lines of a description that are no heading, table row or image."""
    return [line for line in body.splitlines() if line and not line.startswith(("#", "|", "!["))]


def publish_comparison_of_overlapping_blocks(
    demo_with_base: DemoWithBase, monkeypatch: pytest.MonkeyPatch, base_model: Model
) -> FakeGh:
    """Compares the demo, built as OVERLAPPING_BLOCKS, with `base_model` and returns gh with the written description.

    The parts overlap on both sides, so there is no assembly whose image would show that a part differs.
    """
    _, project, base = demo_with_base
    (project.folder / "src/demo.py").write_text(OVERLAPPING_BLOCKS)
    gh = FakeGh()
    use_base_folder(monkeypatch, base)
    install_stand_ins(monkeypatch, gh=gh, uv=fake_build_process(project, model=base_model))

    result = run("render", "demo", "--views", "iso", "--against", "main", "--pr")

    assert result.exit_code == 0, result.output
    return gh


def test_rendering_twice_gives_identical_files_and_keeps_other_files(repository: Path, add_demo: AddDemo):
    add_demo(LABELLED_BLOCK)
    renders = repository / "build/demo/renders"
    arguments = ["render", "demo", "--views", "iso,top"]

    first = run(*arguments)
    assert first.exit_code == 0, first.output
    renders.joinpath("notes.txt").write_text("kept")
    files = {file.name: file.read_bytes() for file in renders.iterdir()}
    second = run(*arguments)

    assert second.exit_code == 0, second.output
    assert {"block.iso.png", "assembly.top.png", "renders.json"} <= files.keys()
    assert {file.name: file.read_bytes() for file in renders.iterdir()} == files


def test_rendering_with_a_printer_name_draws_the_model_for_that_printer(repository: Path, add_demo: AddDemo):
    add_demo(PRINTER_SIZED_BLOCK)
    write_wide_printer(repository)
    image = repository / "build/demo/renders/block.top.png"

    local = run("render", "demo", "--views", "top")
    assert local.exit_code == 0, local.output
    local_image = image.read_bytes()
    wide = run("render", "demo", "--views", "top", "--printer", "wide")

    assert wide.exit_code == 0, wide.output
    assert image.read_bytes() != local_image


def test_render_prints_one_overlap_notice_for_the_head_and_one_for_the_base(
    demo_with_base: DemoWithBase, monkeypatch: pytest.MonkeyPatch
):
    root, project, base = demo_with_base
    (project.folder / "src/demo.py").write_text(OVERLAPPING_BLOCKS)
    head_parts = ["first", "second", "third"]
    base_parts = ["left", "middle", "right"]
    head_pairs = list(combinations(head_parts, 2))
    base_pairs = list(combinations(base_parts, 2))
    fake = fake_build_process(project, model=named_blocks(*base_parts, distance=2))
    use_base_folder(monkeypatch, base)
    install_stand_ins(monkeypatch, uv=fake)

    def overlap_notices(stderr: str) -> list[list[tuple[str, ...]]]:
        """The pairs of parts on each line that names several parts. A line with a file path names only one."""
        part_name = re.compile("|".join(head_parts + base_parts))
        named = [part_name.findall(line) for line in stderr.splitlines()]
        return [list(batched(parts, 2, strict=True)) for parts in named if len(parts) > 1]

    alone = run("render", "demo", "--views", "iso")
    compared = run("render", "demo", "--views", "iso", "--against", "main")

    assert alone.exit_code == 0, alone.output
    assert overlap_notices(alone.stderr) == [head_pairs]
    assert compared.exit_code == 0, compared.output
    assert overlap_notices(compared.stderr) == [head_pairs, base_pairs]
    renders = {file.name for file in (root / "build/demo/renders").iterdir()}
    assert {"first.iso.png", "second.iso.png", "third.iso.png"} <= renders
    assert not any(name.startswith("assembly.") for name in renders)


def test_a_comparison_prints_only_the_table_to_stdout_and_the_file_names_to_stderr(
    demo_with_base: DemoWithBase, monkeypatch: pytest.MonkeyPatch
):
    root, project, base = demo_with_base
    use_base_folder(monkeypatch, base)
    install_stand_ins(monkeypatch, uv=fake_build_process(project, model=block_model(8)))

    result = run("render", "demo", "--views", "iso", "--against", "main")

    assert result.exit_code == 0, result.output
    assert all(line.startswith("|") for line in result.stdout.splitlines() if line)
    images = table_images(result.stdout)
    assert images == {"block": "block.compare.png", "assembly": "assembly.compare.png"}
    written = {file.name for file in (root / "build/demo/renders").iterdir()}
    assert set(images.values()) <= written
    assert written <= {Path(line).name for line in result.stderr.splitlines()}
    assert notices(result.stderr) == []


def test_the_comparison_table_names_the_views_that_its_statuses_cover(
    demo_with_base: DemoWithBase, monkeypatch: pytest.MonkeyPatch
):
    _, project, base = demo_with_base
    use_base_folder(monkeypatch, base)
    install_stand_ins(monkeypatch, uv=fake_build_process(project, model=block_model(5)))

    result = run("render", "demo", "--views", "top", "--against", "main")

    assert result.exit_code == 0, result.output
    assert set(re.findall(r"\w+", result.stdout)) & drawing_module.VIEWS.keys() == {"top"}


def test_each_comparison_table_of_several_runs_has_a_heading_that_names_its_example(
    sized_demo_with_base: DemoWithBase, monkeypatch: pytest.MonkeyPatch
):
    _, project, base = sized_demo_with_base
    small_block = Model(parts=[Part("block", Box(30, 10, 5))])
    use_base_folder(monkeypatch, base)
    install_stand_ins(monkeypatch, uv=fake_build_process(project, model=small_block))

    result = run("render", "--all", "--views", "iso", "--against", "main")

    assert result.exit_code == 0, result.output
    large, small = re.split(r"^#+ ", result.stdout, flags=re.MULTILINE)[1:]
    assert "large" in large.splitlines()[0]
    assert table_statuses(large)["block"] == comparison_module.Status.CHANGED
    assert "small" in small.splitlines()[0]
    assert table_statuses(small)["block"] == comparison_module.Status.UNCHANGED


def test_a_comparison_of_two_examples_replaces_the_renders_section_with_both_and_attaches_their_images(
    sized_demo_with_base: DemoWithBase, monkeypatch: pytest.MonkeyPatch
):
    root, project, base = sized_demo_with_base
    gh = FakeGh("Text\n\n## Renders\n\nAn earlier table\n\n## Proof\n")
    use_base_folder(monkeypatch, base)
    install_stand_ins(monkeypatch, gh=gh, uv=fake_build_process(project, model=block_model(8)))
    # The renders folder keeps the images of earlier runs, which are not part of this comparison.
    earlier_image = root / "build/demo/small/renders/earlier.compare.png"
    earlier_image.parent.mkdir(parents=True)
    earlier_image.write_bytes(b"")

    result = run("render", "--all", "--views", "iso", "--against", "main", "--pr")

    assert result.exit_code == 0, result.output
    assert re.findall(r"^##+ .*", gh.body, flags=re.MULTILINE) == [
        "## Renders",
        "### demo large",
        "### demo small",
        "## Proof",
    ]
    assert "An earlier table" not in gh.body
    assert sorted(gh.attached) == [
        f"build/demo/{example}/renders/{part}.compare.png"
        for example in ("large", "small")
        for part in ("assembly", "block")
    ]
    assert re.findall(r"\]\((.*)\)", gh.body) == gh.attached
    assert all((root / path).is_file() for path in gh.attached)


def test_the_renders_section_of_an_unchanged_run_has_only_the_count_of_unchanged_parts(
    demo_with_base: DemoWithBase, monkeypatch: pytest.MonkeyPatch
):
    base_model = named_blocks("first", "second", "third", distance=2)

    gh = publish_comparison_of_overlapping_blocks(demo_with_base, monkeypatch, base_model)

    assert "|" not in gh.body
    assert "![" not in gh.body
    [count_line] = prose_lines(gh.body)
    assert "iso" in count_line
    assert re.findall(r"\d+", count_line) == ["3"]
    assert gh.attached == []


@pytest.mark.parametrize(
    ("base_model", "differing", "unchanged_count"),
    [
        (
            named_blocks("first", "second", "third", "fourth", distance=2),
            {"fourth": comparison_module.Status.REMOVED},
            3,
        ),
        (
            Model(
                parts=[
                    *named_blocks("first", "second", distance=2).parts,
                    Part("third", Pos(4, 0, 0) * Box(10, 10, 12)),
                ]
            ),
            {"third": comparison_module.Status.CHANGED},
            2,
        ),
    ],
    ids=["a removed part", "a changed part"],
)
def test_the_renders_section_lists_only_the_parts_that_differ_and_counts_the_rest(
    demo_with_base: DemoWithBase,
    monkeypatch: pytest.MonkeyPatch,
    base_model: Model,
    differing: "dict[str, Status]",
    unchanged_count: int,
):
    gh = publish_comparison_of_overlapping_blocks(demo_with_base, monkeypatch, base_model)

    assert table_statuses(gh.body) == differing
    [count_line] = prose_lines(gh.body)
    assert re.findall(r"\d+", count_line) == [str(unchanged_count)]
    assert gh.attached == [
        f"build/demo/renders/{part}.compare.png"
        for part, status in differing.items()
        if status != comparison_module.Status.REMOVED
    ]


def test_a_private_project_cannot_be_compared_and_writes_nothing(
    repository: Path, add_demo: AddDemo, tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
):
    add_demo(LABELLED_BLOCK, private=True)
    base = tmp_path_factory.mktemp("base")
    use_base_folder(monkeypatch, base)

    result = run("render", "demo", "--views", "iso", "--against", "main")

    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit)
    assert not (repository / "build").exists()


def test_the_head_assembly_is_rendered_when_only_the_base_parts_share_volume(tmp_path: Path):
    write_model(named_blocks("first", "second", distance=5), tmp_path / "base")
    write_model(named_blocks("first", "second", distance=20), tmp_path / "head")

    renders = run_module.render_run(tmp_path / "head", COMPARED_VIEWS, tmp_path / "base")

    assert renders.overlaps == []
    assert renders.base_overlaps == [("first", "second")]
    assert {"assembly.iso.png", "assembly.top.png"} <= renders.images.keys()
    assembly = next(item for item in renders.comparisons if item.part == "assembly")
    assert assembly.status == comparison_module.Status.ADDED
    assert assembly.image in renders.images


def test_the_assembly_is_rendered_when_a_part_sits_inside_the_cavity_of_another(tmp_path: Path):
    cavity = Pos(0, 0, 1) * Box(16, 16, 18)
    parts = [Part("body", Box(20, 20, 20) - cavity), Part("insert", Box(10, 10, 10))]
    write_model(Model(parts=parts), tmp_path / "model")

    renders = run_module.render_run(tmp_path / "model", ["iso"])

    assert renders.overlaps == []
    assert "assembly.iso.png" in renders.images


def test_the_assembly_is_not_rendered_when_only_an_inlay_of_a_part_shares_volume_with_another(tmp_path: Path):
    first = Part("first", Box(10, 10, 10), inlays={"label": Pos(6, 0, 0) * Box(4, 4, 4)})
    second = Part("second", Pos(11, 0, 0) * Box(10, 10, 10))
    write_model(Model(parts=[first, second]), tmp_path / "model")

    renders = run_module.render_run(tmp_path / "model", ["iso"])

    assert renders.overlaps == [("first", "second")]
    assert renders.images.keys() == {"first.iso.png", "second.iso.png"}


def test_the_base_assembly_is_not_compared_when_only_the_head_parts_share_volume(tmp_path: Path):
    write_model(named_blocks("first", "second", distance=20), tmp_path / "base")
    write_model(named_blocks("first", "second", distance=5), tmp_path / "head")

    renders = run_module.render_run(tmp_path / "head", COMPARED_VIEWS, tmp_path / "base")

    assert statuses(renders).keys() == {"first", "second"}


def test_a_comparison_with_a_named_printer_draws_the_head_for_that_printer(
    repository: Path, add_demo: AddDemo, tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
):
    add_demo(PRINTER_SIZED_BLOCK)
    root, project, base = copy_demo_to_base(repository, tmp_path_factory)
    write_wide_printer(root)
    wide_block = Model(parts=[Part("block", Box(300, 10, 5))])
    use_base_folder(monkeypatch, base)
    install_stand_ins(monkeypatch, uv=fake_build_process(project, model=wide_block))

    result = run("render", "demo", "--views", "iso", "--against", "main", "--printer", "wide")

    assert result.exit_code == 0, result.output
    assert table_statuses(result.stdout)["block"] == comparison_module.Status.UNCHANGED
