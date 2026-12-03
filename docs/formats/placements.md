# Format: placements.yaml

`placements.yaml` says which static objects stand where in an interior. It sits next to the interior's mesh:

```text
packs/<pack>/interiors/<interior>/
├── mesh.glb            walls, floor, ceiling, collision, fixed lights
├── placements.yaml     this file
└── provenance.yaml
```

The file is optional. An interior without one is an empty room.

## Example

The testbed room, `packs/testbed/interiors/test_room/placements.yaml`:

```yaml
table:
  object: testbed/static/tables/test_table
  at: [0.0, 0.0, 0.0]
  facing: 0

lamp:
  object: testbed/static/lamps/ceiling_lamp
  at: [0.0, 3.0, 0.0]        # hangs from the ceiling above the table
```

## Structure

The file is a map. Each key is an **instance name**, and its value describes one placed object.

```yaml
<instance name>:
  object: <static object ID>     # or npc: <NPC ID>, never both
  at: [x, y, z]
  facing: <degrees>
  tint: [r, g, b]
  variant: <variant name>
```

### Instance name

- Unique within the file. YAML keys are unique by definition.
- Lowercase snake\_case, such as `bar_table` or `front_door`.
- It names this particular object. Behaviors will use it to say "the bar table", not just "a table".

### Fields

| Field | Required | Type | Default | Meaning |
| --- | --- | --- | --- | --- |
| `object` | one of `object`, `npc` | ID | | The static object to place: its path under `packs/` without extension, such as `testbed/static/tables/test_table`. Its folder must contain `mesh.glb`. |
| `npc` | one of `object`, `npc` | ID | | The NPC to place: an NPC file's ID, such as `core/npc/john` for `packs/core/npc/john.yaml`. The character's feet are at `at`, and `facing: 0` faces +Z. `tint` and `variant` do not apply. |
| `at` | no | 3 numbers | `[0, 0, 0]` | Position in metres: `[x, y, z]`, see Coordinates. |
| `facing` | no | number | `0` | Rotation in degrees around the vertical axis. Positive turns counter-clockwise, seen from above. |
| `tint` | no | 3 numbers | none | Multiplies the object's surface colour: `[1, 1, 1]` changes nothing, `[1.0, 0.9, 0.8]` warms it. Emissive surfaces, such as a lamp's bulb, are not tinted. |
| `variant` | no | name | none | Picks `texture_<variant>.png` from the object's folder in place of `texture.png`. |

Any other key is an error.

## Coordinates

- Units are metres.
- **Y is up**, as in glTF. X and Z are the floor plane.
- The origin is the origin of the interior's `mesh.glb`. In the testbed room, that is the centre of the floor.
- An object's own origin is placed at `at`. Static objects put their origin where they meet the surface they stand on or hang from:
  - A table's origin is at floor level, under its centre, so `y: 0` stands it on the floor.
  - A ceiling lamp's origin is its mount point, so `y` is the ceiling height.
- `facing: 0` keeps the orientation the object was modelled in. glTF models face +Z.

The testbed room, seen from above:

```text
              -Z (north wall)
        x=-2.5 ┌──────────────┐ x=+2.5
               │              │
   -X (west)   │      ┼       │   +X (east)
               │   (0, 0)     │
               └──────────────┘
              +Z (south wall), z = +2.0

  floor y = 0, ceiling y = 3.0, north wall z = -2.0
```

## Errors

The viewer reloads the interior whenever this file is saved. If the file is wrong, the viewer keeps showing the last good state and logs an error naming the problem:

| Mistake | Message |
| --- | --- |
| Misspelled key | `placements.yaml line 7: Property 'colour' not found ...` |
| Broken YAML | `placements.yaml line 1: ...` |
| Neither or both of `object` and `npc` | `placements.yaml: 'table' needs exactly one of object or npc` |
| Object folder or mesh missing | `placements.yaml: 'table': Missing asset file: .../mesh.glb` |
| `at` without 3 numbers | `placements.yaml: 'table': at needs 3 numbers [x, y, z], got 2` |
| `tint` without 3 numbers | `placements.yaml: 'table': tint needs 3 numbers [r, g, b], got 4` |
| Variant texture missing | `placements.yaml: 'table': variant 'oak' needs .../texture_oak.png` |

## Not supported yet

These are designed but not built. The loader rejects them as unknown keys for now:

- `state`: the starting state of an object with a `states.yaml`, such as a chest that starts open.
- `on`: placing an object on another placement's top surface, such as a mug on the table, without working out its height.
- NPC behaviour: a placed NPC stands in its rest pose (a T-pose) until animation is built.
- Mods adding placements to another pack's interior.
