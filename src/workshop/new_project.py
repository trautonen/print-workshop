"""Creates a project from the template."""

import keyword
import re
import sys
from importlib.resources import files
from pathlib import Path
from string import Template

from workshop.errors import WorkshopError
from workshop.projects import PRIVATE_FOLDER, PROJECT_NAME_PATTERN, PUBLIC_FOLDER, SETTINGS_FILE

TEMPLATE_FILES = {
    SETTINGS_FILE: "project.toml.template",
    "README.md": "README.md.template",
    "fit-log.md": "fit-log.md.template",
    "src/$module.py": "module.py.template",
}


def create_project(clone: Path, name: str, *, private: bool) -> Path:
    if not re.match(PROJECT_NAME_PATTERN, name):
        raise WorkshopError(f"{name} is not a project name. Use lower-case letters, digits and hyphens: cable-clip")
    module = name.replace("-", "_")
    if keyword.iskeyword(module) or module in sys.stdlib_module_names:
        raise WorkshopError(f"{name} can't be used, because Python has its own meaning for {module}")
    if private and not (clone / PRIVATE_FOLDER).is_dir():
        raise WorkshopError(f"there is no {PRIVATE_FOLDER}/ folder. Clone the private repository there first")
    for parent in (PUBLIC_FOLDER, PRIVATE_FOLDER):
        if (clone / parent / name).exists():
            raise WorkshopError(f"{parent}/{name} already exists")

    folder = clone / (PRIVATE_FOLDER if private else PUBLIC_FOLDER) / name
    values = {"name": name, "module": module}
    for target, source in TEMPLATE_FILES.items():
        path = folder / Template(target).substitute(values)
        path.parent.mkdir(parents=True, exist_ok=True)
        text = files("workshop").joinpath("template", source).read_text(encoding="utf-8")
        path.write_text(Template(text).substitute(values), encoding="utf-8")
    return folder
