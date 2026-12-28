# Nilfisk adapters

Printed adapters that connect a Nilfisk Attix hose to the dust port of a tool. This command builds the adapter for the DeWalt DWE7492 table saw:

```sh
uv run workshop build nilfisk-adapters --config projects/nilfisk-adapters/examples/dewalt_dwe7492.toml
```

## Config

| Key | Default | Meaning |
|---|---|---|
| `tool` | required | Tool whose dust port the spigot of the adapter fits. The only value is `"dewalt-dwe7492"`, for the DeWalt DWE7492 |

## Print settings

- 0.4 mm nozzle and 0.16 mm layers.
- 5 walls and 25 % gyroid infill.
- An outer brim and no supports.
- Print the adapter as it is exported, with the tip of the spigot on the plate and the hose socket up.

## Assembly

The hose clips into the socket, and the spigot pushes into the dust port. No hardware is needed.

## DeWalt DWE7492 spigot

The spigot is 39 mm long. It is 59 mm across at its root and tapers to 56 mm. A chamfer 0.8 mm high narrows the tip face to 54.4 mm.

## Credits

- [Bosch GCM 8 Vacuum Adapter to Nilfilsk Attix](https://www.printables.com/model/215941-bosch-gcm-8-vacuum-adapter-to-nilfilsk-attix) by Sam: the hose socket, redrawn from measurements
