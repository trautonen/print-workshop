# Nilfisk adapters

Printed adapters that connect a Nilfisk Attix hose to the dust port of a tool. This command builds the adapter for the Bosch GCM 8 SJL mitre saw:

```sh
uv run workshop build nilfisk-adapters --config projects/nilfisk-adapters/examples/bosch_gcm_8_sjl.toml
```

This command builds the adapter for the DeWalt DWE7492 table saw:

```sh
uv run workshop build nilfisk-adapters --config projects/nilfisk-adapters/examples/dewalt_dwe7492.toml
```

## Config

| Key | Default | Meaning |
|---|---|---|
| `tool` | required | Tool whose dust port the spigot of the adapter fits. `"bosch-gcm-8-sjl"` is the Bosch GCM 8 SJL, and `"dewalt-dwe7492"` is the DeWalt DWE7492 |

## Print settings

Both adapters:

- 0.4 mm nozzle and 0.16 mm layers.
- 5 walls and 25 % gyroid infill.

Bosch GCM 8 SJL:

- PETG.
- A higher nozzle temperature helps the layers of the clips bond.
- Print the adapter as it is exported, with the hose end on the plate and the spigot up.
- Support inside the hose socket, under the hose stop and under the mouth step.
- Support outside, between the collar edge and the flat top of each hook.
- No support in the channels behind the clips or in the gap under the skin of the collar. Automatic support can be placed there, so check the preview in the slicer.

DeWalt DWE7492:

- An outer brim and no supports.
- Print the adapter as it is exported, with the tip of the spigot on the plate and the hose socket up.

## Assembly

The hose clips into the socket, and the spigot pushes into the dust port. No hardware is needed.

The hooks of the Bosch adapter click into the lock windows of the port. To release the adapter, press both hooks in.

## Bosch GCM 8 SJL spigot

The sleeve is 24.4 mm long from its tip to the edge of the collar. It is 44.9 mm across at the tip and 45.0 mm at the collar. A 45 degree chamfer 1.5 mm high narrows the tip face to about 41.9 mm. The collar is 49.4 mm across.

The clip pockets of the hose socket, which take the clips of the hose, are on the same sides as the clips for the saw. On these two sides, the airway wall is one flat face from the tip of the sleeve to the hose stop.

Each clip gets thicker from its hook to its root. The corner between the flat top of the hook and the outer face of the clip is rounded.

Each clip moves in a channel. Below the clip, the floor of the channel slopes outwards. Dust in the channel falls out past the chamfer at the tip of the sleeve. A closed wall keeps the slits beside the clip apart from the airway.

Limits:

- Dust leaves a channel only by gravity or moving air.
- The 45 mm inside diameter of the port comes from a web page and is not measured.

## DeWalt DWE7492 spigot

The spigot is 39 mm long. It is 59 mm across at its root and tapers to 56 mm. A chamfer 0.8 mm high narrows the tip face to 54.4 mm.

Between the mating face, where the spigot joins the hose socket, and the hose stop, the round throat turns into two flat sides without a ledge.

## Credits

- [Bosch GCM 8 Vacuum Adapter to Nilfilsk Attix](https://www.printables.com/model/215941-bosch-gcm-8-vacuum-adapter-to-nilfilsk-attix) by Sam, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/): the hose socket and the Bosch spigot redrawn from measurements, with different flat sides of the throat, with a wider mouth, wider clip pockets at the mouth, narrower guide blocks between the clip pockets and the key grooves and key groove floors that slope to meet the wall of the mouth in the hose socket, and with new clips, a sleeve slightly smaller in diameter and the hose socket turned by 90 degrees against the spigot in the Bosch adapter
