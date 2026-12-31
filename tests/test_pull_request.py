import re
import sys
from collections.abc import Sequence
from pathlib import Path
from types import SimpleNamespace

import pytest
from conftest import AddDemo, FakeGh, RunWorkshop, install_stand_ins

from workshop.project import Run
from workshop.pull_request import MAX_ATTACHMENTS, ComparedRun, replace_renders_section, write_renders_section

SECTION = "## Renders\n\nThe new table"


@pytest.fixture
def rendered_projects(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The names of the projects that the render command renders, with stand-ins for the modules it imports.

    Request it before the repository fixture, which replaces sys.modules with a copy that imports do not read.
    """
    names: list[str] = []

    def render_runs(_repository: Path, runs: Sequence[Run], *_: object) -> list[object]:
        names.extend(run.project.settings.name for run in runs)
        return []

    stand_ins = {
        "comparison": SimpleNamespace(markdown_table=lambda _comparisons, _views: ""),
        "drawing": SimpleNamespace(parse_views=lambda _text: ["iso"], prepare_renderer=lambda: None),
        "run": SimpleNamespace(compared_run=None, render_runs=render_runs),
    }
    for name, stand_in in stand_ins.items():
        monkeypatch.setitem(sys.modules, f"workshop.render.{name}", stand_in)
    return names


def test_an_existing_section_is_replaced_with_its_subheadings_and_the_sections_around_it_are_kept():
    before = "Text\n\n## What changes\n\n- passed\n\n"
    after = "## Proof\n\n- done\n"
    body = f"{before}## Renders\n\n### demo large\n\nold\n\n### demo small\n\nold\n\n{after}"

    once = replace_renders_section(body, SECTION)

    assert once == f"{before}{SECTION}\n\n{after}"
    assert replace_renders_section(once, SECTION) == once


@pytest.mark.parametrize(
    "after",
    [
        "# Notes\n\nkept\n",
        "Notes\n-----\n\nkept\n",
    ],
    ids=["level one", "underlined level two"],
)
def test_a_heading_after_the_section_is_kept_with_its_text(after: str):
    body = f"Text\n\n## Renders\n\n### demo large\n\nold\n\n---\n\nold\n\n{after}"

    once = replace_renders_section(body, SECTION)

    assert once == f"Text\n\n{SECTION}\n\n{after}"
    assert replace_renders_section(once, SECTION) == once


@pytest.mark.parametrize(
    "old",
    [
        "- ```md\n  ## Not a heading\n  ```\n",
        "- item\n---\n",
        "- item\n\n  ## In a list item\n\n> ## In a quote\n",
    ],
    ids=[
        "fence on a list marker",
        "rule below a list",
        "headings in a list item and a quote",
    ],
)
def test_the_whole_section_is_replaced_and_the_text_around_it_is_kept_whatever_blocks_they_hold(old: str):
    before = f"Text\n\n{old}\n"
    after = f"## Proof\n\n{old}"

    once = replace_renders_section(f"{before}## Renders\n\n{old}\nold\n\n{after}", SECTION)

    assert once == f"{before}{SECTION}\n\n{after}"
    assert replace_renders_section(once, SECTION) == once


@pytest.mark.parametrize(
    "body",
    [
        "",
        "Text\n\n### Renders\n\nof another level\n",
    ],
)
def test_a_missing_section_is_appended_once(body: str):
    once = replace_renders_section(body, SECTION)

    assert once.startswith(body.rstrip("\n"))
    assert once.endswith(f"{SECTION}\n")
    assert replace_renders_section(once, SECTION) == once


def test_a_section_is_replaced_in_a_body_with_crlf_line_endings():
    before = "Text\r\n\r\n"
    after = "## Proof\r\n\r\n- done\r\n"

    replaced = replace_renders_section(f"{before}## Renders\r\n\r\nold\r\n\r\n{after}", SECTION)

    assert replaced == f"{before}{SECTION}\n\n{after}"


@pytest.mark.parametrize("arguments", [["demo", "--pr"], ["demo", "--pr-number", "14"]])
def test_a_pr_option_without_a_ref_is_refused_before_the_renderer_loads(
    monkeypatch: pytest.MonkeyPatch, arguments: list[str], run: RunWorkshop
):
    # Importing these modules raises an ImportError then, which the command does not turn into a message. Blocking only
    # the package would not block a module that is already loaded.
    for module in ("workshop.render", "workshop.render.comparison", "workshop.render.drawing", "workshop.render.run"):
        monkeypatch.setitem(sys.modules, module, None)

    result = run("render", *arguments)

    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit)


@pytest.mark.usefixtures("rendered_projects")
def test_an_edit_of_the_description_during_the_render_is_kept(
    add_demo: AddDemo, monkeypatch: pytest.MonkeyPatch, run: RunWorkshop
):
    add_demo("")
    gh = FakeGh("Text\n\n## Renders\n\nAn earlier table\n")
    install_stand_ins(monkeypatch, gh=gh)

    def edit_description(*_: object) -> list[object]:
        gh.body = gh.body.replace("Text", "Edited text")
        return []

    monkeypatch.setattr(sys.modules["workshop.render.run"], "render_runs", edit_description)

    result = run("render", "demo", "--against", "main", "--pr")

    assert result.exit_code == 0, result.output
    assert gh.body == "Edited text\n\n## Renders\n"


@pytest.mark.parametrize(
    "body",
    ["Text\n\n```sh\nuv sync\n", "Text\n\n<!-- A note\n"],
    ids=["code fence", "comment"],
)
def test_a_description_that_ends_in_an_open_block_is_refused_before_rendering_and_stays_as_it_is(
    rendered_projects: list[str], add_demo: AddDemo, monkeypatch: pytest.MonkeyPatch, body: str, run: RunWorkshop
):
    add_demo("")
    gh = FakeGh(body)
    install_stand_ins(monkeypatch, gh=gh)

    result = run("render", "demo", "--against", "main", "--pr")

    assert result.exit_code == 1
    assert "pull request 14" in result.output
    assert rendered_projects == []
    assert gh.body == body


def test_a_pull_request_that_is_not_open_is_refused_before_rendering_and_stays_as_it_is(
    rendered_projects: list[str], add_demo: AddDemo, monkeypatch: pytest.MonkeyPatch, run: RunWorkshop
):
    add_demo("")
    gh = FakeGh("Text", state="MERGED")
    install_stand_ins(monkeypatch, gh=gh)

    result = run("render", "demo", "--against", "main", "--pr-number", "15")

    assert result.exit_code == 1
    assert "pull request 15" in result.output
    assert rendered_projects == []
    assert gh.body == "Text"


def test_more_added_parts_than_all_views_fit_each_keep_an_image_within_the_attachment_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    views = ["iso", "iso_under", "front", "top"]
    parts = [f"part_{number}" for number in range(MAX_ATTACHMENTS // len(views) + 1)]
    added = ComparedRun(
        heading=None,
        table=None,
        images={},
        added_images={part: [Path(f"build/{part}.{view}.png") for view in views] for part in parts},
        unchanged_count=0,
        views=views,
    )
    gh = FakeGh()
    install_stand_ins(monkeypatch, gh=gh)

    write_renders_section(tmp_path, 14, [added])

    assert len(gh.attached) <= MAX_ATTACHMENTS
    assert all(any(path.startswith(f"build/{part}.") for path in gh.attached) for part in parts)
    assert sorted(re.findall(r"\]\(([^)]*)\)", gh.body)) == sorted(gh.attached)
