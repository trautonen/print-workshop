# Writing rules

How messages, docstrings, comments and prose are worded in this repository.

## Messages

These rules apply to every message that a user sees.

- Follow the form `<kind> <name>: <what is wrong>. <What to change>` in every warning, problem and error.
- Start in lower case.
- Use no final period.
- Use two sentences, not a comma splice.
- List choices as `Xs: a, b`.
- Say what to change in every warning, problem and error.
- In a line of information, state a value and its place, or that nothing was found and within which limit. It needs no advice on what to change.
- Raise `WorkshopError` for an error that a user can fix.
- Raise `ValueError` in a Pydantic validator.
- Let no other exception class reach the user.

A message in this form:

```text
project cable-clip: projects/cable-clip already exists. Choose another name
```

## Docstrings

- Give every public class and every public module-level function in `src/workshop/` and `projects/` a docstring.
- Properties, validator methods and test functions need none.
- Start the docstring of a `check_*` function that is not a CLI command with a third-person verb, also when the function returns a value. Say when it stops, such as `Stops with a message when the range does not end after it starts.`
- Give a function that returns a value a noun-phrase docstring.
- Give a function with effects a docstring with a third-person verb, such as `Prints` or `Checks`.
- Use the imperative only for CLI commands and flags.
- Document class fields with attribute docstrings, not `#` comments.

The first function returns a value and the second has effects:

```python
def find_repository(start: Path) -> Path:
    """The print-workshop repository that contains `start`."""


def report(results: "list[CheckResult]") -> None:
    """Prints the results and their totals, and exits with 1 when there is a problem."""
```

## Comments

- Start every comment and docstring with a capital letter.
- End every comment and docstring with a period, also at the end of a code line.

## Prose

- Write British English: centre, colour, modelled.
- Spell identifiers as [Naming variables](modeling-rules.md#naming-variables) in the modelling rules says.
- Use no contractions in messages and docs.
