import importlib
import sys
from collections.abc import Sequence
from pathlib import Path
from types import SimpleNamespace

import pytest
from conftest import AddDemo, FakeGh, install_stand_ins
from typer.testing import CliRunner

from workshop.cli import app
from workshop.project import Run
from workshop.pull_request import replace_renders_section

SECTION = "## Renders\n\nThe new table"


@pytest.fixture
def rendered_projects(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The names of the projects that the render command renders, with stand-ins for the modules it imports.

    Request it before the repository fixture, which replaces sys.modules with a copy that imports do not read.
    """
    # The command imports this module, and numpy in it cannot load a second time from the copy.
    importlib.import_module("workshop.build")
    names: list[str] = []

    def render_runs(_repository: Path, runs: Sequence[Run], *_: object) -> list[object]:
        names.extend(run.project.settings.name for run in runs)
        return []

    stand_ins = {
        "comparison": SimpleNamespace(markdown_table=lambda _comparisons, _views: ""),
        "drawing": SimpleNamespace(parse_views=lambda _text: ["iso"], prepare_renderer=lambda: None),
        "run": SimpleNamespace(render_runs=render_runs),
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


@pytest.mark.parametrize(
    "arguments", [["demo", "--pr"], ["demo", "--pr", "14"], ["demo", "--against", "main", "--pr=x"]]
)
def test_a_pr_option_without_a_ref_or_with_a_wrong_number_is_refused_before_the_renderer_loads(
    monkeypatch: pytest.MonkeyPatch, arguments: list[str]
):
    # Importing these modules raises an ImportError then, which the command does not turn into a message. Blocking only
    # the package would not block a module that is already loaded.
    for module in ("workshop.render", "workshop.render.comparison", "workshop.render.drawing", "workshop.render.run"):
        monkeypatch.setitem(sys.modules, module, None)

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


@pytest.mark.usefixtures("rendered_projects")
def test_an_edit_of_the_description_during_the_render_is_kept(add_demo: AddDemo, monkeypatch: pytest.MonkeyPatch):
    add_demo("")
    gh = FakeGh("Text\n\n## Renders\n\nAn earlier table\n")
    install_stand_ins(monkeypatch, gh=gh)

    def edit_description(*_: object) -> list[object]:
        gh.body = gh.body.replace("Text", "Edited text")
        return []

    monkeypatch.setattr(sys.modules["workshop.render.run"], "render_runs", edit_description)

    result = CliRunner().invoke(app, ["render", "demo", "--against", "main", "--pr"])

    assert result.exit_code == 0, result.output
    assert gh.body == "Edited text\n\n## Renders\n"


@pytest.mark.parametrize(
    "body",
    ["Text\n\n```sh\nuv sync\n", "Text\n\n<!-- A note\n"],
    ids=["code fence", "comment"],
)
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


def test_a_pull_request_that_is_not_open_is_refused_before_rendering_and_stays_as_it_is(
    rendered_projects: list[str], add_demo: AddDemo, monkeypatch: pytest.MonkeyPatch
):
    add_demo("")
    gh = FakeGh("Text", state="MERGED")
    install_stand_ins(monkeypatch, gh=gh)

    result = CliRunner().invoke(app, ["render", "demo", "--against", "main", "--pr=14"])

    assert result.exit_code == 1
    assert "pull request 14" in result.output
    assert rendered_projects == []
    assert gh.body == "Text"
