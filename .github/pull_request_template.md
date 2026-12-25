<!-- Title: One lower-case imperative line, at most 72 characters, with no type prefix or final period. -->

<!-- Describe what changes and why, and which projects and parts it touches. -->

## Verification

- `uv run pre-commit run --all-files`:
- `uv run workshop check <project>` (a parametric project also needs `--config <file.toml>`): problems: , warnings:
- Test print: part: , filament: , printer: , measured dimension: , expected value:

## Renders

<!-- Required when the geometry of any part changes, including through shared code in src/workshop/. After you open the pull request, run `uv run workshop render <project> --against main --pr`, which fills in this section. A parametric project also needs `--config <file.toml>`. When several examples or projects show the change, use `--all` in place of the project name and `--config`, because each run replaces the section. If no geometry changes, write 'No geometry changes' and say how you know. -->

## Checklist

- [ ] No home-directory paths, email addresses or other personal data.
- [ ] Nothing public imports, reads or links to private/.
- [ ] Clearances come from a named fit and screw sizes from hardware/.
- [ ] No G-code, filament or preset values in any 3MF.
- [ ] README, docs/modeling-rules.md and project READMEs match the change.
