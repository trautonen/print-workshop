"""Finds private data in the files that git would publish."""

import io
import re
import zipfile
import zlib
from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path, PurePosixPath

from PIL import ExifTags, Image, UnidentifiedImageError
from pydantic import BaseModel, Field

from workshop.git import repository_top, tracked_files
from workshop.project import PYPROJECT_FILE
from workshop.toml_file import TomlTable, read_file

MAX_FILE_SIZE = 5 * 1024 * 1024
READABLE_PHOTO_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff"}
UNREADABLE_PHOTO_SUFFIXES = {".heic", ".heif"}
ALLOWED_EMAIL_DOMAINS = ("@example.com", "@example.org", "@users.noreply.github.com")

HOME_PATH = re.compile(
    r"""(?:/Users/|(?<![\w.])/home/|[A-Za-z]:\\+Users\\+)"""
    r"""(?!runner(?:[/\\\s"']|$))[^\s/\\"'`<>|$*{}()\[\],:]+"""
)
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,}")
FILLED_AUTHOR_FIELD = re.compile(
    r'<metadata\b[^>]*\bname="(?:Designer|DesignerUserId|ProfileUserName|ProfileUserId|DesignRegion)"[^>]*(?<!/)>'
    r"\s*[^<\s]"
)


class Rule(StrEnum):
    """The kinds of problem that the publish check finds."""

    HOME_PATH = "home-path"
    EMAIL = "email"
    PHOTO_LOCATION = "photo-location"
    UNREADABLE_PHOTO = "unreadable-photo"
    PROJECT_AUTHOR = "project-author"
    GCODE = "gcode"
    UNREADABLE_3MF = "unreadable-3mf"
    FILE_SIZE = "file-size"
    PRIVATE_FOLDER = "private-folder"


@dataclass(frozen=True)
class Finding:
    """A problem in one file. The message never contains the private value, because CI logs can be public."""

    path: str
    line: int | None
    rule: Rule
    message: str

    def __str__(self) -> str:
        # A name that is not UTF-8 holds surrogates, which cannot be printed.
        path = self.path.encode(errors="surrogateescape").decode(errors="backslashreplace")
        location = path if self.line is None else f"{path}:{self.line}"
        return f"{location}: {self.rule}: {self.message}"


class PublishCheckSettings(TomlTable):
    """The [tool.workshop.publish-check] table of pyproject.toml."""

    allowed_emails: tuple[str, ...] = ()


# The tables around publish-check are not TomlTable classes, because pyproject.toml holds keys that other tools read.
class WorkshopToolSettings(BaseModel):
    """The [tool.workshop] table of pyproject.toml."""

    publish_check: PublishCheckSettings = Field(default_factory=PublishCheckSettings, alias="publish-check")


class ToolSettings(BaseModel):
    """The [tool] table of pyproject.toml."""

    workshop: WorkshopToolSettings = Field(default_factory=WorkshopToolSettings)


class PyprojectFile(BaseModel):
    """The part of pyproject.toml that the publish check reads."""

    tool: ToolSettings = Field(default_factory=ToolSettings)


def repository_findings(root: Path) -> list[Finding]:
    """The findings in every tracked file of the repository that contains `root`."""
    top = repository_top(root)
    allowed_emails = read_allowed_emails(top)
    return [finding for name in tracked_files(top) for finding in tracked_file_findings(top, name, allowed_emails)]


def read_allowed_emails(top: Path) -> frozenset[str]:
    """The email addresses that pyproject.toml allows."""
    if not (top / PYPROJECT_FILE).is_file():
        return frozenset()
    pyproject = read_file(top, PYPROJECT_FILE, PyprojectFile)
    return frozenset(pyproject.tool.workshop.publish_check.allowed_emails)


def tracked_file_findings(top: Path, name: str, allowed_emails: frozenset[str]) -> Iterator[Finding]:
    """The findings in one tracked file of the repository."""
    if name.startswith("private/"):
        yield Finding(
            name,
            None,
            Rule.PRIVATE_FOLDER,
            "the file is in the private folder. Remove it from this repository with git rm --cached",
        )
    path = top / name
    if path.is_symlink():
        yield from text_findings(name, str(path.readlink()), allowed_emails)
        return
    if not path.is_file():
        return
    if path.stat().st_size > MAX_FILE_SIZE:
        yield Finding(name, None, Rule.FILE_SIZE, "the file is larger than 5 MB. Attach it to a release instead")
    content = path.read_bytes()
    if name.lower().endswith(".3mf"):
        yield from findings_in_3mf(name, content, allowed_emails)
    else:
        yield from content_findings(name, content, allowed_emails)


def content_findings(name: str, content: bytes, allowed_emails: frozenset[str]) -> Iterator[Finding]:
    """The findings in one file, or in one entry of a 3MF file."""
    suffix = PurePosixPath(name).suffix.lower()
    if suffix == ".gcode":
        yield Finding(
            name, None, Rule.GCODE, "sliced G-code does not belong in the repository. Remove it with git rm --cached"
        )
    if suffix in UNREADABLE_PHOTO_SUFFIXES:
        yield Finding(name, None, Rule.UNREADABLE_PHOTO, "its location data cannot be checked. Convert it to JPEG")
    elif suffix in READABLE_PHOTO_SUFFIXES:
        yield from photo_findings(name, content)
    else:
        try:
            text = content.decode()
        except UnicodeDecodeError:
            return
        yield from text_findings(name, text, allowed_emails)


def text_findings(name: str, text: str, allowed_emails: frozenset[str]) -> Iterator[Finding]:
    """The findings in the lines of a text."""
    for number, line in enumerate(text.splitlines(), start=1):
        if HOME_PATH.search(line):
            yield Finding(
                name,
                number,
                Rule.HOME_PATH,
                "the line contains a home-directory path. Use a path relative to the repository",
            )
        if any(not is_allowed_email(email, allowed_emails) for email in EMAIL.findall(line)):
            yield Finding(
                name,
                number,
                Rule.EMAIL,
                "the line contains an email address. Remove the address or list it under allowed_emails",
            )


def is_allowed_email(email: str, allowed_emails: frozenset[str]) -> bool:
    """Whether the address may be published."""
    return email in allowed_emails or email.startswith("git@") or email.endswith(ALLOWED_EMAIL_DOMAINS)


def photo_findings(name: str, content: bytes) -> Iterator[Finding]:
    """The findings in a photo: location data, or content that cannot be opened."""
    try:
        with Image.open(io.BytesIO(content)) as image:
            location = image.getexif().get_ifd(ExifTags.IFD.GPSInfo)
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError):
        yield Finding(
            name,
            None,
            Rule.UNREADABLE_PHOTO,
            "the image cannot be opened, so it cannot be checked. Save it again as JPEG or PNG",
        )
        return
    if location or b"GPSLatitude" in content:
        yield Finding(
            name, None, Rule.PHOTO_LOCATION, "the photo contains location data. Remove the location data from the photo"
        )


def findings_in_3mf(name: str, content: bytes, allowed_emails: frozenset[str]) -> Iterator[Finding]:
    """The findings in a 3MF file and its entries."""
    if name.lower().endswith(".gcode.3mf"):
        yield Finding(
            name, None, Rule.GCODE, "sliced G-code does not belong in the repository. Remove it with git rm --cached"
        )
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            entries = {entry.filename: archive.read(entry) for entry in archive.infolist() if not entry.is_dir()}
    except (zipfile.BadZipFile, zlib.error, EOFError, RuntimeError, NotImplementedError):
        yield Finding(
            name,
            None,
            Rule.UNREADABLE_3MF,
            "the file is damaged or encrypted, so it cannot be checked. Export it again from the slicer",
        )
        return
    for entry_name, entry_content in entries.items():
        entry_path = f"{name}!{entry_name}"
        yield from content_findings(entry_path, entry_content, allowed_emails)
        if FILLED_AUTHOR_FIELD.search(entry_content.decode(errors="ignore")):
            yield Finding(
                entry_path,
                None,
                Rule.PROJECT_AUTHOR,
                "the project names its author or account. Remove the author and account fields",
            )
