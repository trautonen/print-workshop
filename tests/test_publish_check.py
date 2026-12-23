import io
import os
import subprocess
import zipfile
from collections.abc import Callable
from pathlib import Path

import pytest
from PIL import ExifTags, Image
from typer.testing import CliRunner

from workshop.cli import app
from workshop.publish_check import Rule, check_repository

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
    return {(finding.path, finding.rule) for finding in check_repository(root)}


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
    assert check_repository(root) == []


@pytest.mark.parametrize("text", [HOME_PATH, HOME_PATH.replace("Users", "home"), "C:" + HOME_PATH.replace("/", "\\")])
def test_home_path_is_reported_with_its_line(root: Path, add: AddFile, text: str):
    add("notes.txt", "first\n" + text)
    [finding] = check_repository(root)
    assert (finding.path, finding.rule, finding.line) == ("notes.txt", Rule.HOME_PATH, 2)


@pytest.mark.parametrize("name", ["runner", "<name>", "$USER", "|pattern"])
def test_ci_runner_and_placeholder_homes_are_allowed(root: Path, add: AddFile, name: str):
    add("notes.txt", HOME_PATH.replace("someone", name))
    assert check_repository(root) == []


def test_email_is_reported(root: Path, add: AddFile):
    add("notes.txt", EMAIL)
    assert rules(root) == {("notes.txt", Rule.EMAIL)}


def test_email_listed_in_pyproject_is_allowed(root: Path, add: AddFile):
    add("pyproject.toml", f'[tool.workshop.publish-check]\nallowed-emails = ["{EMAIL}"]\n')
    add("FONT-LICENSE.txt", EMAIL)
    assert check_repository(root) == []


def test_private_value_is_never_in_a_finding(root: Path, add: AddFile):
    add("notes.txt", f"{EMAIL}\n{HOME_PATH}\n")
    findings = check_repository(root)
    assert len(findings) == 2
    assert not any("someone" in str(finding) or "private-mail" in str(finding) for finding in findings)


@pytest.mark.parametrize("name", ["photo.jpg", "PHOTO.JPG"])
def test_photo_with_location_is_reported(root: Path, add: AddFile, name: str):
    add(name, photo(with_location=True))
    assert rules(root) == {(name, Rule.PHOTO_LOCATION)}


def test_photo_with_location_in_xmp_is_reported(root: Path, add: AddFile):
    add("photo.jpg", photo(with_location=False) + b'<x exif:GPSLatitude="60,10N"/>')
    assert rules(root) == {("photo.jpg", Rule.PHOTO_LOCATION)}


def test_photo_without_location_passes(root: Path, add: AddFile):
    add("photo.jpg", photo(with_location=False))
    assert check_repository(root) == []


def test_heic_photo_is_refused_with_advice(root: Path, add: AddFile):
    add("photo.heic", b"\x00\x00\x00\x18ftypheic\xff")
    [finding] = check_repository(root)
    assert finding.rule == Rule.UNREADABLE_PHOTO
    assert "JPEG" in finding.message


@pytest.mark.parametrize("field", ["Designer", "DesignerUserId", "ProfileUserName", "ProfileUserId", "DesignRegion"])
def test_3mf_with_author_field_is_reported(root: Path, add: AddFile, field: str):
    add("part.3mf", project_3mf({MODEL_ENTRY: f'<model>\n<metadata name="{field}">12345</metadata></model>'}))
    assert rules(root) == {(f"part.3mf!{MODEL_ENTRY}", Rule.PROJECT_AUTHOR)}


def test_3mf_with_empty_author_fields_passes(root: Path, add: AddFile):
    model = '<model><metadata name="Designer"></metadata><metadata name="DesignerUserId"/></model>'
    add("part.3mf", project_3mf({MODEL_ENTRY: model}))
    assert check_repository(root) == []


def test_3mf_with_gcode_is_reported(root: Path, add: AddFile):
    add("part.3mf", project_3mf({"Metadata/plate_1.gcode": "G1 X0"}))
    assert rules(root) == {("part.3mf!Metadata/plate_1.gcode", Rule.GCODE)}


@pytest.mark.parametrize("name", ["part.gcode", "part.gcode.3mf"])
def test_gcode_file_is_reported(root: Path, add: AddFile, name: str):
    add(name, project_3mf({MODEL_ENTRY: "<model/>"}))
    assert rules(root) == {(name, Rule.GCODE)}


def test_home_path_inside_3mf_is_reported(root: Path, add: AddFile):
    add("part.3mf", project_3mf({"Metadata/model_settings.config": HOME_PATH}))
    assert rules(root) == {("part.3mf!Metadata/model_settings.config", Rule.HOME_PATH)}


def test_photo_with_location_inside_3mf_is_reported(root: Path, add: AddFile):
    add("part.3mf", project_3mf({"Auxiliaries/photo.jpg": photo(with_location=True)}))
    assert rules(root) == {("part.3mf!Auxiliaries/photo.jpg", Rule.PHOTO_LOCATION)}


def test_3mf_that_is_not_a_zip_is_reported(root: Path, add: AddFile):
    add("part.3mf", b"not a zip")
    assert rules(root) == {("part.3mf", Rule.UNREADABLE_3MF)}


def test_3mf_with_a_damaged_entry_is_reported(root: Path, add: AddFile):
    content = project_3mf({MODEL_ENTRY: "<model>intact</model>"})
    add("part.3mf", content.replace(b"intact", b"broken"))
    assert rules(root) == {("part.3mf", Rule.UNREADABLE_3MF)}


def test_file_of_exactly_5_mb_passes(root: Path, add: AddFile):
    add("part.stl", b"\xff" * (5 * 1024 * 1024))
    assert check_repository(root) == []


def test_file_over_5_mb_is_reported(root: Path, add: AddFile):
    add("part.stl", b"\xff" * (5 * 1024 * 1024 + 1))
    assert rules(root) == {("part.stl", Rule.FILE_SIZE)}


def test_file_name_with_spaces_and_accents_is_scanned(root: Path, add: AddFile):
    add("Difusor 45º V.txt", HOME_PATH)
    assert rules(root) == {("Difusor 45º V.txt", Rule.HOME_PATH)}


def test_ignored_private_folder_is_not_scanned(root: Path, add: AddFile):
    add(".gitignore", "/private/\n")
    (root / "private").mkdir()
    (root / "private" / "notes.txt").write_text(HOME_PATH)
    assert check_repository(root) == []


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
    assert check_repository(root) == []


def test_subfolder_checks_the_whole_repository(root: Path, add: AddFile):
    add("notes.txt", HOME_PATH)
    (root / "docs").mkdir()
    assert rules(root / "docs") == {("notes.txt", Rule.HOME_PATH)}


def test_command_exits_with_1_and_names_the_file(root: Path, add: AddFile):
    add("notes.txt", HOME_PATH)
    result = CliRunner().invoke(app, ["publish-check", str(root)])
    assert result.exit_code == 1
    assert "notes.txt:1: home-path: " in result.output


def test_command_exits_with_0_when_clean(root: Path, add: AddFile):
    add("README.md", "Hello")
    result = CliRunner().invoke(app, ["publish-check", str(root)])
    assert result.exit_code == 0
    assert "No private data found in 1 files." in result.output


def test_command_outside_a_repository_says_so(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))
    result = CliRunner().invoke(app, ["publish-check", str(tmp_path)])
    assert result.exit_code == 2
    assert "not a git repository" in result.output
