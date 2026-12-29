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

A `settings.local.toml` in a project's folder overrides it for that project. The `--printer` option on `workshop build`, `workshop check`, `workshop render` or `workshop slice` chooses a printer for that run and overrides `settings.local.toml`. To add a printer, add a file to `printers/`. A printer needs a `slicer_profile` table only for [slicing](#slices).

## Projects

```sh
uv run workshop list
uv run workshop new cable-clip     # Add --private to create it in private/.
uv run workshop build cable-clip   # Writes STEP, STL and 3MF files to build/.
uv run workshop check cable-clip   # Checks the meshes and screw joints without writing files.
```

A parametric project also needs `--config <file.toml>`. `workshop describe <project>` prints the JSON Schema of its config, and its `examples/` folder has files to start from.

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

The command writes PNGs of every part and the assembly with fixed size, colours, lighting and framing. The default views are `iso`, `iso_under`, `front` and `top`. `right` and `bottom` are also available. The assembly is not rendered when parts of the project overlap.

Files go in `build/<project>/renders/`, or `build/<project>/<config>/renders/` with a config file. `<config>` is the name of the config file without `.toml`. The config file is the one given to `--config` or, with `--all`, each file in the `examples/` folder of a parametric project. Each part has a `<part>.<view>.png`, the assembly has an `assembly.<view>.png`, and `renders.json` indexes the output. A run overwrites files by name and leaves the other images of earlier runs in the folder. The folder's `renders.json` lists only the images of the last run that wrote to it.

```sh
uv run workshop render <project> --against main
```

`--against <git-ref>` compares two versions of the project and prints a Markdown table. The head is the working tree, including uncommitted changes. The base is the commit that the given ref names. Private projects cannot use `--against`.

The comparison treats the base as empty in these cases:

- The ref has no project in the same folder.
- The project has another name at the ref.
- The config file, from `--config` or `--all`, is in the repository but does not exist at the ref.
- The project takes a config file at the ref but none in the working tree.
- The project takes a config file in the working tree but none at the ref.

Every part is then reported as added, and the command prints the reason. The assembly is reported as added too, unless parts of the project overlap in the working tree. The table leaves the assembly out in that case.

The command writes a base/head comparison image named `<part>.compare.png` only for each part that changed or was added. The assembly gets `assembly.compare.png` under the same condition. When only the base's parts overlap, the assembly is reported as added and the command says why.

```sh
# Updates the pull request of the current branch.
uv run workshop render <project> --against main --pr
# Updates the pull request with the given number.
uv run workshop render <project> --against main --pr-number <number>
```

`--pr` writes a table and the comparison images into the Renders section of the pull request of the current branch. `--pr-number` does the same for the pull request with the given number, without needing `--pr`. The command adds the section at the end of the description when there is none. For each example or project, the table in the section lists only the parts that were changed, added or removed, and the assembly when it differs. When something is unchanged, one line counts it. The count includes the assembly when it is compared and unchanged. When `--all` covers more than one example or project, each one has its own heading. Below it are its own count line when something is unchanged, and its own table and images when something differs. An example or project without differences has only its count line, below its heading if it has one, and no table or images. The table on standard output lists every part with its status, and also the assembly unless parts overlap in the working tree. `--pr` and `--pr-number` need `--against`. Without either of them, the command only prints the table and writes the PNGs to `build/`.

`--pr` and `--pr-number` need an open pull request and the GitHub CLI `gh`, version 2.99.0 or later. Log in with `gh auth login` to an account with push access to the repository. If the description has no Renders section and ends inside a code block or an HTML comment that is not closed, the command stops, because it cannot add the section there. Close the code block or the comment and run the command again.

Each run replaces the whole Renders section. To show several examples or projects, use `--all` in place of both the project name and `--config`, so that one run covers them all. One run can attach at most 50 images. Above that limit, render one named project, with one config file if it is parametric.

A status covers only what the rendered views show. A change that none of them shows is reported as unchanged, so choose views with `--views` that show it.

`--against` needs a ref whose `workshop build` has the current command options and whose `project.toml` has the current keys, such as `name`, `entry` and `config`. With an older ref, the base build can fail. The command then stops and shows the error of that build.

`--printer` applies to both the head and the base. For a printer that the ref has in `printers/`, the base uses the file at the ref. For a printer that the ref lacks, it uses the file from the working tree.

## Slices

Slicing is optional and runs only when you ask for it, for example to look at bridges, wall starts and painted seams before printing. No other command needs it.

It needs Docker Desktop on macOS or Docker Engine on Linux, and a printer with a `slicer_profile` table. macOS is not tested. The first use of a slicer builds its image and downloads the slicer, which takes several minutes. The slicer always runs as `linux/amd64`, because Bambu Studio has no Linux build for arm64 and every machine should run the same program. On Apple silicon it is emulated and therefore slower.

```sh
uv run workshop slice <project>
uv run workshop slice <project> --config <file.toml>
uv run workshop slice --all
uv run workshop slice <project> --slicer orca   # OrcaSlicer in place of Bambu Studio.
uv run workshop slice <project> --layer 51      # Also draws the whole 51st layer counted from the plate.
uv run workshop slice <project> --layer-z 10.2  # Also draws the whole layer at 10.2 mm above the plate.
```

The command builds and checks each project, then slices its 3MF files. A project whose checks find a problem is not sliced.

Sliced files and images go in `build/<project>/sliced/`, or `build/<project>/<config>/sliced/` with a config file:

- `<part>.<slicer>.gcode.3mf` is the sliced file.
- `<part>.<slicer>.z<z>.png` is drawn for each layer with a finding. It shows close-ups from above.
- `<part>.<slicer>.z<z>.layer.png` is a whole layer that `--layer` or `--layer-z` asks for.

`<z>` is the top of the layer in mm above the plate. `--layer` takes a layer number, where layer 1 is the first layer on the plate, as in the previews of Bambu Studio and OrcaSlicer. `--layer-z` draws the layer that contains the given height, so `<z>` can differ from the height you type. You can give both options together. The command prints the layer number of each image after its path.

The images colour each line by its kind and draw the outline of the layer below. Each kind of finding has a close-up only of its worst place on a layer, so a layer can have more places than its image shows. A run overwrites files by name and leaves the images of earlier runs in the folder.

The command reports these findings, each with its worst place in plate coordinates. A warning also gives the number of cases.

| Finding | Level |
|---|---|
| A bridge line ends over air. | Warning |
| The longest stretch of a bridge over air. | Information |
| A wall loop starts over air. | Warning |
| A wall loop passes the painted seam and starts away from it. | Warning |

A run without warnings does not show that a part prints. A bridge line end counts as supported when it touches an earlier line of its own layer that is not itself a bridge line, and both slicers print walls first. A roof can therefore fail in print without any warning, with only the information line to point at it. Look at the image of every long stretch.

Every slice uses the system profiles that the printer file names, with PLA as the filament, whatever filament the part is designed for. Both slicers default to the Cool Plate and heat the bed to 35 degrees, so use the sliced files for inspection and not for printing. OrcaSlicer 2.5.5 ignores painted brim ears.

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

The local checks skip the render tests when the render extra or, on Linux, EGL is missing. CI always runs them. [Renders](#renders) describes the installation.

`.agent-kit/catalogue/checks.json` declares CI checks in check-only form except the gitleaks secret scan, which runs only in pre-commit and CI.

`uv run workshop publish-check` looks for private data, such as home-directory paths and photo locations, in every file git would publish.

## Private projects

The `private/` folder is optional and ignored by git. Everything in this repository works without it.

## License

[MIT](LICENSE)
