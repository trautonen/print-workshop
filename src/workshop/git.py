"""Runs git and reads what it says about a repository."""

from pathlib import Path

from workshop.error import FIX_CAUSE_ADVICE
from workshop.process import command_output


def repository_top(folder: Path) -> Path:
    """The top folder of the git repository that contains `folder`."""
    output = run_git(folder, "rev-parse", "--show-toplevel", advice="Use a folder in a git clone")
    return Path(output.removesuffix("\n"))


def tracked_files(top: Path) -> list[str]:
    """The names of the tracked files of the repository in `top`, relative to it and in sorted order."""
    output = run_git(top, "ls-files", "-z", "--cached", advice=FIX_CAUSE_ADVICE)
    return sorted({name for name in output.split("\0") if name})


def run_git(folder: Path, *arguments: str, advice: str) -> str:
    """Runs git in the folder and returns its standard output, unstripped.

    The error for a failure gives the `advice`, followed by what git wrote to its standard error.
    """
    return command_output(folder, "git", *arguments, advice=advice, install_advice="Install git")
