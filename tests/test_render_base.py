import subprocess
from pathlib import Path

import pytest
from conftest import LABELLED_BLOCK, AddDemo, RunWorkshop, import_render
from render_helper import RENDER_MARKS, notices, table_statuses, use_base_folder

comparison_module = import_render("comparison")

pytestmark = RENDER_MARKS


def git(folder: Path, *arguments: str) -> None:
    identity = ["-c", "user.name=test", "-c", "user.email=test@localhost", "-c", "commit.gpgsign=false"]
    subprocess.run(["git", "-C", str(folder), *identity, *arguments], capture_output=True, check=True)


def commit_repository(repository: Path) -> None:
    """Creates a git repository in the folder and commits every file in it."""
    git(repository, "init", "--quiet")
    git(repository, "add", "--all")
    git(repository, "commit", "--quiet", "--message", "base")


def test_a_comparison_with_a_ref_that_does_not_exist_fails_and_writes_nothing(
    repository: Path, add_demo: AddDemo, run: RunWorkshop
):
    add_demo(LABELLED_BLOCK)
    commit_repository(repository)

    result = run("render", "demo", "--views", "iso", "--against", "missing")

    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit)
    assert "--against" in result.stderr
    assert not (repository / "build").exists()


def test_a_project_that_the_base_does_not_have_is_reported_as_added(
    repository: Path,
    add_demo: AddDemo,
    tmp_path_factory: pytest.TempPathFactory,
    monkeypatch: pytest.MonkeyPatch,
    run: RunWorkshop,
):
    add_demo(LABELLED_BLOCK)
    base = tmp_path_factory.mktemp("base")
    use_base_folder(monkeypatch, base)

    result = run("render", "demo", "--views", "iso", "--against", "main")

    assert result.exit_code == 0, result.output
    assert table_statuses(result.stdout) == dict.fromkeys(["block", "assembly"], comparison_module.Status.ADDED)
    renders = {file.name for file in (repository / "build/demo/renders").iterdir()}
    assert {"block.compare.png", "assembly.compare.png"} <= renders
    [notice] = notices(result.stderr)
    assert "projects/demo" in notice
