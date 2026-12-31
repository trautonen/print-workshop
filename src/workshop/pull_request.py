"""Writes the Renders section of a pull request on GitHub through the gh command."""

import json
import re
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path
from urllib.parse import quote

from markdown_it import MarkdownIt

from workshop.error import FIX_CAUSE_ADVICE, WorkshopError
from workshop.gh import check_gh, run_gh

SECTION_TITLE = "Renders"
MIN_GH_VERSION = (2, 99, 0)  # The first version with `gh pr edit --attach`.
MAX_ATTACHMENTS = 50  # The most files that one gh command attaches.
OPEN_PULL_REQUEST_ADVICE = (
    "Open a pull request for the current branch, or give the number of an open one to --pr-number"
)


@dataclass(frozen=True)
class ComparedRun:
    """What the Renders section shows of one project with its config."""

    heading: str | None
    """The Markdown heading of the run, or None when the section has only one run."""
    table: str | None
    """The table of the comparisons that are not unchanged, or None when every comparison is unchanged."""
    images: Mapping[str, Path]
    """The comparison images by part or the assembly, as paths relative to the repository."""
    added_images: Mapping[str, Sequence[Path]]
    """The renders of views of each part or the assembly that is added, in the order of `views`, as paths relative to
    the repository."""
    unchanged_count: int
    """The number of unchanged comparisons, which the table leaves out."""
    views: Sequence[str]
    """The names of the views that the statuses cover."""


@dataclass(frozen=True)
class PullRequest:
    """The number and description of a pull request."""

    number: int
    body: str


def find_pull_request_number(repository: Path, number: int | None) -> int:
    """The number of the given pull request, or of the current branch's one, when gh is ready to edit it."""
    check_gh(repository, MIN_GH_VERSION)
    return view_pull_request(repository, number).number


def write_renders_section(repository: Path, number: int, runs: Sequence[ComparedRun]) -> None:
    """Replaces the Renders section of the pull request and attaches the images that the section shows.

    A part or the assembly that is added shows as many of its views as the limit on attachments allows, from the
    first one.
    """
    comparison_images = [image for run in runs for image in run.images.values()]
    added_part_images = [part_images for run in runs for part_images in run.added_images.values()]
    # The fewest images that show every difference are the comparison image of each changed part or assembly and one
    # view of each added one.
    fewest_count = len(comparison_images) + len(added_part_images)
    if fewest_count > MAX_ATTACHMENTS:
        raise WorkshopError(
            f"pull request {number}: showing every difference takes at least {fewest_count} images, with one view of "
            f"each added part or assembly, and gh attaches at most {MAX_ATTACHMENTS}. "
            "Render one named project instead of --all, with one config file if it is parametric"
        )
    added_view_count = (MAX_ATTACHMENTS - len(comparison_images)) // max(len(added_part_images), 1)
    shown_added_images = [image for part_images in added_part_images for image in part_images[:added_view_count]]
    images = [*comparison_images, *shown_added_images]
    section = renders_section(runs, added_view_count)
    body = replace_renders_section(view_pull_request(repository, number).body, section)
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


def renders_section(runs: Sequence[ComparedRun], added_view_count: int) -> str:
    """The Markdown of the section. gh replaces the path in each image reference with the address of the upload.

    A part or the assembly that is added shows its first `added_view_count` views.
    """
    paragraphs = [f"## {SECTION_TITLE}"]
    for run in runs:
        if run.heading is not None:
            paragraphs.append(run.heading)
        if run.table is not None:
            paragraphs.append(run.table)
        if run.unchanged_count:
            paragraphs.append(f"Unchanged in {', '.join(run.views)}: {run.unchanged_count}")
        paragraphs += [markdown_image(f"compare {part}", image) for part, image in run.images.items()]
        if run.added_images:
            paragraphs.append(added_parts_table(run, added_view_count))
    return "\n\n".join(paragraphs)


def added_parts_table(run: ComparedRun, view_count: int) -> str:
    """The Markdown table of the views of what is added.

    It has one row for a part or the assembly and one column for each of the first `view_count` views.
    """
    views = run.views[:view_count]
    lines = [f"| Part | {' | '.join(views)} |", f"| --- |{' --- |' * len(views)}"]
    for part, images in run.added_images.items():
        shown = zip(views, images[:view_count], strict=True)
        cells = [markdown_image(f"{part} {view}", image) for view, image in shown]
        lines.append(f"| {part} | {' | '.join(cells)} |")
    return "\n".join(lines)


def markdown_image(alt_text: str, image: Path) -> str:
    """The Markdown that shows the image at this path."""
    # A Markdown path cannot hold spaces or unbalanced parentheses, which the name of a config file can have.
    return f"![{alt_text}]({quote(image.as_posix())})"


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
    """Whether the body has a Renders section."""
    return any(is_renders_heading(level, title) for _, level, title in headings(body))


def is_renders_heading(level: int, title: str) -> bool:
    """Whether a heading of this level and title starts the Renders section."""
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
