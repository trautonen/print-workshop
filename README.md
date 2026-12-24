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

A `settings.local.toml` in a project's folder overrides it for that project. The `--printer` option on `workshop build` and `workshop check` chooses a printer for that run and overrides `settings.local.toml`. To add a printer, add a file to `printers/`.

## Projects

```sh
uv run workshop list
uv run workshop new cable-clip     # Add --private to create it in private/.
uv run workshop build cable-clip   # Writes STEP, STL and 3MF files to build/.
uv run workshop check cable-clip   # Checks the meshes and screw joints without writing files.
```

A parametric project also needs `--config <file.toml>`. `workshop describe <project>` prints the JSON Schema of its config, and its `examples/` folder has files to start from.

Each project is a folder in `projects/` with a `project.toml` that describes it. [docs/modeling-rules.md](docs/modeling-rules.md) explains how its code is laid out.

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
