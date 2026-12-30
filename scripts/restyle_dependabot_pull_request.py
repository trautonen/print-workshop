"""Rewrites the title and description of one Dependabot pull request in the style of this repository.

It runs without the dependencies of the repository, so it uses only the standard library and gh.
"""

import argparse
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass

DEPENDABOT = "dependabot[bot]"
NOUNS = {"uv": "Python package", "github_actions": "GitHub action"}
HAND_UPGRADED = ("build123d", "cadquery-ocp-novtk")
MAX_TITLE_LENGTH = 72
# These make gh colour its JSON even when its output is not a terminal.
FORCED_COLOUR_VARIABLES = ("CLICOLOR_FORCE", "GH_FORCE_TTY")

# Names, versions and links come from outside and end up in Markdown.
NAME = re.compile(r"[A-Za-z0-9@][A-Za-z0-9._@/\[\],-]*")
VERSION = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+!-]*")
LINK = re.compile(r"https://[^\s()]+")

METADATA_BLOCK = re.compile(r"^---\n(.*?)^\.\.\.$", re.MULTILINE | re.DOTALL)
SECTION_HEADING = re.compile(r"^(?:Updates|Removes) `([^`\n]+)`(?: from (\S+))?(?: to (\S+))?$", re.MULTILINE)
BUMPS_LINE = re.compile(r"^Bumps .*?(?: from (\S+))? to (\S+?)\.(?= |$)", re.MULTILINE)


class RefusedError(Exception):
    """A reason to leave the pull request as it is."""


type Link = tuple[str, str]
"""The label and the address."""


@dataclass(frozen=True)
class Update:
    """One entry of the packages that a Dependabot commit updates."""

    name: str
    old_version: str | None
    new_version: str | None
    """None when the package is removed."""
    link: Link | None


type Section = tuple[str | None, str | None, str]
"""The old version, the new version and the text."""


def main() -> None:
    """Reads the command line and rewrites one pull request."""
    parser = argparse.ArgumentParser(
        description="Rewrite the title and description of one Dependabot pull request in the style of this repository."
    )
    parser.add_argument("number", type=int, help="The number of the pull request.")
    parser.add_argument(
        "--dry-run", action="store_true", help="Print the new title and description and change nothing."
    )
    arguments = parser.parse_args()
    try:
        output = restyle(arguments.number, dry_run=arguments.dry_run)
    except RefusedError as error:
        sys.exit(f"pull request {arguments.number}: {error}")
    sys.stdout.write(output)


def restyle(number: int, *, dry_run: bool) -> str:
    """Rewrites the title and description of the pull request and returns what to show the user.

    With `dry_run`, it changes nothing and returns the new title and description.
    """
    path = f"repos/{{owner}}/{{repo}}/pulls/{number}"
    pull_request = json.loads(call_api(path))
    author = pull_request["user"]["login"]
    if author != DEPENDABOT:
        raise RefusedError(f"the author is {author}, not {DEPENDABOT}. Give the number of a Dependabot pull request")
    branch = pull_request["head"]["ref"]
    ecosystem = next(iter(branch.split("/")[1:]), "")
    if ecosystem not in NOUNS:
        raise RefusedError(f"the branch {branch} is of no known ecosystem. Write the title and description by hand")

    pages = json.loads(call_api("--paginate", "--slurp", f"{path}/commits?per_page=100"))
    messages = [
        commit["commit"]["message"]
        for page in pages
        for commit in page
        if (commit["author"] or {}).get("login") == DEPENDABOT and commit["commit"]["verification"]["verified"]
    ]
    if not messages:
        raise RefusedError(f"there is no verified commit by {DEPENDABOT}. Write the title and description by hand")
    updates = read_updates(messages[-1])
    title = choose_title(updates, NOUNS[ecosystem])
    description = compose_description(updates, ecosystem)

    if dry_run:
        return f"{title}\n\n{description}"
    current_description = (pull_request["body"] or "").replace("\r\n", "\n")
    if pull_request["title"] == title and current_description.rstrip() == description.rstrip():
        return f"pull request {number}: the title and description are already up to date\n"
    call_api("--method", "PATCH", path, body={"title": title, "body": description})
    return f"pull request {number}: rewrote the title and description\n"


def call_api(*arguments: str, body: dict[str, str] | None = None) -> str:
    """Runs `gh api` with these arguments and, when given, this JSON body, and returns its output."""
    command = ["gh", "api", *arguments]
    if body is not None:
        command += ["--input", "-"]
    try:
        result = subprocess.run(
            command,
            env={name: value for name, value in os.environ.items() if name not in FORCED_COLOUR_VARIABLES},
            input=None if body is None else json.dumps(body),
            capture_output=True,
            encoding="utf-8",
            check=False,
        )
    except OSError:
        sys.exit("command gh: it cannot be started. Install the GitHub CLI from cli.github.com")
    if result.returncode != 0:
        sys.exit(f"command gh api: it failed. Fix the cause and run the command again:\n{result.stderr.strip()}")
    return result.stdout


def read_updates(commit_message: str) -> list[Update]:
    """The updates that the message of a Dependabot commit describes."""
    message = commit_message.replace("\r\n", "\n")
    block = METADATA_BLOCK.search(message)
    if block is None:
        raise RefusedError("the commit has no updated-dependencies block. Write the title and description by hand")
    # The first piece is the key of the list.
    entries = re.split(r"^- ", block[1], flags=re.MULTILINE)[1:]
    if not entries:
        raise RefusedError("the commit names no package. Write the title and description by hand")

    prose = message[: block.start()]
    sections = read_sections(prose)
    updates = []
    for entry in entries:
        fields = dict(re.findall(r"^ *([\w-]+):[ \t]*(.*?)[ \t]*$", entry, re.MULTILINE))
        name = fields.get("dependency-name", "").strip("'\"")
        if not name:
            raise RefusedError("the commit has a package without a name. Write the title and description by hand")
        block_version = fields.get("dependency-version", "").strip("'\"")

        old_version, shown_version, section = None, None, ""
        if sections.get(name):
            old_version, shown_version, section = sections[name].pop(0)
        elif len(entries) == 1:
            section = prose
            if bumps := BUMPS_LINE.search(prose):
                old_version, shown_version = bumps[1], bumps[2]
        new_version = (shown_version or block_version) if block_version else None

        check_value("package name", name, NAME)
        for version in (block_version, old_version, new_version):
            if version:
                check_value("version", version, VERSION)
        updates.append(Update(name, old_version, new_version, find_link(section)))
    return updates


def read_sections(prose: str) -> dict[str, list[Section]]:
    """The sections by package name, in the order of the message."""
    headings = list(SECTION_HEADING.finditer(prose))
    ends = [heading.start() for heading in headings[1:]] + [len(prose)]
    sections: dict[str, list[Section]] = {}
    for heading, end in zip(headings, ends, strict=False):
        sections.setdefault(heading[1], []).append((heading[2], heading[3], prose[heading.end() : end]))
    return sections


def check_value(kind: str, value: str, allowed: re.Pattern[str]) -> None:
    """Stops with a message when the value has a character that is not allowed."""
    if not allowed.fullmatch(value):
        raise RefusedError(
            f"the commit has the {kind} {value!r}, which is not allowed. Write the title and description by hand"
        )


def find_link(section: str) -> Link | None:
    """The link to the release notes in the section, or else to the changelog."""
    for label in ("Release notes", "Changelog"):
        match = re.search(rf"^- \[{label}\]\((.*)\)$", section, re.MULTILINE)
        if match and LINK.fullmatch(match[1]):
            return label.lower(), match[1]
    return None


def choose_title(updates: list[Update], noun: str) -> str:
    """The most detailed title that fits in the limit."""
    names = distinct_names(updates)
    if len(names) > 1:
        return f"update {count(len(names), noun)}".lower()
    forms = []
    if len(updates) == 1 and updates[0].new_version:
        if updates[0].old_version:
            forms.append(f"update {names[0]} from {updates[0].old_version} to {updates[0].new_version}")
        forms.append(f"update {names[0]} to {updates[0].new_version}")
    forms.append(f"update {names[0]}")
    return next((form for form in forms if len(form) <= MAX_TITLE_LENGTH), f"update 1 {noun}").lower()


def distinct_names(updates: list[Update]) -> list[str]:
    """The package names in lower case, each once, in the order of the updates."""
    return list(dict.fromkeys(update.name.lower() for update in updates))


def count(number: int, noun: str) -> str:
    """The number and the noun, in the plural when the number is not 1."""
    return f"{number} {noun}" if number == 1 else f"{number} {noun}s"


def compose_description(updates: list[Update], ecosystem: str) -> str:
    """The description of the pull request, under the headings of the pull request template."""
    names = distinct_names(updates)
    used_by = "the workflows use"
    requirements = "None"
    proof = ["CI runs the checks on this pull request."]
    if ecosystem == "uv":
        used_by = "this project uses"
        if set(HAND_UPGRADED).isdisjoint(names):
            modelling_library, cad_kernel = HAND_UPGRADED
            requirements = (
                f"`{modelling_library}` and the CAD kernel `{cad_kernel}` are not included "
                "because they are upgraded by hand."
            )
        proof += [
            "",
            "- ❗ **The shape of the parts is not compared with before.** CI checks each part only as it is on this "
            "branch. Running `uv run workshop render --all --against main` here would show the changes that are "
            "visible in the rendered views.",
        ]
    lines = [
        f"Dependabot updates {count(len(names), NOUNS[ecosystem])} that {used_by}.",
        "",
        "## What changes",
        "",
        *(describe_update(update) for update in updates),
        "",
        "## Requirements and limits",
        "",
        requirements,
        "",
        "## Proof",
        "",
        *proof,
    ]
    return "\n".join(lines) + "\n"


def describe_update(update: Update) -> str:
    """The list item of one update."""
    if update.new_version is None:
        change = "is removed"
    elif update.old_version is None:
        change = f"to {update.new_version}"
    else:
        change = f"from {update.old_version} to {update.new_version}"
    link = f" ([{update.link[0]}]({update.link[1]}))" if update.link else ""
    return f"- `{update.name}` {change}{link}."


if __name__ == "__main__":
    main()
