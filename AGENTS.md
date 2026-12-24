# Rules for working in this repository

1. Run everything through uv: `uv sync`, `uv run workshop`, `uv run pre-commit run --all-files`.
2. `src/workshop/` holds only code that two or more projects or the command-line tool use.
3. Public files contain no home-directory paths, email addresses or other personal data. Nothing public depends on `private/`.
4. `private/` is a separate git repository. Commit its files from inside it. Never add them to this one.
5. Never clear or delete an output folder. Overwrite generated files by name.
6. Never open, check or change the owner's presets inside Bambu Studio's user folder.
7. Never write G-code, filament values or preset values into a Bambu project.
8. pytest is for shared tooling. Parts are checked on their meshes, in CAD and in print, not with test suites. A test covers behavior whose loss somebody would notice. Do not write tests that pin a constant or the wording of a message, or that repeat the implementation.
9. Plans, design notes and progress notes go in `plans/`. Throwaway scripts and experiments go in `scratch/`. Git ignores both folders, so nothing committed refers to files in them.
10. Commit messages are a single line: an imperative summary of at most 72 characters, all in lower case including names such as "python" and "github", without a type prefix or a final period: "add a check for private data before publishing". Do not add a body or trailers. Each commit contains one logical change.
11. Never run `git clean` with `-x` or `-X`. It deletes ignored files that this repository cannot restore, such as `plans/`, `scratch/` and `*.local.toml`, and with a second `-f` also `private/`.
12. Code of a part follows [docs/modeling-rules.md](docs/modeling-rules.md): layout, naming, and what `build` returns.
13. Take every clearance from a named fit that `uv run workshop hardware fits` lists, and every screw size from `hardware/`. Never type such a number into a project. If no fit is right, the parameter's comment says why.
14. Every comment and docstring starts with a capital letter and ends with a period, also at the end of a code line.
