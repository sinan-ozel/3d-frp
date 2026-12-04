# Sliders: `<group>/sliders/mesh.glb`

A slider changes an NPC's shape: fuller or slimmer, a wider nose. A group defines its sliders once, and every head and body in the group gets them. An NPC file sets their values. Sliders change the mesh only, never the bones (CH-04, CH-07), so animations, physics and the neck seam are unaffected.

## The slider mesh

`<group>/sliders/mesh.glb` is the group's reference body: the same mesh as `skeleton/mesh.glb`, untextured, head included, in the group's rest pose. Each shape key on it is one slider, and the key's name is the slider's name.

- **Body sliders** move the body below the neck, such as `weight`.
- **Face sliders** move the head, such as `nose_width`.
- A slider may move both.

At 1.0 a shape key moves its vertices fully. NPC files take values from 0 to 1. A slider that makes things smaller is a separate key (`thin`), not a negative value.

| | `woman` | `man` |
| --- | --- | --- |
| `weight` | up to 4.3 cm out at the belly; hips, thighs and upper arms less; hands, feet and head not at all | the same, 4.2 cm |
| `nose_width` | the nostrils 6.5 mm wider on each side | 6.1 mm |

These two are starters, made by `./run sliders seed`. Make better ones by hand.

## Adding or editing a slider

1. Open `sliders/mesh.glb` in Blender (File > Import > glTF 2.0).
2. Select the body. In Object Data Properties > Shape Keys, add a key, name it, and sculpt it. Keep away from the neck: nothing within the neck band moves (below).
3. Export as glTF Binary over the same file, with **Shape Keys** on and Animation off.
4. `./run sliders refresh --group packs/core/groups/<group>`. Then check every head and body with `./run human_group check NAME`.

## How a slider reaches a head or body

`./run sliders refresh` does it for every head and body. `human_group head` and `body` do it for the piece they write.

1. The slider mesh is placed on the piece by their Neck bones, and only its part on the piece's side of the seam is used.
2. That part is wrapped onto the piece's surface (the same fitting that gives unrigged bodies their weights).
3. Each vertex of the piece takes the movement of the nearest point of the wrapped mesh that faces the same way. Normals change to match.
4. Nothing moves within the neck band (2.5 cm into a head, 4 cm into a body). The movement fades in over the next 2 cm. So the seam points and the neck contract's rings never move, at any slider value. `human_group check` tests this.
5. A slider that moves the piece by less than 0.1 mm is left off it. `nose_width` is not on bodies.

The result is a shape key of the same name in the piece's `mesh.glb`. The group's face shapes (`expressions/mesh.glb`, docs/formats/expressions.md) are carried the same way, in the same run. For heads they are placed by the eyes and nose, not the Neck bone.

## In an NPC file

```yaml
body: core/groups/woman/bodies/carla
head: core/groups/woman/heads/claudia
sliders: { weight: 0.8, nose_width: 1.0 }
```

The engine sets each named shape key on every part of the NPC that has it. A name no part has gives a warning. A slider left out is 0.

## Refresh: bones too

`refresh` also adds bones that the group's skeleton has and a piece lacks. It places them relative to their parent as in the skeleton, carrying no weight. So end bones added to `skeleton/mesh.glb` by hand, such as a ponytail chain under Head, reach every head and body. A head takes only the bones below Neck. Painting weights on them is a separate, per-piece job.
