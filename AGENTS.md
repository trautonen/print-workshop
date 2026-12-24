# Rules for working in this repository

1. Run everything through uv: `uv sync`, `uv run workshop`, `uv run pre-commit run --all-files`.
2. `src/workshop/` holds only code that two or more projects or the command-line tool use.
3. Public files contain no home-directory paths, email addresses or other personal data. Nothing public depends on `private/`.
4. `private/` is a separate git repository. Commit its files from inside it. Never add them to this one.
5. Never clear or delete an output folder. Overwrite generated files by name.
6. Never open, check or change the owner's presets inside Bambu Studio's user folder.
7. Never write G-code, filament values or preset values into a Bambu project.
8. pytest is for shared tooling. Parts are checked on their meshes, in CAD and in print, not with test suites. A test covers behaviour whose loss somebody would notice. Do not write tests that pin a constant or the wording of a message, or that repeat the implementation.
9. Plans, design notes and progress notes go in `plans/`. Throwaway scripts and experiments go in `scratch/`. Git ignores both folders, so nothing committed refers to files in them.
10. Commit messages are a single line: an imperative summary of at most 72 characters, all in lower case including names such as "python" and "github", without a type prefix or a final period: "add a check for private data before publishing". Do not add a body or trailers. Each commit contains one logical change.
11. Never run `git clean` with `-x` or `-X`. It deletes ignored files that this repository cannot restore, such as `plans/`, `scratch/` and `*.local.toml`, and with a second `-f` also `private/`.
12. Project code follows [docs/modeling-rules.md](docs/modeling-rules.md): layout, naming and what `build` returns. Code in `src/workshop/` uses the same names and terms.
13. Take every clearance from a named fit that `uv run workshop hardware fits` lists, and every screw size from `hardware/`. Never type such a number into a project. If no fit is right, the parameter's comment says why.
14. Every comment and docstring starts with a capital letter and ends with a period, also at the end of a code line.
15. `src/workshop/template/`, `docs/modeling-rules.md` and every project follow one layout. A change to the layout changes all three together.
16. Messages that a user sees follow `<kind> <name>: <what is wrong>. <What to change>`. Start in lower case and use no final period. Use two sentences, not a comma splice. List choices as `Xs: a, b`. Every message says what to change. Errors that a user can fix are `WorkshopError`. Pydantic validators raise `ValueError`. No other exception class reaches the user.
17. A function that returns a value has a noun-phrase docstring. A function with effects has a docstring with a third-person verb, such as `Prints` or `Checks`. Only CLI commands and flags use the imperative. Class fields have attribute docstrings, not `#` comments.
18. Prose uses British English: centre, colour, modelled. The American `center` appears only in identifiers to match build123d. Messages and docs use no contractions.
