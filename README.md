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

A `settings.local.toml` in a project's folder overrides it for that project. The `--printer` option on `workshop build`, `workshop check`, `workshop render` or `workshop slice` chooses a printer for that run and overrides `settings.local.toml`. To add a printer, add a file to `printers/`. A printer needs a `slicer_profile` table only for [slicing](#slices). The table names the machine profile with `machine` and the plate type with `plate`. Its `filament` table gives the filament profile for each filament, and it has a `[[slicer_profile.process]]` entry with `layer_height` and `name` for each process profile.

## Projects

```sh
uv run workshop list
uv run workshop new cable-clip     # Add --private to create it in private/.
uv run workshop build cable-clip   # Writes STEP, STL and 3MF files to build/.
uv run workshop check cable-clip   # Checks meshes and screw joints and measures walls and overhangs, without writing files.
```

A parametric project also needs `--config <file.toml>`. `workshop describe <project>` prints the JSON Schema of its config, and its `examples/` folder has files to start from.

Each project is a folder in `projects/` with a `project.toml` that describes it. [docs/modeling-rules.md](docs/modeling-rules.md) explains how its code is laid out.

### Walls and overhangs

`workshop check` prints two measures of every part whose meshes are closed. It takes them from the meshes, so no slicer is needed. They are information and never fail the check.

- The thinnest wall under 3 mm.
- The largest overhang in one layer: how far the plastic of a layer reaches out from the layer below.

The overhang is measured in layers of 0.2 mm, unless the part sets `layer_height` and `first_layer_height` in project code. `workshop check --layer-height <mm>` replaces these layer heights in every part for one run, the first layer included. The layer height is at least 0.001 mm, the accuracy of the meshes, and a smaller one is refused. `--layer-height` also works with `--config` and `--all`:

```sh
uv run workshop check cable-clip --layer-height 0.12
```

The layer heights of a part serve both `workshop check` and [`workshop slice`](#slices). They are not written into the exported files. You still set the layer height in the slicer, and neither command can see a difference between the layer heights of the part and those that you set there.

Each measure comes with its height and x and y position. These are coordinates of the part as it prints: turned by `print_rotation`, scaled by `xy_scale`, with its lowest point at height 0.

The measures do not see everything, so a part can print badly although they show nothing wrong.

For walls:

- A wall of 3 mm or more is not measured.
- A wall whose sides are more than about 8 degrees from parallel is not measured, such as a rib with sloping sides, even when its thin end is flat.
- An edge that tapers to nothing is not a wall, also when a side is curved. The middle of such a part can still count as a wall with its full thickness where its two sides are parallel.
- The surface is measured at sample points. A thin spot between two of them can be missed or read slightly too thick.
- Text cut into a surface can decide the value.
- A part and its inlays count as one body.

For overhangs:

- A reach of up to 0.025 mm in one layer is left out.
- Roofs that are supported all round are left out.
- A supported roof with a hole in it is left out only when a straight line along the edge of the hole reaches support at both ends, such as the roof of a counterbore. Otherwise the edge of the hole is reported, such as in the roof of a slot that is open at one side (a nut trap with a slot).
- Straight bridges are left out, whatever their length. A bridge may stand out past the sides of its supports by up to one layer height. One that stands out further can be reported as an overhang of half its span.
- Plastic that starts in mid-air above a completely empty layer is left out.
- A last layer thinner than the layer height is left out.
- A part that prints with other layer heights than the measured ones gets different steps in the slicer.

## Renders

Install the render extra:

```sh
uv sync --extra render
```

A later plain `uv sync` removes the extra again. On Linux, renders of views also need EGL, from the system packages `libegl1` and `libegl-mesa0`.

```sh
uv run workshop render <project>
uv run workshop render <project> --config <file.toml>
uv run workshop render --all
uv run workshop render <project> --views iso,front,right
```

The command writes PNGs of every part and the assembly with fixed colours and lighting. The renders of views all have the same width, and the height of each follows the shape of the model in that view, within limits. Each of them names the part and the view and gives the bounding size in mm. The flat views `front`, `top`, `right` and `bottom` also have a scale bar. The default views are `iso`, `iso_under`, `front` and `top`. `right` and `bottom` are also available. A render of views leaves out the assembly when parts of the project overlap, but a cut with `--section` still draws it.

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

The command writes a comparison image named `<part>.compare.png` only for a part that changed. The assembly gets `assembly.compare.png` only when it changed. The image shows each view before, after and with the changed pixels marked. Its title names the part, and its note gives the two versions and the size of the part in the working tree. A part that exists only in the working tree gets `<part>.added.png` instead, and the table names that file. The image shows all rendered views at one scale. Its title names the part as added, and its note gives the bounding size in mm. The renders of views of that part also have `added` in the title. The same holds for the assembly, whose image is `assembly.added.png`, also when it is reported as added because only the base's parts overlap. The command then says why. A removed part gets no image and is only named in the table.

```sh
# Updates the pull request of the current branch.
uv run workshop render <project> --against main --pr
# Updates the pull request with the given number.
uv run workshop render <project> --against main --pr-number <number>
```

`--pr` writes a table of statuses into the Renders section of the pull request of the current branch, followed by one image for each changed or added part or assembly. `--pr-number` does the same for the pull request with the given number, without needing `--pr`. The command adds the section at the end of the description when there is none. For each example or project, the table of statuses lists only the parts that were changed, added or removed, and the assembly when it differs. When something is unchanged, one line counts it. The count includes the assembly when it is compared and unchanged. When `--all` covers more than one example or project, each one has its own heading. Below it are its own count line when something is unchanged, and its own table of statuses and images, each only when there is something to show. An example or project without differences has only its count line, below its heading if it has one, with no table and no images. The table on standard output lists every part with its status, and also the assembly unless parts overlap in the working tree. `--pr` and `--pr-number` need `--against`. Without either of them, the command only prints the table and writes the PNGs to `build/`.

`--pr` and `--pr-number` need an open pull request and the GitHub CLI `gh`, version 2.99.0 or later. Log in with `gh auth login` to an account with push access to the repository. If the description has no Renders section and ends inside a code block or an HTML comment that is not closed, the command stops, because it cannot add the section there. Close the code block or the comment and run the command again.

Each run replaces the whole Renders section. To show several examples or projects, use `--all` in place of both the project name and `--config`, so that one run covers them all. One run can attach at most 50 images, one for each changed or added part or assembly. The command stops when there are more. In that case, render one named project, with one config file if it is parametric.

A status covers only what the rendered views show. A change that none of them shows is reported as unchanged, so choose views with `--views` that show it.

`--against` needs a ref whose `workshop build` has the current command options and whose `project.toml` has the current keys, such as `name`, `entry` and `config`. With an older ref, the base build can fail. The command then stops and shows the error of that build.

`--printer` applies to both the head and the base. For a printer that the ref has in `printers/`, the base uses the file at the ref. For a printer that the ref lacks, it uses the file from the working tree.

### Cuts

```sh
uv run workshop render <project> --section y=25.3
# Shows a window 12 mm wide with its centre at x = 50 and z = 3.
uv run workshop render <project> --section y=25.3 --close-up 50,3,12
```

`--section <axis>=<position>` cuts the model with a plane and draws the faces of the cut, each part in its own colour. It takes `--config` and `--printer` as other renders do.

| Plane | Seen from | To the right | Up |
| --- | --- | --- | --- |
| `x=<position>` | the right | y | z |
| `y=<position>` | the front | x | z |
| `z=<position>` | above | x | y |

`--close-up <right>,<up>,<width>` shows only a window of the cut. The first two numbers are its centre on the two axes of the drawing, and the third is its width. The window has the proportions 4:3, so its height is three quarters of its width.

A drawing is to scale and has rulers in mm in the coordinates of the assembly. The parts are as modelled: they are not turned by `print_rotation` or scaled for shrinkage. Screws, nuts and other hardware are drawn in the assembly only.

The drawings all have the same width as the renders of views, and the height of each follows the shape of the cut or the close-up, within limits. Each drawing names the part or the assembly and the plane, and gives the extents in mm of what it shows, first along the axis to the right and then along the axis up. Its legend names each part and the hardware.

In the drawing of a single part, a line inside an area of one colour is an edge that lies in the plane, such as a side of a slot when the plane meets its roof or floor. Move the plane slightly to see which side of such an edge is open. That drawing shows only the lines of its part. In the drawing of the assembly, the line can also be the outline of another part or of a piece of hardware, such as a screw in its nut or the parts under an overlap.

For each pair of neighbouring parts, the command prints the gap, or that the parts touch or overlap. Two parts are neighbours when at least one of the shortest lines between them in the cut runs through no third part, even if a third part blocks the others. The drawing of the assembly marks the smallest gap between parts that are apart with a dimension or, when the gap is too narrow in the image, with a ring. It gives the value and the two parts of that gap under the title. It fills overlapping areas in magenta and names them `overlap` in the legend. Touching parts have no mark, so read the printed lines to find them.

- A gap is the shortest distance between the two parts within the cut and the close-up, not within the whole assembly. A cut in another place can show a smaller one.
- The shortest distance is square to a sloped face, so a clearance that is measured horizontally reads smaller there.
- The search for neighbours can miss an opening in a third part that is narrower than 0.05 mm.
- A line up to about 0.003 mm longer than the shortest distance counts as a shortest line too. So two parts can be neighbours when a narrow third part covers only the closest point of a curve. Close to this limit, a line may or may not count.
- Hardware is not measured.
- The command does not judge whether a fit is right.

`storage-grid` and `gridfinity` put every box at the origin, because their configs do not say where a box stands. The fit of a box in the frame or baseplate therefore shows only with a config whose box lines up with the cells there, such as a 2x2 box in a 4x4 frame of `storage-grid`. A box of `gridfinity` also stands level with the underside of the baseplate instead of seated in it, so the two overlap. The fits between the pieces of a frame and between the tiles of a baseplate show without a box.

The files go in the same `renders/` folder as other renders. A cut at `y=25.3` writes `<part>.section-y25.3.png` for each part that it meets and `assembly.section-y25.3.png`. With `--close-up 50,3,12`, the names end in `.section-y25.3.close-up_50_3_12.png`, and only the parts inside the window get a file of their own.

`--section` cannot be combined with `--all`, `--views`, `--against`, `--pr` or `--pr-number`.

## Slices

Slicing is optional and runs only when you ask for it, for example to look at bridges, wall starts and painted seams before printing. No other command needs it.

It needs Docker Desktop on macOS or Docker Engine on Linux, and a printer with a `slicer_profile` table. macOS is not tested. The first use of a slicer builds its image and downloads the slicer, which takes several minutes. The slicer always runs as `linux/amd64`, because Bambu Studio has no Linux build for arm64 and every machine should run the same program. On Apple silicon it is emulated and therefore slower.

```sh
uv run workshop slice <project>
uv run workshop slice <project> --config <file.toml>
uv run workshop slice --all
uv run workshop slice <project> --slicer orca        # OrcaSlicer in place of Bambu Studio.
uv run workshop slice <project> --layer-height 0.12  # Slices every part with 0.12 mm layers.
uv run workshop slice <project> --layer 51           # Also draws the whole 51st layer counted from the plate.
uv run workshop slice <project> --layer-z 10.2       # Also draws the whole layer at 10.2 mm above the plate.
```

The command builds and checks each project, then slices its 3MF files. A project whose checks find a problem is not sliced.

Each part is sliced with its `layer_height` and `first_layer_height`, which are 0.2 mm when the part sets none. `--layer-height <mm>` replaces both in every part for one run, as in [`workshop check`](#walls-and-overhangs). The slice uses exactly these two heights.

The `layer_height` of a part, or `--layer-height`, also selects the process profile: the one that the printer file lists with the closest layer height. Of two equally close profiles, the one with the thinner layers is selected. The parts of one run can therefore get different profiles. When no listed profile has the requested layer height, another line names the closest one that was used.

The filament of a part selects its filament profile from the `filament` table of the printer file. A part that sets no filament is PLA. A filament without an entry in the table stops the command before the project of the part is sliced. Inlays are sliced with the filament of their part.

The command prints the machine profile and the plate at the start. After the path of each sliced file, it prints the process profile, the filament profile and both heights.

A layer height outside the limits of the machine profile, which are 0.08 to 0.28 mm for the X2D, stops the command, whether it comes from the `layer_height` of a part or from `--layer-height`. `first_layer_height` is not checked against them.

All other process settings come from the selected process profile, with two exceptions. The plate type comes from `plate` in the printer file. The 3MF file of a part holds its own object settings, each only for the parts that set it: the brim type of a part with painted brim ears, its brim gap when the part gives one, the bridge direction and the wall generator. [Object settings in Bambu projects](docs/modeling-rules.md#object-settings-in-bambu-projects) describes these settings.

The three options with "layer" in their name do different things:

- `--layer-height` sets how thick the layers are.
- `--layer` picks the nth layer to draw.
- `--layer-z` picks the layer to draw by its height above the plate.

Sliced files and images go in `build/<project>/sliced/`, or `build/<project>/<config>/sliced/` with a config file:

- `<part>.<slicer>.gcode.3mf` is the sliced file.
- `<part>.<slicer>.layer-z<z>.findings.png` is drawn for each layer with a finding. It shows close-ups from above.
- `<part>.<slicer>.layer-z<z>.png` is a whole layer that `--layer` or `--layer-z` asks for.

`<z>` is the top of the layer in mm above the plate. `--layer` takes a layer number, where layer 1 is the first layer on the plate, as in the previews of Bambu Studio and OrcaSlicer. `--layer-z` draws the layer that contains the given height, so `<z>` can differ from the height you type. You can give both options together. The command prints the layer number of each image after its path.

The title of an image names the part, the layer number and the z of the layer, and the note under it names the slicer. The images colour each line by its kind and draw the outline of the layer below. A legend explains the colours and marks.

In an image of findings, each close-up has the measured value, the x and y of its place on the plate, a ring at that place and a scale bar. The image of a layer with a single finding also shows the whole layer with the place marked. Each kind of finding has a close-up only of its worst place on a layer, so a layer can have more places than its image shows.

An image of a whole layer has rulers that give plate coordinates, the same coordinates in which the command reports findings.

A run overwrites files by name and leaves the images of earlier runs in the folder.

The command reports these findings, each with its worst place in plate coordinates. A warning also gives the number of cases.

| Finding | Level |
|---|---|
| A bridge line ends over air. | Warning |
| The longest stretch of a bridge over air. | Information |
| A wall loop starts over air. | Warning |
| A wall loop passes the painted seam and starts away from it. | Warning |

A run without warnings does not show that a part prints. A bridge line end counts as supported when it touches an earlier line of its own layer that is not itself a bridge line, and both slicers print walls first. A roof can therefore fail in print without any warning, with only the information line to point at it. Look at the image of every long stretch.

Use the sliced files for inspection and not for printing, because they are sliced with system profiles and not with your own presets. OrcaSlicer 2.5.5 ignores painted brim ears.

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

The hooks and `.agent-kit/catalogue/checks.json` use the same name for the same check. The file declares the checks in check-only form and leaves out the gitleaks secret scan, which runs only in pre-commit and CI. In CI, the `repository-check` job runs the hooks and scans the full history for secrets with gitleaks, and the `workshop-check` job checks every example.

`uv run workshop publish-check` looks for private data, such as home-directory paths and photo locations, in every file git would publish.

## Private projects

The `private/` folder is optional and ignored by git. Everything in this repository works without it.

## License

[MIT](LICENSE)
