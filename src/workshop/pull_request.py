"""Writes the Renders section of a pull request on GitHub through the gh command."""

import json
import os
import re
import subprocess
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

from workshop.errors import WorkshopError

SECTION_TITLE = "Renders"
MIN_GH_VERSION = (2, 99, 0)  # The first version with `gh pr edit --attach`.
MAX_ATTACHMENTS = 50  # The most files that one gh command attaches.
# These make gh colour its JSON even when its output is not a terminal.
FORCED_COLOUR_VARIABLES = ("CLICOLOR_FORCE", "GH_FORCE_TTY")

LEVEL_TWO_HEADING = re.compile(r" {0,3}##\s(.*)")
CODE_FENCE = re.compile(r" {0,3}(`{3,}(?!.*`)|~{3,})(.*)")


@dataclass(frozen=True)
class ComparedRun:
    """What the Renders section shows of one project with its config."""

    heading: str | None
    """The Markdown heading above the table, or None when the section has only one run."""
    table: str
    images: Mapping[str, Path]
    """The comparison images by part, as paths relative to the repository."""
    is_unchanged: bool
    """Whether every comparison is unchanged. A run that only removed parts has no images but is not unchanged."""


@dataclass(frozen=True)
class PullRequest:
    number: int
    body: str


def resolve_pull_request(repository: Path, number: int | None) -> int:
    """The number of the given pull request, or of the current branch's one, when gh is ready to edit it."""
    check_gh(repository)
    return view_pull_request(repository, number).number


def write_renders_section(repository: Path, number: int, runs: Sequence[ComparedRun]) -> None:
    """Replaces the Renders section of the pull request and attaches the images of the runs."""
    images = [image for run in runs for image in run.images.values()]
    if len(images) > MAX_ATTACHMENTS:
        raise WorkshopError(
            f"pull request {number}: the comparison has {len(images)} images, and gh attaches at most "
            f"{MAX_ATTACHMENTS}. Render one named project instead of --all, with one config file if it is parametric"
        )
    body = replace_renders_section(view_pull_request(repository, number).body, renders_section(runs))
    attachments = [argument for image in images for argument in ("--attach", image.as_posix())]
    run_gh(
        repository,
        ["pr", "edit", str(number), "--body-file", "-", *attachments],
        advice="Fix the cause and run the command again",
        standard_input=body,
    )


def renders_section(runs: Sequence[ComparedRun]) -> str:
    """The Markdown of the section. gh replaces the path in each image reference with the address of the upload."""
    paragraphs = [f"## {SECTION_TITLE}"]
    for run in runs:
        if run.heading is not None:
            paragraphs.append(run.heading)
        paragraphs.append(run.table)
        if run.is_unchanged:
            paragraphs.append("No part changed.")
        # A Markdown path cannot hold spaces or unbalanced parentheses, which the name of a config file can have.
        paragraphs += [f"![compare {part}]({quote(image.as_posix())})" for part, image in run.images.items()]
    return "\n\n".join(paragraphs)


def replace_renders_section(body: str, section: str) -> str:
    """The body with `section` in place of its Renders section, or at the end when it has none."""
    lines = re.split(r"(?<=\n)", body)
    headings = list(level_two_headings(lines))
    start = next((index for index, title in headings if title == SECTION_TITLE), None)
    if start is None:
        text = body.rstrip("\r\n")
        return f"{text}\n\n{section}\n" if text else f"{section}\n"
    end = next((index for index, _ in headings if index > start), len(lines))
    before, after = "".join(lines[:start]), "".join(lines[end:])
    return f"{before}{section}\n\n{after}" if after else f"{before}{section}\n"


def level_two_headings(lines: Sequence[str]) -> Iterator[tuple[int, str]]:
    """The line index and title of each level-two heading outside fenced code blocks."""
    open_fence = None
    for index, line in enumerate(lines):
        fence = CODE_FENCE.match(line)
        if open_fence is not None:
            # A block ends at a fence of the same character that is at least as long and has no text after it.
            if fence and fence[1].startswith(open_fence) and not fence[2].strip():
                open_fence = None
        elif fence:
            open_fence = fence[1]
        elif heading := LEVEL_TWO_HEADING.match(line):
            yield index, heading[1].strip()


def check_gh(repository: Path) -> None:
    """Checks that gh is installed, can attach files and is logged in."""
    minimum = ".".join(map(str, MIN_GH_VERSION))
    output = run_gh(repository, ["--version"], advice="Fix the cause and run the command again")
    version = re.search(r"\bgh version (\d+)\.(\d+)\.(\d+)", output)
    if version is None:
        raise WorkshopError(f"command gh: its version cannot be read. Install version {minimum} or later")
    if tuple(map(int, version.groups())) < MIN_GH_VERSION:
        raise WorkshopError(
            f"command gh: version {'.'.join(version.groups())} cannot attach files to a pull request. "
            f"Install version {minimum} or later"
        )
    run_gh(repository, ["auth", "status", "--active"], advice="Log in with gh auth login and run the command again")


def view_pull_request(repository: Path, number: int | None) -> PullRequest:
    """The open pull request with the number, or the one of the current branch."""
    selection = [] if number is None else [str(number)]
    output = run_gh(
        repository,
        ["pr", "view", *selection, "--json", "number,body,state"],
        advice="Open a pull request for the current branch, or give the number of an open one to --pr",
    )
    fields = json.loads(output)
    if fields["state"] != "OPEN":
        raise WorkshopError(
            f"pull request {fields['number']}: it is {fields['state'].lower()}. "
            "Open a pull request for the current branch, or give the number of an open one to --pr"
        )
    return PullRequest(fields["number"], fields["body"])


def run_gh(repository: Path, arguments: Sequence[str], *, advice: str, standard_input: str | None = None) -> str:
    """Runs gh in the repository, where it finds the remote and its token, and returns its standard output.

    The error for a failure gives the `advice`, followed by what gh wrote to its standard error.
    """
    environment = {key: value for key, value in os.environ.items() if key not in FORCED_COLOUR_VARIABLES}
    try:
        process = subprocess.run(
            ["gh", *arguments],
            cwd=repository,
            env=environment,
            input=standard_input,
            capture_output=True,
            encoding="utf-8",
            check=False,
        )
    except FileNotFoundError as error:
        raise WorkshopError("command gh: it is not installed. Install the GitHub CLI from cli.github.com") from error
    if process.returncode:
        raise WorkshopError(f"command gh {' '.join(arguments[:2])}: it failed. {advice}:\n{process.stderr.strip()}")
    return process.stdout
