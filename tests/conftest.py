import os
import sys
from pathlib import Path

import pytest


@pytest.fixture
def clone(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An empty print-workshop clone, which is also the current folder."""
    # Git sets these for hooks. Inherited here, they would point the test's git commands at this repository.
    for name in [name for name in os.environ if name.startswith("GIT_")]:
        monkeypatch.delenv(name)
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "print-workshop"\n')
    (tmp_path / "projects").mkdir()
    (tmp_path / "private").mkdir()
    monkeypatch.chdir(tmp_path)
    # Every test has its own projects, so modules of the previous test's projects must not be reused.
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.setattr(sys, "modules", dict(sys.modules))
    return tmp_path
