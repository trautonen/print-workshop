# Fit test plate

Test pieces for every fit in `hardware/fits.toml`. Print them once per filament, and correct the clearances there when a fit is wrong. The plate uses the clearances of the `filament` in its `project.toml`, so change that before you build it for another filament.

```sh
uv run workshop build fit-test-plate
```

## Print settings

- 0.4 mm nozzle, 0.2 mm layers, no supports.
- All seven parts fit on one plate and already lie the right way up.
- Use the filament and settings of your real parts.

## What to test

| Fit | Test | Right when |
|---|---|---|
| `screw_hole` | Put each screw through its hole in the lid | It drops through without gripping |
| `screw_head_recess` | Look at each head and the washer in their recesses | They sit flat, and don't stand above the surface |
| `nut_pocket` | Push the nuts into the slots at the front of the base | They go in by hand and don't turn when you tighten the screw |
| `push_together` | Push the pin into its hole | It goes in by hand and stays |
| `drop_in` | Put an SD card in the slot | It goes in and out easily |
| `sliding` | Drop the block into the channel | It slides freely |
| `hinge` | Put the leaf between the ears and the pin through both | It turns freely without much play |

Hardware: M3 x 14 (two), M4 x 14 and M5 x 14 button heads, M4 x 12 slotted cylinder head, 3 x 16 wood screw, two M3 nuts, two M4 nuts, one M5 nut and one M3 washer.

Record each print in [fit-log.md](fit-log.md).
