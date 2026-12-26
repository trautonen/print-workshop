import subprocess
from pathlib import Path

import pytest
from build123d import Box
from conftest import (
    DEMO_SETTINGS,
    LABELLED_BLOCK,
    PRINTER,
    AddDemo,
    DemoWithBase,
    import_render,
    install_stand_ins,
    write_wide_printer,
)
from render_helper import (
    RENDER_MARKS,
    BuildRecorder,
    UnsuccessfulBuild,
    block_model,
    fake_build_process,
    notices,
    run,
    table_statuses,
    use_base_folder,
)

from workshop.build import output_folder
from workshop.error import WorkshopError
from workshop.model import Model, Part
from workshop.printer import printer_for
from workshop.project import Run

base_module = import_render("base")
comparison_module = import_render("comparison")
run_module = import_render("run")

pytestmark = RENDER_MARKS


def git(folder: Path, *arguments: str) -> str:
    identity = ["-c", "user.name=test", "-c", "user.email=test@localhost", "-c", "commit.gpgsign=false"]
    process = subprocess.run(
        ["git", "-C", str(folder), *identity, *arguments], capture_output=True, text=True, check=True
    )
    return process.stdout.strip()


def worktrees(repository: Path) -> list[str]:
    """The folders of the worktrees that git has on record, starting with the repository itself."""
    lines = git(repository, "worktree", "list", "--porcelain").splitlines()
    return [line.removeprefix("worktree ") for line in lines if line.startswith("worktree ")]


def commit_repository(repository: Path) -> None:
    """Creates a git repository in the folder and commits every file in it."""
    git(repository, "init", "--quiet")
    git(repository, "add", "--all")
    git(repository, "commit", "--quiet", "--message", "base")


def test_base_checkout_holds_the_ref_and_is_removed_with_its_untracked_files(repository: Path):
    (repository / "tracked.txt").write_text("base")
    commit_repository(repository)
    git(repository, "tag", "base")
    (repository / "tracked.txt").write_text("head")
    git(repository, "commit", "--quiet", "--all", "--message", "head")

    with base_module.base_checkout(repository, "base") as folder:
        assert (folder / "tracked.txt").read_text() == "base"
        (folder / "build").mkdir()
        (folder / "build/assembly.step").write_text("")
        (folder / ".venv").mkdir()
        (folder / ".venv/marker").write_text("")

    assert not folder.exists()
    assert worktrees(repository) == [str(repository.resolve())]


def test_base_checkout_is_removed_when_the_comparison_fails(repository: Path):
    commit_repository(repository)

    with pytest.raises(WorkshopError, match="the build failed"), base_module.base_checkout(repository, "HEAD"):
        raise WorkshopError("the build failed")

    assert worktrees(repository) == [str(repository.resolve())]


def test_a_failed_removal_of_the_base_checkout_keeps_the_error_of_the_comparison(repository: Path):
    commit_repository(repository)

    with (
        pytest.raises(WorkshopError, match="the build failed"),
        base_module.base_checkout(repository, "HEAD") as folder,
    ):
        # git refuses to remove a locked worktree with one --force.
        git(repository, "worktree", "lock", str(folder))
        raise WorkshopError("the build failed")


def test_base_checkout_keeps_the_record_of_a_worktree_whose_folder_is_moved_away(repository: Path):
    root = repository.resolve()
    commit_repository(root)
    git(root, "worktree", "add", "--quiet", "--detach", str(root / "other"))
    (root / "other").rename(root / "moved")

    with base_module.base_checkout(root, "HEAD"):
        pass

    assert str(root / "other") in worktrees(root)


def test_a_comparison_with_a_ref_that_does_not_exist_fails_and_writes_nothing(repository: Path, add_demo: AddDemo):
    add_demo(LABELLED_BLOCK)
    commit_repository(repository)

    result = run("render", "demo", "--views", "iso", "--against", "missing")

    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit)
    assert "--against" in result.stderr
    assert not (repository / "build").exists()


def test_a_comparison_in_a_folder_without_git_fails_without_blaming_the_ref(repository: Path, add_demo: AddDemo):
    add_demo(LABELLED_BLOCK)

    result = run("render", "demo", "--views", "iso", "--against", "main")

    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit)
    assert result.stderr
    assert "--against" not in result.stderr
    assert not (repository / "build").exists()


def test_a_missing_git_is_reported(repository: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("PATH", str(repository))

    with pytest.raises(WorkshopError), base_module.base_checkout(repository, "main"):
        pass


def test_a_missing_uv_is_reported(demo_with_base: DemoWithBase, monkeypatch: pytest.MonkeyPatch):
    root, project, base = demo_with_base
    use_base_folder(monkeypatch, base)
    monkeypatch.setenv("PATH", str(root))

    with pytest.raises(WorkshopError):
        list(run_module.render_runs(root, [Run(project)], ["iso"], "main"))


def test_a_project_that_the_base_does_not_have_is_reported_as_added(
    repository: Path, add_demo: AddDemo, tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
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


def test_a_project_with_another_name_in_the_base_is_reported_as_added_with_a_notice(
    demo_with_base: DemoWithBase, monkeypatch: pytest.MonkeyPatch
):
    _, project, base = demo_with_base
    settings_file = base / "projects/demo/project.toml"
    settings_file.write_text(settings_file.read_text().replace('name = "demo"', 'name = "earlier-demo"'))
    recorder = BuildRecorder()
    use_base_folder(monkeypatch, base)
    install_stand_ins(monkeypatch, uv=fake_build_process(project, recorder=recorder))

    result = run("render", "demo", "--views", "iso", "--against", "main")

    assert result.exit_code == 0, result.output
    assert table_statuses(result.stdout) == dict.fromkeys(["block", "assembly"], comparison_module.Status.ADDED)
    [notice] = notices(result.stderr)
    assert "earlier-demo" in notice
    assert recorder.commands == []


def test_a_project_that_takes_a_config_file_only_in_the_base_is_reported_as_added_with_a_notice(
    demo_with_base: DemoWithBase, monkeypatch: pytest.MonkeyPatch
):
    _, project, base = demo_with_base
    settings_file = base / "projects/demo/project.toml"
    settings_file.write_text(settings_file.read_text() + 'config = "demo:Size"\n')
    recorder = BuildRecorder()
    use_base_folder(monkeypatch, base)
    install_stand_ins(monkeypatch, uv=fake_build_process(project, recorder=recorder))

    result = run("render", "demo", "--views", "iso", "--against", "main")

    assert result.exit_code == 0, result.output
    assert table_statuses(result.stdout) == dict.fromkeys(["block", "assembly"], comparison_module.Status.ADDED)
    assert len(notices(result.stderr)) == 1
    assert recorder.commands == []


@pytest.mark.parametrize("config_file_in_repository", [True, False])
def test_a_project_that_takes_a_config_file_only_in_the_working_tree_is_reported_as_added_with_a_notice(
    sized_demo_with_base: DemoWithBase,
    tmp_path_factory: pytest.TempPathFactory,
    monkeypatch: pytest.MonkeyPatch,
    config_file_in_repository: bool,
):
    _, project, base = sized_demo_with_base
    settings_file = base / "projects/demo/project.toml"
    settings_file.write_text(settings_file.read_text().replace('config = "demo:Size"\n', ""))
    folder = project.folder / "examples" if config_file_in_repository else tmp_path_factory.mktemp("configs")
    config_file = folder / "new.toml"
    config_file.write_text("width = 30\n")
    recorder = BuildRecorder()
    use_base_folder(monkeypatch, base)
    install_stand_ins(monkeypatch, uv=fake_build_process(project, recorder=recorder))

    result = run("render", "demo", "--config", str(config_file), "--views", "iso", "--against", "main")

    assert result.exit_code == 0, result.output
    assert table_statuses(result.stdout) == dict.fromkeys(["block", "assembly"], comparison_module.Status.ADDED)
    [notice] = notices(result.stderr)
    assert "new.toml" not in notice
    assert recorder.commands == []


@pytest.mark.parametrize(
    "settings",
    [
        "name = \n",
        DEMO_SETTINGS.replace('name = "demo"', "name = 1"),
        DEMO_SETTINGS + "config = 1\n",
        DEMO_SETTINGS + 'config = "demo:Size"\nunknown_field = 1\n',
    ],
)
def test_base_settings_that_the_working_tree_rejects_are_left_to_the_base_build(
    demo_with_base: DemoWithBase, monkeypatch: pytest.MonkeyPatch, settings: str
):
    _, project, base = demo_with_base
    (base / "projects/demo/project.toml").write_text(settings)
    recorder = BuildRecorder()
    use_base_folder(monkeypatch, base)
    install_stand_ins(
        monkeypatch, uv=fake_build_process(project, unsuccessful_build=UnsuccessfulBuild(), recorder=recorder)
    )

    result = run("render", "demo", "--views", "iso", "--against", "main")

    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit)
    assert len(recorder.commands) == 1


@pytest.mark.parametrize(
    "settings",
    [
        "name = \n",
        DEMO_SETTINGS + "unknown_field = 1\n",
    ],
)
def test_base_settings_that_the_working_tree_rejects_are_left_to_the_base_build_of_a_run_with_a_config_file(
    sized_demo_with_base: DemoWithBase, monkeypatch: pytest.MonkeyPatch, settings: str
):
    _, project, base = sized_demo_with_base
    config_file = "projects/demo/examples/small.toml"
    (base / "projects/demo/project.toml").write_text(settings)
    recorder = BuildRecorder()
    use_base_folder(monkeypatch, base)
    install_stand_ins(
        monkeypatch, uv=fake_build_process(project, unsuccessful_build=UnsuccessfulBuild(), recorder=recorder)
    )

    result = run("render", "demo", "--config", config_file, "--views", "iso", "--against", "main")

    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit)
    assert result.stdout == ""
    [command] = recorder.commands
    assert command[command.index("--config") + 1] == str(base / config_file)


def test_a_run_whose_config_file_the_base_lacks_is_reported_as_added_with_a_notice(
    sized_demo_with_base: DemoWithBase, monkeypatch: pytest.MonkeyPatch
):
    root, project, base = sized_demo_with_base
    config_file = "projects/demo/examples/new.toml"
    (root / config_file).write_text("width = 30\n")
    recorder = BuildRecorder()
    use_base_folder(monkeypatch, base)
    install_stand_ins(monkeypatch, uv=fake_build_process(project, recorder=recorder))

    result = run("render", "demo", "--config", config_file, "--views", "iso", "--against", "main")

    assert result.exit_code == 0, result.output
    assert table_statuses(result.stdout) == dict.fromkeys(["block", "assembly"], comparison_module.Status.ADDED)
    [notice] = notices(result.stderr)
    assert config_file in notice
    assert recorder.commands == []


def test_both_sides_of_a_comparison_are_built_with_their_own_copy_of_the_config_file(
    sized_demo_with_base: DemoWithBase, monkeypatch: pytest.MonkeyPatch
):
    root, project, base = sized_demo_with_base
    config_file = "projects/demo/examples/small.toml"
    recorder = BuildRecorder()
    fake = fake_build_process(project, model=Model(parts=[Part("block", Box(30, 10, 5))]), recorder=recorder)
    use_base_folder(monkeypatch, base)
    install_stand_ins(monkeypatch, uv=fake)

    result = run("render", "demo", "--config", config_file, "--views", "iso", "--against", "main")

    assert result.exit_code == 0, result.output
    assert (root / "build/demo/small/renders/block.iso.png").is_file()
    assert table_statuses(result.stdout)["block"] == comparison_module.Status.UNCHANGED
    [command] = recorder.commands
    assert command[command.index("--config") + 1] == str(base / config_file)


def test_both_sides_of_a_comparison_are_built_with_the_same_config_file_from_outside_the_repository(
    sized_demo_with_base: DemoWithBase,
    tmp_path_factory: pytest.TempPathFactory,
    monkeypatch: pytest.MonkeyPatch,
):
    _, project, base = sized_demo_with_base
    config_file = tmp_path_factory.mktemp("configs").resolve() / "outside.toml"
    config_file.write_text("width = 30\n")
    recorder = BuildRecorder()
    fake = fake_build_process(project, model=Model(parts=[Part("block", Box(30, 10, 5))]), recorder=recorder)
    use_base_folder(monkeypatch, base)
    install_stand_ins(monkeypatch, uv=fake)

    result = run("render", "demo", "--config", str(config_file), "--views", "iso", "--against", "main")

    assert result.exit_code == 0, result.output
    assert table_statuses(result.stdout)["block"] == comparison_module.Status.UNCHANGED
    [command] = recorder.commands
    assert command[command.index("--config") + 1] == str(config_file)


def test_base_build_fails_when_it_writes_no_assembly(demo_with_base: DemoWithBase, monkeypatch: pytest.MonkeyPatch):
    root, project, base = demo_with_base
    fake = fake_build_process(project, unsuccessful_build=UnsuccessfulBuild(["block.step"]))
    install_stand_ins(monkeypatch, uv=fake)

    with pytest.raises(WorkshopError):
        base_module.build_base(root, base_module.ComparisonBase(base, "main"), Run(project))


@pytest.mark.parametrize("names_config_file", [True, False])
def test_a_base_build_that_rejects_a_config_file_from_outside_the_repository_is_reported_as_such(
    sized_demo_with_base: DemoWithBase,
    tmp_path_factory: pytest.TempPathFactory,
    monkeypatch: pytest.MonkeyPatch,
    names_config_file: bool,
):
    root, project, base = sized_demo_with_base
    config_file = tmp_path_factory.mktemp("configs").resolve() / "outside.toml"
    config_file.write_text("width = 30\n")
    stderr = f"{config_file}: width: it is unknown" if names_config_file else "the build failed"
    fake = fake_build_process(project, unsuccessful_build=UnsuccessfulBuild(standard_error=stderr))
    install_stand_ins(monkeypatch, uv=fake)

    with pytest.raises(WorkshopError) as raised:
        base_module.build_base(root, base_module.ComparisonBase(base, "main"), Run(project, config_file))

    first_line = str(raised.value).splitlines()[0]
    assert (str(config_file) in first_line) == names_config_file
    assert stderr in str(raised.value)


def test_a_base_build_that_rejects_a_config_file_of_the_repository_is_reported_as_a_failed_build(
    sized_demo_with_base: DemoWithBase, monkeypatch: pytest.MonkeyPatch
):
    root, project, base = sized_demo_with_base
    config_file = "projects/demo/examples/small.toml"
    stderr = f"{base / config_file}: width: it is unknown"
    fake = fake_build_process(project, unsuccessful_build=UnsuccessfulBuild(standard_error=stderr))
    install_stand_ins(monkeypatch, uv=fake)

    with pytest.raises(WorkshopError) as raised:
        base_module.build_base(root, base_module.ComparisonBase(base, "main"), Run(project, root / config_file))

    first_line = str(raised.value).splitlines()[0]
    assert str(base / config_file) not in first_line
    assert stderr in str(raised.value)


def test_base_build_that_exits_1_but_wrote_its_files_is_used(
    demo_with_base: DemoWithBase, monkeypatch: pytest.MonkeyPatch
):
    root, project, base = demo_with_base
    fake = fake_build_process(project, unsuccessful_build=UnsuccessfulBuild(["block.step", "assembly.step"]))
    install_stand_ins(monkeypatch, uv=fake)

    folder = base_module.build_base(root, base_module.ComparisonBase(base, "main"), Run(project))

    assert folder == output_folder(base, Run(project))


def test_commands_in_the_base_do_not_get_the_python_environment_of_the_working_tree(
    demo_with_base: DemoWithBase, monkeypatch: pytest.MonkeyPatch
):
    root, project, base = demo_with_base
    monkeypatch.setenv("VIRTUAL_ENV", "/working-tree/.venv")
    monkeypatch.setenv("UV_PROJECT_ENVIRONMENT", "/working-tree/.venv")
    monkeypatch.setenv("UNRELATED", "kept")
    recorder = BuildRecorder()
    fake = fake_build_process(project, model=block_model(5), recorder=recorder)
    use_base_folder(monkeypatch, base)
    install_stand_ins(monkeypatch, uv=fake)

    list(run_module.render_runs(root, [Run(project)], ["iso"], "main"))

    [environment] = recorder.environments
    assert environment["UNRELATED"] == "kept"
    assert not {"VIRTUAL_ENV", "UV_PROJECT_ENVIRONMENT"} & environment.keys()


@pytest.mark.parametrize("settings_folder", [".", "projects/demo"])
def test_the_base_build_gets_the_printer_of_the_untracked_local_settings(
    demo_with_base: DemoWithBase, monkeypatch: pytest.MonkeyPatch, settings_folder: str
):
    root, project, base = demo_with_base
    write_wide_printer(root)
    (root / settings_folder / "settings.local.toml").write_text('printer = "wide"\n')
    recorder = BuildRecorder(printers=[])
    install_stand_ins(monkeypatch, uv=fake_build_process(project, model=block_model(5), recorder=recorder))

    base_module.build_base(root, base_module.ComparisonBase(base, "main"), Run(project))

    assert [printer.plate.width for printer in recorder.printers or []] == [300]


def test_the_base_build_finds_a_printer_that_only_the_working_tree_has(
    demo_with_base: DemoWithBase, monkeypatch: pytest.MonkeyPatch
):
    root, project, base = demo_with_base
    write_wide_printer(root)
    recorder = BuildRecorder(printers=[])
    fake = fake_build_process(project, model=block_model(5), recorder=recorder)
    use_base_folder(monkeypatch, base)
    install_stand_ins(monkeypatch, uv=fake)

    result = run("render", "demo", "--views", "iso", "--against", "main", "--printer", "wide")

    assert result.exit_code == 0, result.output
    assert [printer.plate.width for printer in recorder.printers or []] == [300]


def test_a_printer_that_the_base_has_keeps_its_own_values(
    demo_with_base: DemoWithBase, monkeypatch: pytest.MonkeyPatch
):
    root, project, base = demo_with_base
    write_wide_printer(root)
    (base / "printers").mkdir()
    (base / "printers/wide.toml").write_text(PRINTER.replace("200", "250"))
    install_stand_ins(monkeypatch, uv=fake_build_process(project, model=block_model(5)))

    base_module.build_base(root, base_module.ComparisonBase(base, "main"), Run(project))

    assert printer_for(base, base / "projects/demo", "wide").plate.width == 250
