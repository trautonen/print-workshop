# print-workshop

3D-printable parts written as Python code, with their print settings. This repository is not meant as a general CAD framework.

## Setup

Install [uv](https://docs.astral.sh/uv/), then run this in the repository:

```sh
uv sync
uv run workshop --help
```

uv installs Python 3.13 if it is missing.

## Printer

`workshop build` and `workshop check` report every part that does not fit your printer. Choose one from `printers/` in a file named `settings.local.toml`, which git ignores:

```toml
printer = "x2d"
```

A `settings.local.toml` in a project's folder overrides it for that project. The `--printer` option on `workshop build`, `workshop check` or `workshop render` chooses a printer for that run and overrides `settings.local.toml`. To add a printer, add a file to `printers/`.

## Projects

```sh
uv run workshop list
uv run workshop new cable-clip     # Add --private to create it in private/.
uv run workshop build cable-clip   # Writes STEP, STL and 3MF files to build/.
uv run workshop check cable-clip   # Checks the meshes and screw joints without writing files.
```

A parametric project also needs `--config <file.toml>`. `workshop describe <project>` prints its parameters, and its `examples/` folder has files to start from.

Each project is a folder in `projects/` with a `project.toml` that describes it. [docs/modeling-rules.md](docs/modeling-rules.md) explains how its code is laid out.

## Renders

Install the render extra:

```sh
uv sync --extra render
```

A later plain `uv sync` removes the extra again. On Linux, rendering also needs the system packages `libegl1` and `libegl-mesa0`.

```sh
uv run workshop render <project>
uv run workshop render <project> --config <file.toml>
uv run workshop render --all
uv run workshop render <project> --views iso,front,right
```

The command writes PNGs of every part and the assembly with fixed size, colours, lighting and framing. The default views are `iso`, `iso_under`, `front` and `top`. `right` and `bottom` are also available. The assembly is not rendered when the head's parts overlap. With `--against`, when only the base's parts overlap, the assembly is reported as added and the command says why.

Files go in `build/<project>/renders/`, or `build/<project>/<config>/renders/` for a configuration. Each part has a `<part>.<view>.png`, the assembly has an `assembly.<view>.png`, and `renders.json` indexes the output.

```sh
uv run workshop render <project> --against main
```

`--against <git-ref>` writes base/head comparison images named `compare.<part>.png` and prints a Markdown table for the pull request. Paste the table and upload the PNGs into the pull request description. Private projects cannot use `--against`.

## Screws and fits

`hardware/` holds the sizes of screws, nuts and washers, and the clearance that each kind of fit needs.

```sh
uv run workshop hardware list
uv run workshop hardware fits      # Names, clearances and when to use each.
```

List the screw lengths you own in `hardware/stock.local.toml`, which git ignores. A build then stops when a part needs a length you do not have:

```toml
[[screw]]
type = "machine-button"
diameter = 3.0
lengths = [8, 12, 20]
```

## Checks

Pre-commit's pyright check needs the render extra installed with `uv sync --extra render`.

```sh
uv run pre-commit install          # Once, to run the checks on every commit.
uv run pre-commit run --all-files
```

`.agent-kit/catalogue/checks.json` declares CI checks in check-only form except the gitleaks secret scan, which runs only in pre-commit and CI.

`uv run workshop publish-check` looks for private data, such as home-directory paths and photo locations, in every file git would publish.

## Private projects

The `private/` folder is optional and ignored by git. Everything in this repository works without it.

## License

[MIT](LICENSE)
