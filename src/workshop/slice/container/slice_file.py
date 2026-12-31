"""Slices one 3MF file inside a slicer container.

The arguments are the names of the machine, process and filament profiles, then the layer height and the first layer
height in mm, which replace those of the process profile, and the slicer's name of the plate type, which the process
profile gets. The layer height has to be within the limits that the machine profile gives. The script reads INPUT_FILE
and writes OUTPUT_FILE. It runs with the Python of the image, so it uses only the standard library.
"""

import json
import os
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

INPUT_FILE = Path("/work/input.3mf")
OUTPUT_FILE = Path("/work/output.gcode.3mf")
SLICER_FILE = Path("/opt/slicer/AppRun")
MAX_LOG_LINES = 30
LAYER_HEIGHT_TOLERANCE = 1e-6  # In mm, so that a layer height on a limit passes despite the rounding of floats.
# The keys of an included profile that describe that profile and are not settings.
KEYS_NOT_INCLUDED = ("name", "type")


def main() -> None:
    """Slices the input with the profiles, layer heights and plate type that the arguments give.

    Exits with 1 when no profile has a given name, when the layer height is outside the limits of the machine profile
    and when the slicer fails.
    """
    profiles_folder = Path(os.environ["PROFILES_FOLDER"])
    work_folder = INPUT_FILE.parent
    *profile_names, layer_height, first_layer_height, plate = sys.argv[1:]
    resolved_files = []
    for kind, name in zip(("machine", "process", "filament"), profile_names, strict=True):
        profiles = read_profiles(profiles_folder / kind)
        if name not in profiles:
            sys.exit(
                f'{kind} profile "{name}": there is no such profile. Correct slicer_profile in the file of the printer'
            )
        profile = resolve_profile(profiles, name)
        if kind == "machine":
            check_machine_limits(profile, float(layer_height))
        elif kind == "process":
            profile.update(
                layer_height=layer_height, initial_layer_print_height=first_layer_height, curr_bed_type=plate
            )
        file = work_folder / f"{kind}.json"
        file.write_text(json.dumps(profile), encoding="utf-8")
        resolved_files.append(str(file))
    machine_file, process_file, filament_file = resolved_files
    finished = subprocess.run(
        [
            str(SLICER_FILE),
            *("--load-settings", f"{machine_file};{process_file}"),
            *("--load-filaments", filament_file),
            *("--slice", "0"),
            *("--export-3mf", str(OUTPUT_FILE)),
            str(INPUT_FILE),
        ],
        cwd=work_folder,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )
    if finished.returncode or not OUTPUT_FILE.is_file():
        sys.exit(failure_report(work_folder / "result.json", finished))


def check_machine_limits(machine: Mapping[str, Any], layer_height: float) -> None:
    """Stops with a message when the layer height is outside the limits of a nozzle of the resolved machine profile."""
    lowest = max(float(limit) for limit in machine["min_layer_height"])
    highest = min(float(limit) for limit in machine["max_layer_height"])
    if not lowest - LAYER_HEIGHT_TOLERANCE <= layer_height <= highest + LAYER_HEIGHT_TOLERANCE:
        sys.exit(
            f"machine profile {machine['name']}: its layer heights are {lowest:g} to {highest:g} mm, "
            f"and {layer_height:g} mm is outside them. Change the layer height of the part or --layer-height"
        )


def read_profiles(folder: Path) -> dict[str, dict[str, Any]]:
    """The profiles in the folder and its subfolders, by their names. A file without a name is no profile."""
    profiles = (json.loads(file.read_text(encoding="utf-8")) for file in folder.rglob("*.json"))
    return {profile["name"]: profile for profile in profiles if "name" in profile}


def resolve_profile(profiles: Mapping[str, Mapping[str, Any]], name: str) -> dict[str, Any]:
    """The profile with all of its settings, so that the slicer has no other profile to look up.

    Bambu Studio's command line does not follow `inherits` or `include` itself. The inherited profile applies first,
    then each included profile, then the profile's own keys.
    """
    profile = profiles[name]
    resolved = resolve_profile(profiles, profile["inherits"]) if profile.get("inherits") else {}
    for included_name in profile.get("include", []):
        included = resolve_profile(profiles, included_name)
        resolved.update({key: value for key, value in included.items() if key not in KEYS_NOT_INCLUDED})
    resolved.update(profile)
    resolved.pop("inherits", None)
    resolved.pop("include", None)
    resolved["from"] = "system"
    return resolved


def failure_report(result_file: Path, finished: subprocess.CompletedProcess[bytes]) -> str:
    """The error that the slicer reports in its result file, followed by the end of its log."""
    if result_file.is_file():
        error = json.loads(result_file.read_text(encoding="utf-8"))["error_string"]
    else:
        error = f"the slicer exited with code {finished.returncode} and wrote no result"
    log_end = finished.stdout.decode(errors="replace").splitlines()[-MAX_LOG_LINES:]
    return "\n".join([error, *log_end])


if __name__ == "__main__":
    main()
