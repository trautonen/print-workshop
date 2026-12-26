"""Creates a project from the template."""

import keyword
import re
import sys
from importlib.resources import files
from pathlib import Path
from string import Template

from workshop.error import WorkshopError
from workshop.project import PRIVATE_FOLDER, PROJECT_NAME_PATTERN, PUBLIC_FOLDER, SETTINGS_FILE

TEMPLATE_FILES = {
    SETTINGS_FILE: "project.toml.template",
    "README.md": "README.md.template",
    "src/$module/__init__.py": "__init__.py.template",
    "src/$module/parameters.py": "parameters.py.template",
    "src/$module/bracket.py": "bracket.py.template",
    "src/$module/assembly.py": "assembly.py.template",
}


def create_project(repository: Path, name: str, *, private: bool) -> Path:
    """Writes a new project from the template and returns its folder."""
    if not re.match(PROJECT_NAME_PATTERN, name):
        raise WorkshopError(
            f'project "{name}": the name is not valid. Use lower-case letters, digits and hyphens, such as cable-clip'
        )
    module = name.replace("-", "_")
    if keyword.iskeyword(module) or module in sys.stdlib_module_names:
        raise WorkshopError(f'project {name}: Python has its own meaning for "{module}". Choose another name')
    if private and not (repository / PRIVATE_FOLDER).is_dir():
        raise WorkshopError(f"there is no {PRIVATE_FOLDER}/ folder. Clone the private repository there first")
    for parent in (PUBLIC_FOLDER, PRIVATE_FOLDER):
        if (repository / parent / name).exists():
            raise WorkshopError(f"project {name}: {parent}/{name} already exists. Choose another name")

    folder = repository / (PRIVATE_FOLDER if private else PUBLIC_FOLDER) / name
    values = {"name": name, "module": module}
    for target, source in TEMPLATE_FILES.items():
        path = folder / Template(target).substitute(values)
        path.parent.mkdir(parents=True, exist_ok=True)
        text = files("workshop").joinpath("template", source).read_text(encoding="utf-8")
        path.write_text(Template(text).substitute(values), encoding="utf-8")
    return folder
