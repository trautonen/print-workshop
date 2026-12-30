from restyle_dependabot_pull_request import Update, choose_title, read_updates

GROUPED = """\
Bump the python group with 4 updates

Bumps the python group with 4 updates in the / directory: [typer](https://github.com/fastapi/typer).

Updates `typer` from 0.29.5 to 0.30.1
- [Release notes](https://github.com/fastapi/typer/releases)
- [Changelog](https://github.com/fastapi/typer/blob/master/docs/release-notes.md)

Updates `@scope/name` from 6 to 7
- [Changelog](https://example.com/changelog)

Updates `typer` from 0.9.0 to 0.9.4

Removes `six`

---
updated-dependencies:
- dependency-name: typer
  dependency-version: 0.30.1
  dependency-group: python
- dependency-name: "@scope/name"
  dependency-version: '7'
  dependency-group: python
- dependency-name: typer
  dependency-version: 0.9.4
  dependency-group: python
- dependency-name: six
  dependency-version:
  dependency-group: python
...
"""

SINGLE = """\
Bump pillow from 13.0.0 to 13.0.1 in /

Bumps [pillow](https://github.com/python-pillow/Pillow) in `/` from 13.0.0 to 13.0.1. \
**This update includes a security fix.**
- [Changelog](https://github.com/python-pillow/Pillow/blob/main/CHANGES.rst)
- [Commits](https://github.com/python-pillow/Pillow/compare/13.0.0...13.0.1)

---
updated-dependencies:
- dependency-name: pillow
  dependency-version: 13.0.1
  dependency-type: indirect
...
"""


def test_reads_each_package_of_a_grouped_commit_from_its_own_section():
    assert read_updates(GROUPED) == [
        Update("typer", "0.29.5", "0.30.1", ("release notes", "https://github.com/fastapi/typer/releases")),
        Update("@scope/name", "6", "7", ("changelog", "https://example.com/changelog")),
        Update("typer", "0.9.0", "0.9.4", None),
        Update("six", None, None, None),
    ]


def test_reads_a_single_update_without_a_section():
    link = ("changelog", "https://github.com/python-pillow/Pillow/blob/main/CHANGES.rst")

    assert read_updates(SINGLE) == [Update("pillow", "13.0.0", "13.0.1", link)]


def test_leaves_the_versions_out_of_a_title_that_would_be_too_long():
    name = "github/codeql-action/a-long-path-to-one-action-of-the-repository"

    assert choose_title([Update(name, "4.39.4", "4.39.7", None)], "GitHub action") == f"update {name}"
