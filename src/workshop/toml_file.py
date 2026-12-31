"""Reads TOML files and explains their wrong values."""

import tomllib
from pathlib import Path

from pydantic import BaseModel, ConfigDict, TypeAdapter, ValidationError

from workshop.error import WorkshopError

# Pydantic ends the location with this marker when the error is in a dict key and not in its value.
KEY_MARKER = "[key]"

# What is wrong and what to change, keyed on the Pydantic error type. Pydantic reports a missing entry of a
# fixed-length list as missing, and describe_validation_error gives it the extra key missing_entry. The templates take
# as `name` the wrong key, `entry <number> of <key>` for a wrong list entry, or the list that lacks an entry. They take
# `the value` or `the key` as `subject`, the 1-based position of the missing list entry as `number`, and the entries of
# the error's ctx.
VALIDATION_MESSAGES = {
    "missing": ("the key is missing", "Add {name}"),
    "missing_entry": ("the entry is missing", "Add entry {number} to {name}"),
    "extra_forbidden": ("there is no such key", "Remove {name} or check its spelling"),
    "greater_than": ("{subject} is not greater than {gt}", "Give a value greater than {gt}"),
    "greater_than_equal": ("{subject} is less than {ge}", "Give a value of at least {ge}"),
    "less_than": ("{subject} is not less than {lt}", "Give a value less than {lt}"),
    "less_than_equal": ("{subject} is greater than {le}", "Give a value of at most {le}"),
    "literal_error": ("{subject} is not one of the choices", "Choices: {expected}"),
    "enum": ("{subject} is not one of the choices", "Choices: {expected}"),
    "string_pattern_mismatch": ('{subject} does not match the pattern "{pattern}"', "Change {name} to match it"),
    "string_too_short": ("the text is too short", "Give {name} a length of at least {min_length}"),
    "too_short": ("{subject} has too few entries", "Give {name} a length of at least {min_length}"),
    "too_long": ("{subject} has too many entries", "Give {name} a length of at most {max_length}"),
    "string_type": ("{subject} is not text", "Give {name} as text in quotes"),
    "int_parsing": ("{subject} is not a whole number", "Give a whole number"),
    "int_type": ("{subject} is not a whole number", "Give a whole number"),
    "int_from_float": ("{subject} has a fractional part", "Give a whole number"),
    "float_parsing": ("{subject} is not a number", "Give a number"),
    "float_type": ("{subject} is not a number", "Give a number"),
    "finite_number": ("{subject} is not a finite number", "Give a finite number"),
    "bool_parsing": ("{subject} is not true or false", "Give true or false"),
    "bool_type": ("{subject} is not true or false", "Give true or false"),
    "list_type": ("{subject} is not a list", "Give {name} as a list in square brackets"),
    "tuple_type": ("{subject} is not a list", "Give {name} as a list in square brackets"),
    "model_type": ("{subject} is not a table", "Give {name} as a table of keys"),
    "dict_type": ("{subject} is not a table", "Give {name} as a table of keys"),
}


class TomlTable(BaseModel):
    """A table of a TOML file. It refuses unknown keys, changes after loading, infinite numbers and NaN.

    A nested table must derive from it too, because Pydantic does not pass the config on to nested models.
    """

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


def read_file[T](folder: Path, path: str | Path, kind: type[T]) -> T:
    """The content of the file at `path` in `folder` as this type. An absolute `path` ignores `folder`.

    Raises WorkshopError for a file that cannot be read, invalid TOML and values that do not validate. Every line of
    the error starts with `path` as given.
    """
    try:
        return TypeAdapter(kind).validate_python(tomllib.loads((folder / path).read_text(encoding="utf-8")))
    except ValidationError as error:
        raise WorkshopError("\n".join(f"{path}: {line}" for line in describe_validation_error(error))) from error
    except OSError as error:
        # The text of the error itself would name the file a second time.
        reason = str(error.strerror).lower()
        raise WorkshopError(f"{path}: {reason}. Give a file that exists and that you may open") from error
    except UnicodeDecodeError as error:
        raise WorkshopError(f"{path}: the file is not UTF-8. Save it as UTF-8") from error
    except tomllib.TOMLDecodeError as error:
        raise WorkshopError(f"{path}: {lower_first_letter(str(error))}. Correct the TOML") from error


def describe_validation_error(error: ValidationError) -> list[str]:
    """One line per wrong field. List entries count from 1: `box 2: wall: ...`."""
    lines = []
    # Pydantic does not make a calculated default when any key before it in the model is wrong, also a key that the
    # default does not use. The line about the wrong key already says what to do.
    details = [detail for detail in error.errors() if detail["type"] != "default_factory_not_called"]
    for detail in details:
        context = detail.get("ctx", {})
        # Pydantic counts only the entries that validate, so wrong entries also make a long enough list too short.
        if detail["type"] == "too_short" and len(detail["input"]) >= context["min_length"]:
            continue
        location = detail["loc"]
        is_key = location[-1:] == (KEY_MARKER,)
        if is_key:
            location = location[:-1]
        place = ""
        for key in location:
            place += f" {key + 1}" if isinstance(key, int) else f"{': ' if place else ''}{key}"
        entry_number = location[-1] + 1 if location and isinstance(location[-1], int) else None
        error_type = detail["type"]
        if error_type == "missing" and entry_number is not None:
            error_type = "missing_entry"
        name = "the file"
        # A missing entry is not there to be named, so the name is that of its list.
        for key in location[:-1] if error_type == "missing_entry" else location:
            name = f"entry {key + 1} of {name}" if isinstance(key, int) else key
        templates = VALIDATION_MESSAGES.get(error_type)
        if error_type == "value_error" and "error" in context:
            message = str(context["error"])
        elif templates is None:
            wrong = lower_first_letter(detail["msg"].removesuffix("."))
            message = f"{wrong}. Change the key {name}" if is_key else f"{wrong}. Change the value of {name}"
        else:
            values = {key: format_context_value(value) for key, value in context.items()}
            if "expected" in values:
                values["expected"] = values["expected"].replace("'", "").replace(" or ", ", ")
            subject = "the key" if is_key else "the value"
            message = ". ".join(templates).format(**values, name=name, subject=subject, number=entry_number)
        lines.append(f"{place}: {message}" if place else message)
    return lines


def lower_first_letter(text: str) -> str:
    """The text with its first letter in lower case.

    The rest stays as it is, because the text can quote a key of the file.
    """
    return f"{text[:1].lower()}{text[1:]}"


def format_context_value(value: object) -> str:
    """The value as other user messages show it: a number in the `g` format, so 0.0 as 0 and 1e20 as 1e+20."""
    if isinstance(value, int | float) and not isinstance(value, bool):
        return f"{value:g}"
    return str(value)
