from pathlib import Path

import pytest
from conftest import FakeGh, install_stand_ins

from workshop.error import WorkshopError
from workshop.gh import check_gh, run_gh

MIN_VERSION = (2, 99, 0)


@pytest.mark.parametrize("version", ["2.99.0", "2.108.0", "3.0.0"])
def test_a_gh_of_the_minimum_version_or_later_is_accepted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, version: str
):
    install_stand_ins(monkeypatch, gh=FakeGh(version=version))

    check_gh(tmp_path, MIN_VERSION)


@pytest.mark.parametrize("version", ["2.98.1", "1.200.0", "DEV"])
def test_a_gh_that_is_too_old_or_has_no_readable_version_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, version: str
):
    install_stand_ins(monkeypatch, gh=FakeGh(version=version))

    with pytest.raises(WorkshopError):
        check_gh(tmp_path, MIN_VERSION)


def test_a_missing_gh_is_reported(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("PATH", str(tmp_path))

    with pytest.raises(WorkshopError):
        check_gh(tmp_path, MIN_VERSION)


@pytest.mark.parametrize("failing", ["--version", "auth status --active"])
def test_what_gh_reports_is_shown_when_it_is_not_ready(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failing: str):
    install_stand_ins(monkeypatch, gh=FakeGh(failing=failing))

    with pytest.raises(WorkshopError, match=FakeGh.error):
        check_gh(tmp_path, MIN_VERSION)


def test_gh_gets_the_environment_without_the_variables_that_force_colour(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    gh = FakeGh()
    install_stand_ins(monkeypatch, gh=gh)
    monkeypatch.setenv("CLICOLOR_FORCE", "1")
    monkeypatch.setenv("GH_FORCE_TTY", "100%")
    monkeypatch.setenv("UNRELATED_VARIABLE", "kept")

    run_gh(tmp_path, "pr", "view", advice="advice")

    [environment] = gh.environments
    assert not environment.keys() & {"CLICOLOR_FORCE", "GH_FORCE_TTY"}
    assert environment["UNRELATED_VARIABLE"] == "kept"
