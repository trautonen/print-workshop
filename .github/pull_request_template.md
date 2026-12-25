<!-- Title: One lower-case imperative line, at most 72 characters, with no type prefix or final period. -->

<!-- Start with two or three plain sentences for a reader who has not seen the code: what was wrong or missing, and what is different now. -->

## What changes

<!-- One bullet for each change that a user of the parts or the tool notices, as before and after, with numbers where there are any. Leave out what the diff already shows. -->

## Requirements and limits

<!-- What the change needs, what it does not cover, and what it does not fit or work with, such as parts that are already printed. Write facts in the present tense that stay true after the merge. Write "None" when there are none. -->

## Proof

<!-- One line for each claim that matters. Use ✅ for what was checked, with how and the result. Use ❗ for what was not or could not be tested, with the reason and what would settle it. Delete the examples. -->

- ✅ **Boxes of every size rest at the same height.** Measured on the meshes of 1x1, 2x1 and 3x2 boxes, equal within 0.001 mm.
- ❗ **Fit in PETG is not tested.** Nothing is printed yet. A 4x1 box on a PLA baseplate would settle it.

<!-- Optional: when images help to understand a change of shape, run `uv run workshop render <project> --against main --pr` after you open the pull request. It adds a Renders section. A parametric project also needs `--config <file.toml>`. To cover several examples or projects in one run, use `--all` in place of the project name and `--config`. -->
