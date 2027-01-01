# Agent instructions

Instructions for coding agents that work in this repository.

## Commands

Run everything through uv.

```sh
uv sync                                               # Set up the environment.
uv run pytest <file>                                  # Test one file.
uv run workshop check <project>                       # Check one project, with its thinnest walls and largest overhangs.
uv run workshop check <project> --config <file.toml>  # Check one parametric project.
uv run workshop render <project> --section y=25.3     # Draw a cut and print the gaps between neighbouring parts.
uv run pre-commit run --all-files                     # Run all local checks.
uv run workshop check --all --printer x2d             # Check every example, as CI does.
uv run workshop build <project>                       # Build one project.
uv run workshop build <project> --config <file.toml>  # Build one parametric project.
uv run workshop slice <project>                       # Draw layers with findings. Needs Docker.
uv run workshop slice <project> --config <file.toml>  # The same for a parametric project.
```

`workshop check`, `workshop build`, `workshop render` and `workshop slice` need a printer. Pass `--printer <name>`, a name from `printers/`, or set one in `settings.local.toml`. Git ignores that file, so a new clone or worktree has none. `workshop render` also needs the render extra, which `uv sync --extra render` installs and a plain `uv sync` removes.

Slicing is optional: local checks and CI do not run it, and its images are for looking at.

## Never

- Never put home-directory paths, email addresses or other personal data in public files.
- Never make anything public depend on `private/`.
- Never add files of `private/` to this repository. It is a separate git repository, so commit them from inside it.
- Never clear or delete an output folder. Overwrite generated files by name.
- Never open, check or change the owner's presets in Bambu Studio's user folder.
- Never let the export write anything into a 3MF file that messes up something for the person who opens it: nothing that changes or replaces their printer, filament or process presets, holds G-code, affects other parts on the plate or makes Bambu Studio show a warning or an error. A file may hold settings of its own parts. See [Object settings in Bambu projects](docs/modeling-rules.md#object-settings-in-bambu-projects).
- Never run `git clean` with `-x` or `-X`. It deletes ignored files that cannot be restored, such as `plans/`, `scratch/` and `*.local.toml`, and with a second `-f` also `private/`.

## Working files

Git ignores `plans/` and `scratch/`.

- Put plans, design notes and progress notes in `plans/`.
- Put throwaway scripts and experiments in `scratch/`.
- Do not refer to files in these folders from anything committed.

## Code and parts

- Read [docs/modeling-rules.md](docs/modeling-rules.md) before changing a project, the template, the layout or code in `src/workshop/`.
- Follow it in project code.
- Use its names and terms in `src/workshop/`.
- Keep in `src/workshop/` only code that two or more projects or the command-line tool use.
- Use pytest for shared tooling.
- Check parts on their meshes, in CAD and in print, not with test suites.
- Write a test only for behaviour whose loss somebody would notice.
- Do not write tests that pin a constant or the wording of a message, or that repeat the implementation.

## Writing

- Read [docs/writing-rules.md](docs/writing-rules.md) before writing or changing a message, docstring, comment or document.

## Commits and pull requests

- Write each commit message as a single line: an imperative summary of at most 72 characters, such as "add a check for private data before publishing".
- Write it all in lower case, including names such as "python" and "github".
- Leave out a type prefix and a final period.
- Do not add a body or trailers.
- Put one logical change in each commit.
- Follow [.github/pull_request_template.md](.github/pull_request_template.md) for the title and description of a pull request.
