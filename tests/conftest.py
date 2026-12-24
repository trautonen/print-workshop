import os
import sys
from pathlib import Path

import pytest

PRINTER = """\
name = "Test Printer"

[plate]
width = 200
length = 150

[[nozzle]]
name = "left"
reach_x = [0, 200]
reach_y = [0, 150]
max_height = 180

[[nozzle]]
name = "right"
reach_x = [20, 200]
reach_y = [0, 150]
max_height = 200
"""


@pytest.fixture
def repository(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A print-workshop repository without projects, set up for the printer above, which is also the current folder."""
    # Git sets these for hooks. Inherited here, they would point the test's git commands at this repository.
    for name in [name for name in os.environ if name.startswith("GIT_")]:
        monkeypatch.delenv(name)
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "print-workshop"\n')
    (tmp_path / "projects").mkdir()
    (tmp_path / "private").mkdir()
    (tmp_path / "printers").mkdir()
    (tmp_path / "printers/test.toml").write_text(PRINTER)
    (tmp_path / "settings.local.toml").write_text('printer = "test"\n')
    monkeypatch.chdir(tmp_path)
    # Every test has its own projects, so modules of the previous test's projects must not be reused.
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.setattr(sys, "modules", dict(sys.modules))
    return tmp_path
