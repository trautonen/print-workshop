# Fit test plate

Test pieces for every fit in `hardware/fits.toml`. Print them once per filament, and correct the clearances there when a fit is wrong. The config file names the filament, which selects the clearances of the test pieces and the filament profile that `workshop slice` slices them with.

```sh
uv run workshop build fit-test-plate --config projects/fit-test-plate/examples/petg.toml
```

## Config

| Key | Default | Meaning |
|---|---|---|
| `filament` | required | `"pla"` or `"petg"`: the filament whose clearances from `hardware/fits.toml` the test pieces use. `workshop slice` slices the test pieces with it |

## Print settings

- PLA or PETG: the one that `filament` in the config names, which is the filament of your real parts.
- 0.4 mm nozzle and 0.2 mm layers.
- All seven parts fit on one plate and already lie the right way up.
- No supports.
- Use the settings of your real parts for the rest.

## Assembly

Push the nuts into the slots at the front of the base, then screw the lid onto the base. The loose test pieces go into the gauge block.

Hardware: M3 x 14 (two), M4 x 14 and M5 x 14 button heads, M4 x 12 slotted cylinder head, 3 x 16 wood screw, two M3 nuts, two M4 nuts, one M5 nut and one M3 washer.

## What to test

| Fit | Test | Right when |
|---|---|---|
| `screw_hole` | Put each screw through its hole in the lid | It drops through without gripping |
| `screw_head_recess` | Look at each head and the washer in their recesses | They sit flat, and do not stand above the surface. The countersunk head ends about 0.3 mm below it |
| `nut_pocket` | Push the nuts into the slots at the front of the base | They go in by hand and do not turn when you tighten the screw |
| `push_together` | Push the pin into its hole | It goes in by hand and stays |
| `drop_in` | Put an SD card in the slot | It goes in and out easily |
| `sliding` | Drop the block into the channel | It slides freely |
| `hinge` | Put the leaf between the ears and the pin through both | It turns freely without much play |

## Examples

- [examples/petg.toml](examples/petg.toml): the test pieces with the clearances of PETG.
- [examples/pla.toml](examples/pla.toml): the test pieces with the clearances of PLA.

## Credits

- [Roboto](https://github.com/googlefonts/roboto-2) by Google, Apache License 2.0: the font of the engravings
