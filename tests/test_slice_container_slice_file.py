import json
from pathlib import Path

from workshop.slice.container.slice_file import read_profiles, resolve_profile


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
