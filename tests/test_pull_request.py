import importlib
import re
import sys
from collections.abc import Sequence
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING
from urllib.parse import unquote

import pytest
from conftest import AddDemo, FakeGh, install_stand_ins
from typer.testing import CliRunner

from workshop.cli import app
from workshop.error import WorkshopError
from workshop.pull_request import (
    ComparedRun,
    find_pull_request_number,
    renders_section,
    replace_renders_section,
    write_renders_section,
)

if TYPE_CHECKING:
    from workshop.render import Run

SECTION = "## Renders\n\nThe new table"
TABLE = "| Part | Status | Comparison |"


def compared_run(*images: str) -> ComparedRun:
    images_by_part = {Path(image).name.removesuffix(".compare.png"): Path(image) for image in images}
    return ComparedRun(None, TABLE, images_by_part, is_unchanged=False)


@pytest.fixture
def rendered_projects(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The names of the projects that the render command renders, with a stand-in for the render module.

    Request it before the repository fixture, which replaces sys.modules with a copy that imports do not read.
    """
    # The command imports this module, and numpy in it cannot load a second time from the copy.
    importlib.import_module("workshop.build")
    names: list[str] = []

    def render_runs(_repository: Path, runs: "Sequence[Run]", *_: object) -> list[object]:
        names.extend(project.settings.name for project, _config_file in runs)
        return []

    stand_in = SimpleNamespace(
        parse_views=lambda _text: ["iso"],
        prepare_renderer=lambda: None,
        markdown_table=lambda _comparisons, _views: TABLE,
        render_runs=render_runs,
    )
    monkeypatch.setitem(sys.modules, "workshop.render", stand_in)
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
        "Notes\n=====\n\nkept\n",
        "Notes\n-----\n\nkept\n",
        "Notes in\ntwo lines\n---\n\nkept\n",
        "Notes\r\n=====\r\n\r\nkept\r\n",
    ],
    ids=["level one", "underlined level one", "underlined level two", "two underlined lines", "underlined with crlf"],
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
        "<!--\n```\n-->\n",
        "- item\n---\n",
        "> quote\n---\n",
        f"{TABLE}\n| --- | --- | --- |\n| block | changed | - |\n---\n",
        "- item\n\n  ## In a list item\n\n> ## In a quote\n",
    ],
    ids=[
        "fence on a list marker",
        "fence line in a comment",
        "rule below a list",
        "rule below a quote",
        "rule below a table",
        "headings in a list item and a quote",
    ],
)
def test_the_whole_section_is_replaced_and_the_text_around_it_is_kept_whatever_blocks_they_hold(old: str):
    before = f"Text\n\n{old}\n"
    after = f"## Proof\n\n{old}"

    once = replace_renders_section(f"{before}## Renders\n\n{old}\nold\n\n{after}", SECTION)

    assert once == f"{before}{SECTION}\n\n{after}"
    assert replace_renders_section(once, SECTION) == once


def test_a_section_whose_heading_has_closing_number_signs_is_replaced():
    assert replace_renders_section("Text\n\n## Renders ##\n\nold\n", SECTION) == f"Text\n\n{SECTION}\n"


@pytest.mark.parametrize(
    "body",
    [
        "",
        "Text",
        "Text\n\n### Renders\n\nof another level\n",
        "# Renders\n\nof another level\n",
        "Renders\n===\n\nof another level\n",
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


def test_a_lone_carriage_return_before_the_section_is_kept_and_does_not_move_the_section():
    before = "Text in\rtwo lines\n\n"
    after = "## Proof\n"

    replaced = replace_renders_section(f"{before}## Renders\n\nold\n\n{after}", SECTION)

    assert replaced == f"{before}{SECTION}\n\n{after}"


@pytest.mark.parametrize(("fence", "inner"), [("```", "~~~"), ("~~~~", "~~~")])
def test_heading_like_lines_in_a_fenced_code_block_neither_start_nor_end_the_section(fence: str, inner: str):
    before = f"{fence}md\n{inner}\n## Renders\n{fence}\n\n"
    after = "## Proof\n"
    old = f"## Renders\n\n{fence}\n{inner}\n## Not a heading\n{fence}\n\nold\n\n"

    assert replace_renders_section(before + old + after, SECTION) == f"{before}{SECTION}\n\n{after}"


def test_the_section_references_each_image_by_a_path_that_markdown_can_hold():
    image = "build/demo/50% (wide) #2/renders/block.compare.png"

    section = renders_section([compared_run(image)])

    [reference] = re.findall(r"^!\[.*\]\((.*)\)$", section, flags=re.MULTILINE)
    assert not re.search(r"[\s()#]", reference)
    assert unquote(reference) == image


def test_what_gh_reports_is_shown_when_the_pull_request_cannot_be_viewed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    install_stand_ins(monkeypatch, gh=FakeGh(failing="pr view"))

    with pytest.raises(WorkshopError, match=FakeGh.error):
        find_pull_request_number(tmp_path, 14)


def test_a_renders_section_with_an_open_code_block_is_replaced(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    gh = FakeGh("Text\n\n## Renders\n\n```\nold\n")
    install_stand_ins(monkeypatch, gh=gh)

    write_renders_section(tmp_path, find_pull_request_number(tmp_path, 14), [compared_run()])

    assert gh.body == f"Text\n\n## Renders\n\n{TABLE}\n"


def test_what_gh_reports_is_shown_when_the_edit_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    install_stand_ins(monkeypatch, gh=FakeGh(failing="pr edit"))

    with pytest.raises(WorkshopError, match=FakeGh.error):
        write_renders_section(tmp_path, 14, [compared_run("block.compare.png")])


def test_a_comparison_with_more_images_than_gh_attaches_leaves_the_pull_request_as_it_is(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    gh = FakeGh("Text")
    install_stand_ins(monkeypatch, gh=gh)
    images = [f"part{index}.compare.png" for index in range(51)]

    with pytest.raises(WorkshopError):
        write_renders_section(tmp_path, 14, [compared_run(*images[:25]), compared_run(*images[25:])])
    assert gh.body == "Text"

    write_renders_section(tmp_path, 14, [compared_run(*images[:25]), compared_run(*images[25:50])])
    assert gh.attached == images[:50]


@pytest.mark.parametrize(
    "arguments", [["demo", "--pr"], ["demo", "--pr", "14"], ["demo", "--against", "main", "--pr=x"]]
)
def test_a_pr_option_without_a_ref_or_with_a_wrong_number_is_refused_before_the_renderer_loads(
    monkeypatch: pytest.MonkeyPatch, arguments: list[str]
):
    # Importing the module raises an ImportError then, which the command does not turn into a message.
    monkeypatch.setitem(sys.modules, "workshop.render", None)

    result = CliRunner().invoke(app, ["render", *arguments])

    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit)


@pytest.mark.parametrize(
    ("arguments", "selection"),
    [
        (["--pr", "demo"], "pr view --json"),
        (["demo", "--pr"], "pr view --json"),
        (["--pr", "14", "demo"], "pr view 14 --json"),
        (["demo", "--pr=14"], "pr view 14 --json"),
    ],
)
def test_the_pr_option_takes_a_number_but_never_the_project_name(
    rendered_projects: list[str],
    add_demo: AddDemo,
    monkeypatch: pytest.MonkeyPatch,
    arguments: list[str],
    selection: str,
):
    add_demo("")
    gh = FakeGh()
    install_stand_ins(monkeypatch, gh=gh)

    result = CliRunner().invoke(app, ["render", "--against", "main", *arguments])

    assert result.exit_code == 0, result.output
    assert rendered_projects == ["demo"]
    first_view = next(command for command in gh.commands if command.startswith("pr view"))
    assert first_view.startswith(selection)


def test_every_gh_command_runs_in_the_repository_root_when_the_user_is_in_a_subfolder(
    rendered_projects: list[str], repository: Path, add_demo: AddDemo, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.chdir(add_demo(""))
    gh = FakeGh()
    install_stand_ins(monkeypatch, gh=gh)

    result = CliRunner().invoke(app, ["render", "demo", "--against", "main", "--pr"])

    assert result.exit_code == 0, result.output
    assert rendered_projects == ["demo"]
    assert set(gh.folders) == {repository.resolve()}


@pytest.mark.usefixtures("rendered_projects")
def test_an_edit_of_the_description_during_the_render_is_kept(add_demo: AddDemo, monkeypatch: pytest.MonkeyPatch):
    add_demo("")
    gh = FakeGh("Text\n\n## Renders\n\nAn earlier table\n")
    install_stand_ins(monkeypatch, gh=gh)

    def edit_description(*_: object) -> list[object]:
        gh.body = gh.body.replace("Text", "Edited text")
        return []

    monkeypatch.setattr(sys.modules["workshop.render"], "render_runs", edit_description)

    result = CliRunner().invoke(app, ["render", "demo", "--against", "main", "--pr"])

    assert result.exit_code == 0, result.output
    assert gh.body == "Edited text\n\n## Renders\n"


OPEN_BLOCKS = pytest.mark.parametrize(
    "body",
    ["Text\n\n```sh\nuv sync\n", "Text\n\n<!-- A note\n"],
    ids=["code fence", "comment"],
)


@OPEN_BLOCKS
def test_a_description_that_ends_in_an_open_block_is_refused_before_rendering_and_stays_as_it_is(
    rendered_projects: list[str], add_demo: AddDemo, monkeypatch: pytest.MonkeyPatch, body: str
):
    add_demo("")
    gh = FakeGh(body)
    install_stand_ins(monkeypatch, gh=gh)

    result = CliRunner().invoke(app, ["render", "demo", "--against", "main", "--pr"])

    assert result.exit_code == 1
    assert "pull request 14" in result.output
    assert rendered_projects == []
    assert gh.body == body


@OPEN_BLOCKS
def test_a_description_that_gets_an_open_block_during_the_render_stays_as_it_is(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, body: str
):
    gh = FakeGh("Text")
    install_stand_ins(monkeypatch, gh=gh)
    number = find_pull_request_number(tmp_path, None)
    gh.body = body

    with pytest.raises(WorkshopError):
        write_renders_section(tmp_path, number, [compared_run()])

    assert gh.body == body


def test_nothing_is_rendered_when_gh_is_not_logged_in(
    rendered_projects: list[str], add_demo: AddDemo, monkeypatch: pytest.MonkeyPatch
):
    add_demo("")
    install_stand_ins(monkeypatch, gh=FakeGh(failing="auth status"))

    result = CliRunner().invoke(app, ["render", "demo", "--against", "main", "--pr"])

    assert result.exit_code == 1
    assert FakeGh.error in result.output
    assert rendered_projects == []


def test_nothing_is_rendered_when_gh_cannot_attach_files(
    rendered_projects: list[str], add_demo: AddDemo, monkeypatch: pytest.MonkeyPatch
):
    add_demo("")
    gh = FakeGh(version="2.98.1")
    install_stand_ins(monkeypatch, gh=gh)

    result = CliRunner().invoke(app, ["render", "demo", "--against", "main", "--pr"])

    assert result.exit_code == 1
    assert rendered_projects == []
    assert not any(command.startswith("pr edit") for command in gh.commands)


@pytest.mark.parametrize("state", ["CLOSED", "MERGED"])
@pytest.mark.parametrize("option", ["--pr", "--pr=14"])
def test_a_pull_request_that_is_not_open_is_refused_before_rendering_and_stays_as_it_is(
    rendered_projects: list[str], add_demo: AddDemo, monkeypatch: pytest.MonkeyPatch, option: str, state: str
):
    add_demo("")
    gh = FakeGh("Text", state=state)
    install_stand_ins(monkeypatch, gh=gh)

    result = CliRunner().invoke(app, ["render", "demo", "--against", "main", option])

    assert result.exit_code == 1
    assert "pull request 14" in result.output
    assert rendered_projects == []
    assert gh.body == "Text"
