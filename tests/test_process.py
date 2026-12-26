import re
import sys
from pathlib import Path

import pytest

from workshop.error import WorkshopError
from workshop.process import command_output


def python_output(folder: Path, code: str) -> str:
    return command_output(folder, sys.executable, "-c", code, advice="advice", install_advice="install advice")


def test_a_missing_program_is_reported(tmp_path: Path):
    with pytest.raises(WorkshopError, match="no-such-program"):
        command_output(tmp_path, "no-such-program", advice="advice", install_advice="install advice")


@pytest.mark.parametrize("name", ["missing", "notes.txt"], ids=["missing", "file"])
def test_a_working_folder_that_cannot_be_used_is_reported(tmp_path: Path, name: str):
    (tmp_path / "notes.txt").write_text("Hello")

    with pytest.raises(WorkshopError, match=re.escape(str(tmp_path / name))):
        python_output(tmp_path / name, "")


def test_a_missing_program_is_reported_when_a_folder_on_the_path_cannot_be_searched(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    folder = tmp_path / "locked"
    folder.mkdir(mode=0o000)
    monkeypatch.setenv("PATH", str(folder))
    try:
        with pytest.raises(WorkshopError, match="no-such-program"):
            command_output(tmp_path, "no-such-program", advice="advice", install_advice="install advice")
    finally:
        folder.chmod(0o700)


def test_what_a_failing_program_writes_to_standard_error_is_shown(tmp_path: Path):
    with pytest.raises(WorkshopError, match="the program reports a problem"):
        python_output(tmp_path, "import sys; sys.exit('the program reports a problem')")


def test_a_failure_with_standard_error_that_is_not_utf_8_is_reported(tmp_path: Path):
    with pytest.raises(WorkshopError):
        python_output(tmp_path, r"import sys; sys.stderr.buffer.write(b'caf\xe9'); sys.exit(1)")


def test_output_arrives_with_its_spaces_and_line_endings(tmp_path: Path):
    output = python_output(tmp_path, r"import sys; sys.stdout.buffer.write(' ä\r\nb\rc\0 \n'.encode())")

    assert output == " ä\r\nb\rc\0 \n"
