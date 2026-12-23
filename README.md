# print-workshop

3D-printable parts written as Python code, with print presets and printer configs. This repository is not meant as a general CAD framework.

## Setup

Install [uv](https://docs.astral.sh/uv/), then run this in the repository:

```sh
uv sync
uv run workshop --help
```

uv installs Python 3.13 if it is missing.

## Checks

```sh
uv run pre-commit install          # once, to run the checks on every commit
uv run pre-commit run --all-files
```

`uv run workshop publish-check` looks for private data, such as home-directory paths and photo locations, in every file git would publish.

## Private projects

The `private/` folder is optional and ignored by git. Everything in this repository works without it.

## License

[MIT](LICENSE)
