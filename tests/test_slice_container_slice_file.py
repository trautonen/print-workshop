import json
from pathlib import Path

import pytest

from workshop.slice.container.slice_file import check_machine_limits, read_profiles, resolve_profile


def test_a_profile_overrides_its_includes_which_override_what_it_inherits(tmp_path: Path):
    base = {"name": "base", "type": "filament", "speed": "base", "cooling": "base", "temperature": "base"}
    template = {"name": "template", "type": "other", "cooling": "template", "temperature": "template"}
    own = {"name": "own", "inherits": "base", "include": ["template"], "temperature": "own"}
    for profile in (base, template, own):
        (tmp_path / f"{profile['name']}.json").write_text(json.dumps(profile))

    resolved = resolve_profile(read_profiles(tmp_path), "own")

    assert resolved == {
        "name": "own",
        "type": "filament",
        "from": "system",
        "speed": "base",
        "cooling": "template",
        "temperature": "own",
    }


def test_a_layer_height_may_be_on_a_limit_of_the_machine_but_not_outside():
    machine = {"name": "machine", "min_layer_height": ["0.08", "0.08"], "max_layer_height": ["0.28", "0.28"]}

    check_machine_limits(machine, 0.28)

    with pytest.raises(SystemExit):
        check_machine_limits(machine, 0.32)
