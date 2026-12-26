import re
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from build123d import Box, Pos
from conftest import (
    LABELLED_BLOCK,
    AddDemo,
    DemoWithBase,
    FakeGh,
    RunWorkshop,
    import_render,
    install_stand_ins,
)
from render_helper import (
    COMPARED_VIEWS,
    RENDER_MARKS,
    block_model,
    fake_build_process,
    named_blocks,
    table_statuses,
    use_base_folder,
    write_model,
)

from workshop.model import Model, Part

if TYPE_CHECKING:
    from workshop.render.comparison import Status

comparison_module = import_render("comparison")
run_module = import_render("run")

pytestmark = RENDER_MARKS


OVERLAPPING_BLOCKS = """\
from build123d import Box, Pos
from workshop.model import Model, Part

def build() -> Model:
    names = ["first", "second", "third"]
    return Model(parts=[Part(name, Pos(2 * index, 0, 0) * Box(10, 10, 10)) for index, name in enumerate(names)])
"""

PublishComparison = Callable[[Model], FakeGh]


def prose_lines(body: str) -> list[str]:
    """The lines of a description that are no heading, table row or image."""
    return [line for line in body.splitlines() if line and not line.startswith(("#", "|", "!["))]


@pytest.fixture
def publish_comparison_of_overlapping_blocks(
    demo_with_base: DemoWithBase, monkeypatch: pytest.MonkeyPatch, run: RunWorkshop
) -> PublishComparison:
    """A function that compares the demo, built as OVERLAPPING_BLOCKS, with a base model and returns gh.

    gh holds the written description. The parts overlap on both sides, so there is no assembly whose image would show
    that a part differs.
    """

    def publish(base_model: Model) -> FakeGh:
        _, project, base = demo_with_base
        (project.folder / "src/demo.py").write_text(OVERLAPPING_BLOCKS)
        gh = FakeGh()
        use_base_folder(monkeypatch, base)
        install_stand_ins(monkeypatch, gh=gh, uv=fake_build_process(project, model=base_model))

        result = run("render", "demo", "--views", "iso", "--against", "main", "--pr")

        assert result.exit_code == 0, result.output
        return gh

    return publish


def test_a_comparison_of_two_examples_replaces_the_renders_section_with_both_and_attaches_their_images(
    sized_demo_with_base: DemoWithBase, monkeypatch: pytest.MonkeyPatch, run: RunWorkshop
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
    publish_comparison_of_overlapping_blocks: PublishComparison,
):
    base_model = named_blocks("first", "second", "third", distance=2)

    gh = publish_comparison_of_overlapping_blocks(base_model)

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
    publish_comparison_of_overlapping_blocks: PublishComparison,
    base_model: Model,
    differing: "dict[str, Status]",
    unchanged_count: int,
):
    gh = publish_comparison_of_overlapping_blocks(base_model)

    assert table_statuses(gh.body) == differing
    [count_line] = prose_lines(gh.body)
    assert re.findall(r"\d+", count_line) == [str(unchanged_count)]
    assert gh.attached == [
        f"build/demo/renders/{part}.compare.png"
        for part, status in differing.items()
        if status != comparison_module.Status.REMOVED
    ]


def test_a_private_project_cannot_be_compared_and_writes_nothing(
    repository: Path,
    add_demo: AddDemo,
    tmp_path_factory: pytest.TempPathFactory,
    monkeypatch: pytest.MonkeyPatch,
    run: RunWorkshop,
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
