"""Writes the Renders section of a pull request on GitHub through the gh command."""

import json
import os
import re
import subprocess
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path
from urllib.parse import quote

from markdown_it import MarkdownIt

from workshop.errors import FIX_CAUSE_ADVICE, WorkshopError

SECTION_TITLE = "Renders"
MIN_GH_VERSION = (2, 99, 0)  # The first version with `gh pr edit --attach`.
MAX_ATTACHMENTS = 50  # The most files that one gh command attaches.
# These make gh colour its JSON even when its output is not a terminal.
FORCED_COLOUR_VARIABLES = ("CLICOLOR_FORCE", "GH_FORCE_TTY")
OPEN_PULL_REQUEST_ADVICE = "Open a pull request for the current branch, or give the number of an open one to --pr"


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


def find_pull_request_number(repository: Path, number: int | None) -> int:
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
        "pr",
        "edit",
        str(number),
        "--body-file",
        "-",
        *attachments,
        advice=FIX_CAUSE_ADVICE,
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
    """The body with `section` in place of its Renders section, or at the end when it has none.

    The section starts at a level-two heading and ends at the next heading of level one or two.
    """
    # The lines must end where the Markdown parser ends them, or the indices of the headings do not fit.
    lines = re.split(r"(?<=\n)|(?<=\r)(?!\n)", body)
    found = list(headings(body))
    start = next((index for index, level, title in found if is_renders_heading(level, title)), None)
    if start is None:
        text = body.rstrip("\r\n")
        return f"{text}\n\n{section}\n" if text else f"{section}\n"
    end = next((index for index, level, _ in found if index > start and level <= 2), len(lines))
    before, after = "".join(lines[:start]), "".join(lines[end:])
    return f"{before}{section}\n\n{after}" if after else f"{before}{section}\n"


def has_renders_section(body: str) -> bool:
    return any(is_renders_heading(level, title) for _, level, title in headings(body))


def is_renders_heading(level: int, title: str) -> bool:
    return level == 2 and title == SECTION_TITLE


def headings(body: str) -> Iterator[tuple[int, int, str]]:
    """The index of the first line, the level and the title of each heading of the body.

    A heading inside a list item or a quote is not included. A line ends at a line feed, at a carriage return, or at
    both together.
    """
    # GitHub renders tables. Without the rule, a table row above a line of - characters is read as a heading.
    tokens = MarkdownIt("commonmark").enable("table").parse(body)
    for opening, content in pairwise(tokens):
        if opening.type == "heading_open" and opening.level == 0 and opening.map is not None:
            yield opening.map[0], int(opening.tag.removeprefix("h")), content.content


def check_gh(repository: Path) -> None:
    """Checks that gh is installed, can attach files and is logged in."""
    minimum = ".".join(map(str, MIN_GH_VERSION))
    output = run_gh(repository, "--version", advice=FIX_CAUSE_ADVICE)
    version = re.search(r"\bgh version (\d+)\.(\d+)\.(\d+)", output)
    if version is None:
        raise WorkshopError(f"command gh: its version cannot be read. Install version {minimum} or later")
    if tuple(map(int, version.groups())) < MIN_GH_VERSION:
        raise WorkshopError(
            f"command gh: version {'.'.join(version.groups())} cannot attach files to a pull request. "
            f"Install version {minimum} or later"
        )
    run_gh(repository, "auth", "status", "--active", advice="Log in with gh auth login and run the command again")


def view_pull_request(repository: Path, number: int | None) -> PullRequest:
    """The open pull request with the number, or the one of the current branch, when its body can take the section."""
    selection = [] if number is None else [str(number)]
    output = run_gh(
        repository, "pr", "view", *selection, "--json", "number,body,state", advice=OPEN_PULL_REQUEST_ADVICE
    )
    fields = json.loads(output)
    if fields["state"] != "OPEN":
        raise WorkshopError(
            f"pull request {fields['number']}: it is {fields['state'].lower()}. {OPEN_PULL_REQUEST_ADVICE}"
        )
    # In a code block or a comment that is still open at the end of the body, an appended heading is not a heading.
    if not has_renders_section(replace_renders_section(fields["body"], f"## {SECTION_TITLE}")):
        raise WorkshopError(
            f"pull request {fields['number']}: its description ends inside a code block or an HTML comment that is "
            "not closed. Close the code block or the comment in the description and run the command again"
        )
    return PullRequest(fields["number"], fields["body"])


def run_gh(repository: Path, *arguments: str, advice: str, standard_input: str | None = None) -> str:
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
