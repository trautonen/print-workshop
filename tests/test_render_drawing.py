from pathlib import Path

import pytest
from conftest import LABELLED_BLOCK, AddDemo, RunWorkshop
from render_helper import RENDER_MARKS

pytestmark = RENDER_MARKS


@pytest.mark.parametrize("views", ["nonsense", "iso,nonsense", ""])
def test_render_rejects_an_unknown_view_and_an_empty_list_of_views(
    repository: Path, add_demo: AddDemo, views: str, run: RunWorkshop
):
    add_demo(LABELLED_BLOCK)

    result = run("render", "demo", "--views", views)

    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit)
    assert not (repository / "build").exists()
