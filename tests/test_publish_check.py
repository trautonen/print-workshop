import io
import os
import subprocess
import sys
import zipfile
from collections.abc import Callable
from pathlib import Path

import pytest
from PIL import ExifTags, Image
from typer.testing import CliRunner

from workshop.cli import app
from workshop.publish_check import Rule, repository_findings

HOME_PATH = "/".join(["", "Users", "someone", "file.txt"])
EMAIL = "@".join(["someone", "private-mail.fi"])
MODEL_ENTRY = "3D/3dmodel.model"

AddFile = Callable[[str, str | bytes], None]


@pytest.fixture
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    # Git sets these for hooks. Inherited here, they would point the test's git commands at this repository.
    for name in [name for name in os.environ if name.startswith("GIT_")]:
        monkeypatch.delenv(name)
    subprocess.run(["git", "init", "--quiet", str(tmp_path)], check=True)
    return tmp_path


@pytest.fixture
def add(root: Path) -> AddFile:
    def add_file(name: str, content: str | bytes) -> None:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content.encode() if isinstance(content, str) else content)
        subprocess.run(["git", "-C", str(root), "add", "--force", name], check=True)

    return add_file


def rules(root: Path) -> set[tuple[str, Rule]]:
    return {(finding.path, finding.rule) for finding in repository_findings(root)}


def photo(*, with_location: bool) -> bytes:
    image = Image.new("RGB", (8, 8))
    exif = image.getexif()
    exif[ExifTags.Base.Make] = "Camera"
    if with_location:
        exif.get_ifd(ExifTags.IFD.GPSInfo)[ExifTags.GPS.GPSLatitudeRef] = "N"
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", exif=exif)
    return buffer.getvalue()


def project_3mf(entries: dict[str, str | bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, content in entries.items():
            archive.writestr(name, content)
    return buffer.getvalue()


def test_clean_repository_has_no_findings(root: Path, add: AddFile):
    add("README.md", "git@github.com:owner/name.git\nname@users.noreply.github.com\nsomeone@example.com\n")
    assert repository_findings(root) == []


@pytest.mark.parametrize("text", [HOME_PATH, HOME_PATH.replace("Users", "home"), "C:" + HOME_PATH.replace("/", "\\")])
def test_home_path_is_reported_with_its_line(root: Path, add: AddFile, text: str):
    add("notes.txt", "first\n" + text)
    [finding] = repository_findings(root)
    assert (finding.path, finding.rule, finding.line) == ("notes.txt", Rule.HOME_PATH, 2)


@pytest.mark.parametrize("name", ["runner", "<name>", "$USER", "|pattern"])
def test_ci_runner_and_placeholder_homes_are_allowed(root: Path, add: AddFile, name: str):
    add("notes.txt", HOME_PATH.replace("someone", name))
    assert repository_findings(root) == []


def test_email_is_reported(root: Path, add: AddFile):
    add("notes.txt", EMAIL)
    assert rules(root) == {("notes.txt", Rule.EMAIL)}


def test_email_listed_in_pyproject_is_allowed(root: Path, add: AddFile):
    add(
        "pyproject.toml",
        '[project]\nname = "part"\n'
        "[tool.ruff]\nline-length = 120\n"
        "[tool.workshop]\nother = true\n"
        f'[tool.workshop.publish-check]\nallowed_emails = ["{EMAIL}"]\n',
    )
    add("FONT-LICENSE.txt", EMAIL)
    assert repository_findings(root) == []


def test_private_value_is_never_in_a_finding(root: Path, add: AddFile):
    add("notes.txt", f"{EMAIL}\n{HOME_PATH}\n")
    findings = repository_findings(root)
    assert len(findings) == 2
    assert not any("someone" in str(finding) or "private-mail" in str(finding) for finding in findings)


def test_photo_with_location_is_reported(root: Path, add: AddFile):
    add("IMG_1.JPG", photo(with_location=True))
    assert rules(root) == {("IMG_1.JPG", Rule.PHOTO_LOCATION)}


def test_photo_with_location_in_xmp_is_reported(root: Path, add: AddFile):
    add("photo.jpg", photo(with_location=False) + b'<x exif:GPSLatitude="60,10N"/>')
    assert rules(root) == {("photo.jpg", Rule.PHOTO_LOCATION)}


def test_photo_without_location_passes(root: Path, add: AddFile):
    add("photo.jpg", photo(with_location=False))
    assert repository_findings(root) == []


def test_photo_that_cannot_be_checked_is_reported(root: Path, add: AddFile):
    add("photo.heic", b"\x00\x00\x00\x18ftypheic\xff")
    assert rules(root) == {("photo.heic", Rule.UNREADABLE_PHOTO)}


def test_3mf_with_author_field_is_reported(root: Path, add: AddFile):
    add("part.3mf", project_3mf({MODEL_ENTRY: '<model>\n<metadata name="Designer">someone</metadata></model>'}))
    assert rules(root) == {(f"part.3mf!{MODEL_ENTRY}", Rule.PROJECT_AUTHOR)}


def test_3mf_with_empty_author_fields_passes(root: Path, add: AddFile):
    model = '<model><metadata name="Designer"></metadata><metadata name="DesignerUserId"/></model>'
    add("part.3mf", project_3mf({MODEL_ENTRY: model}))
    assert repository_findings(root) == []


def test_3mf_with_gcode_is_reported(root: Path, add: AddFile):
    add("part.3mf", project_3mf({"Metadata/plate_1.gcode": "G1 X0"}))
    assert rules(root) == {("part.3mf!Metadata/plate_1.gcode", Rule.GCODE)}


def test_home_path_inside_3mf_is_reported(root: Path, add: AddFile):
    add("part.3mf", project_3mf({"Metadata/model_settings.config": HOME_PATH}))
    assert rules(root) == {("part.3mf!Metadata/model_settings.config", Rule.HOME_PATH)}


def test_3mf_with_a_damaged_entry_is_reported(root: Path, add: AddFile):
    content = project_3mf({MODEL_ENTRY: "<model>intact</model>"})
    add("part.3mf", content.replace(b"intact", b"broken"))
    assert rules(root) == {("part.3mf", Rule.UNREADABLE_3MF)}


def test_file_name_with_spaces_and_accents_is_scanned(root: Path, add: AddFile):
    add("Difusor 45º V.txt", HOME_PATH)
    assert rules(root) == {("Difusor 45º V.txt", Rule.HOME_PATH)}


@pytest.mark.parametrize("name", [" notes.txt", "notes\r.txt"], ids=["leading space", "carriage return"])
def test_a_file_whose_name_text_handling_could_change_is_scanned(root: Path, add: AddFile, name: str):
    add(name, HOME_PATH)
    assert rules(root) == {(name, Rule.HOME_PATH)}


def test_ignored_private_folder_is_not_scanned(root: Path, add: AddFile):
    add(".gitignore", "/private/\n")
    (root / "private").mkdir()
    (root / "private" / "notes.txt").write_text(HOME_PATH)
    assert repository_findings(root) == []


def test_force_added_private_file_is_reported(root: Path, add: AddFile):
    add(".gitignore", "/private/\n")
    add("private/notes.txt", "harmless")
    assert rules(root) == {("private/notes.txt", Rule.PRIVATE_FOLDER)}


def test_symlink_to_home_folder_is_reported(root: Path):
    (root / "link").symlink_to(HOME_PATH)
    subprocess.run(["git", "-C", str(root), "add", "link"], check=True)
    assert rules(root) == {("link", Rule.HOME_PATH)}


def test_file_deleted_from_the_working_tree_is_skipped(root: Path, add: AddFile):
    add("notes.txt", HOME_PATH)
    (root / "notes.txt").unlink()
    assert repository_findings(root) == []


def test_subfolder_checks_the_whole_repository(root: Path, add: AddFile):
    add("notes.txt", HOME_PATH)
    (root / "docs").mkdir()
    assert rules(root / "docs") == {("notes.txt", Rule.HOME_PATH)}


def test_command_exits_with_1_and_names_the_file(root: Path, add: AddFile):
    add("notes.txt", HOME_PATH)
    result = CliRunner().invoke(app, ["publish-check", str(root)])
    assert result.exit_code == 1
    assert "notes.txt:1" in result.output


def test_command_names_a_pyproject_that_is_not_valid_toml(root: Path, add: AddFile):
    add("pyproject.toml", "allowed_emails = ")
    result = CliRunner().invoke(app, ["publish-check", str(root)])
    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit)
    assert "pyproject.toml: " in result.output


@pytest.mark.parametrize(
    ("setting", "key"),
    [
        ("publish-check.allowed_emails = 5", "allowed_emails"),
        (f'publish-check.allowed_emails = "{EMAIL}"', "allowed_emails"),
        ("publish-check = true", "publish-check"),
        (f'publish-check.alowed_emails = ["{EMAIL}"]', "alowed_emails"),
    ],
    ids=["number", "one address as text", "not a table", "misspelled key"],
)
def test_command_names_a_wrong_publish_check_setting(root: Path, add: AddFile, setting: str, key: str):
    add("pyproject.toml", f"[tool.workshop]\n{setting}\n")
    result = CliRunner().invoke(app, ["publish-check", str(root)])
    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit)
    assert "pyproject.toml: " in result.output
    assert key in result.output


@pytest.mark.skipif(sys.platform == "darwin", reason="the file system of macOS can refuse such a name")
def test_command_names_a_file_whose_name_is_not_utf_8(root: Path, add: AddFile):
    add(os.fsdecode(b"caf\xe9.txt"), HOME_PATH)
    result = CliRunner().invoke(app, ["publish-check", str(root)])
    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit)
    assert r"caf\xe9.txt:1" in result.output


def test_command_exits_with_0_when_clean(root: Path, add: AddFile):
    add("README.md", "Hello")
    result = CliRunner().invoke(app, ["publish-check", str(root)])
    assert result.exit_code == 0


def test_command_outside_a_repository_exits_with_1(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))
    result = CliRunner().invoke(app, ["publish-check", str(tmp_path)])
    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit)


@pytest.mark.parametrize("name", ["missing", "notes.txt"], ids=["missing folder", "file"])
def test_command_refuses_a_path_that_is_not_a_folder(tmp_path: Path, name: str):
    (tmp_path / "notes.txt").write_text("Hello")
    result = CliRunner().invoke(app, ["publish-check", str(tmp_path / name)])
    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit)
    assert str(tmp_path / name) in result.output
