# Sliders: `<group>/sliders/mesh.glb`

A slider changes an NPC's shape: fuller or slimmer, more or less muscle, a wider nose. A group defines its sliders once, and every head, body and garment in the group gets them. An NPC file sets their values, and a game script can change them at any time (below). Sliders change the mesh, the collision shapes and the mass. Only `height` and a few soft-tissue end bones move bones (below, Bones); the bones the animations turn keep their rotations, and the neck seam is unaffected.

## The slider mesh

`<group>/sliders/mesh.glb` is the group's reference body: the same mesh as `skeleton/mesh.glb`, untextured, head included, in the group's rest pose. Each shape key on it is one slider, and the key's name is the slider's name.

- **Body sliders** move the body below the neck, such as `weight`.
- **Face sliders** move the head, such as `nose_width`.
- A slider may move both.

Each slider goes from -1 to 1, and has two shape keys: one for 0 to 1, named as the slider (`belly`), and one for 0 to -1, named with `_minus` (`belly_minus`). At a value of 1 the first moves its vertices fully; at -1 the second does. A slider with one key, such as `nose_width`, goes from 0 to 1.

The body sliders of `female_medium_humanoid_m` and `male_medium_humanoid_m` are MakeHuman's own targets (CC0), on the base mesh in the shape of the group's first body. Most move the body as far as MakeHuman's slider at its end; `weight` and `breasts` go part of the way, so the body stays one clothing size.

| Slider | What it changes | MakeHuman's targets, at 1 and at -1 |
| --- | --- | --- |
| `weight` | everything: fuller or thinner, the breasts too on a woman | MakeHuman's young average-muscle body at a weight, less the average one: the group's clothing size is a stretch of MakeHuman's weight (`SIZES`: `_s` -1 to -0.5, `_m` -0.5 to 0.5, `_l` 0.5 to 1), and the slider reaches its ends. On a woman, each step of weight brings 0.8 of a step of cup (`WEIGHT_BREASTS`). On a man, weight above the average is a mix of MakeHuman's heaviest bodies, with and without muscle (`HEAVY`), so that `_m` at 1 ends at 75 kg, the top of the healthy range for his height |
| `upper_body_tone` | muscle above the waist: arms, shoulders, chest, back | the young average-weight body at maximum and minimum muscle, less the average one, from the waist up. At 1 a man gets broad shoulders and a lifted chest as well (`STRONG`) |
| `lower_body_tone` | muscle below the waist: hips, buttocks, legs | the same, from the waist down |
| `breasts` | breast size, growing forward more than down. Only in women's groups (`ONLY`) | 0.6 (`BREASTS_RANGE`) of the largest cup at maximum firmness with 1.2 of `breast-trans-up` (`LIFT`), and of the smallest cup |
| `belly` | the stomach | half of `stomach-pregnant-incr`, and all of `-decr` |
| `hips` | hips and buttocks | `measure-hips-circ`, with half of `buttocks-volume` |
| `thighs` | the thighs | `measure-thigh-circ` |
| `height` | the whole body, 10% taller or shorter | no shape key: the bones (below, Bones) |
| `nose_width` | the nostrils, 6.5 mm wider on each side (0 to 1) | drawn by the tool |

**Tone takes fat off.** On a man, each tone at 1 makes `weight` above 0 count for 0.29 less (`EASED`, stored in the body's extras as `eased`): at `weight` 1 he weighs 75 kg, and 68 kg with both tones at 1. The engine does this when either slider changes.

`weight` and the two tones set who the person is; the rest fine-tune them. A woman's group takes MakeHuman's female targets and a man's the male ones (`--sex`). The older group `man` has its starter `weight` and `nose_width` only, both 0 to 1.

`./run sliders seed --group <group> --force` makes them again. It needs a body with `makehuman.glb` (docs/mpfb.md) and `tools/importers/mh_targets.npz`, which `./run sliders targets FOLDER` packs from MPFB's `data/targets` folder (in Blender's extensions folder; copy it into `build/` first, since tools see only the repository).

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
group: female_medium_humanoid_m
body: young_human
head: claudia
sliders: { weight: 0.8, upper_body_tone: -0.3, nose_width: 1.0 }
```

The engine sets each slider's keys on every part of the NPC that has them: head, body and garments. A name no part has gives a warning. A slider left out is 0.

## Changing a slider in the game

`Npc.SetSlider(npc, "weight", 0.4f)` (engine/adapter/Npc.cs) changes a slider of an NPC at any time, as a script would after weeks of play. The mesh, the garments it wears, its collision shapes and its mass follow at once. The viewer does the same for every NPC with `--sliders=weight=1,belly=-0.5`.

## Physics

Every head and body has, in its `mesh.glb` extras (`physics`), a convex collision shape for each bone that carries skin, its volume and density, and how each slider key moves the shape's points and changes the volume. `./run sliders refresh` writes them (tools/importers/physics.py).

- **Shapes.** Up to 40 points of the skin each bone moves most, chosen at rest and at every key's end, so the shape fits at any value. Fingers count as the hand, toes as the foot, eyes and jaw as the head. In the engine each bone gets an `AnimatableBody3D` that follows the animation and pushes what it touches. A slider moves the points, so a heavier NPC is wider to the touch.
- **Mass.** The volume inside the skin is shared out among the bones. Each bone's density is that of what it is mostly made of: 1100 kg/m³ for hands and feet, 1070 for the head, 1060 to 1080 for the limbs, 980 to 1010 for the torso, which holds the lungs. What a slider adds is fat (900 kg/m³; breasts 940) or, for the tones, muscle (1060); taking away tone adds fat. So the mass is volume times density, at any slider values. `female_medium_humanoid_m`'s `young_human` with a head weighs about 51 kg at 1.6 m; `weight` at 1 adds about 4 kg (its ends stay one clothing size). `height` scales the masses with the square of the length. The masses at each slider are in `bodies/young_human/README.md`.
- Each bone's mass is in its body's `mass` metadata, and `NpcPhysics.Mass` is the NPC's total, ready for ragdolls. `--collisions` in the viewer shows the shapes.

## Bones

Some sliders move bones, in the engine (`engine/adapter/NpcBones.cs`):

- **`height`** has no shape key. At 1 it makes every bone 11.6% longer (`NpcBones.HeightRange`), and at -1 shorter. The head keeps its size, so that is 10.35% of the body's height: 155 to 191 cm for a man of 173, 143 to 176 cm for a woman of 159. Each bone scales the skin, garments and collision shapes on it through its bind poses: by the full factor along the bone, by its square root across. So mass goes with the square of height, as people's does, and nothing is fitted again. The Hips' movement in the clips scales too (Godot's `Skeleton3D.MotionScale`). Every clothing size of one creature size has the same heights (docs/design.md, Groups). The heights in centimetres, with a picture, are in each group's `sliders/README.md`.
- **The upper arms** move out when a key broadens the shoulders, as far as the skin of the hand does (`ARMS` in `tools/importers/sliders.py`), and the whole arm goes along. At a man's `upper_body_tone` 1 that is 39 mm on each side.
- **Soft-tissue end bones**, `LeftBreast`, `RightBreast`, `LeftButtock` and `RightButtock` (`SOFT` in `tools/importers/sliders.py`), follow the shape keys that move their skin. `refresh` stores in each body's extras, as `bone_moves`, how far each moves with each key: the mean of its skin's movement, by weight. The engine moves the bone by as much, and its bind poses back by as much, so the skin stays where the shape key put it and only the pivot follows: whatever swings the breasts later swings them about their middle.

## Swing: `<group>/skeleton/soft_bones.yaml`

The soft-tissue end bones swing as the body moves (`engine/adapter/NpcSoft.cs`). Each is a weight on a damped spring, whose other end is where the animation puts the bone. The skin, the garments and the collision shapes on it follow. The file gives each bone three numbers:

```yaml
LeftBreast: {frequency: 3.0, damping: 0.25, limit: 0.09}
```

- `frequency`: swings per second when left alone. Higher is stiffer.
- `damping`: 0 swings on for ever, 1 does not swing back.
- `limit`: the furthest the bone gets from its place, in metres. These bones carry at most 0.4 of the skin's weight, so the skin moves at most 0.4 of it. Forward and back, the swing is halved.

A group without the file has no swing. Each clothing size has numbers of its own: `_s` is firmer than `_m`, and `_l` softer. `./run sliders size` moves the soft bones along with their skin, and keeps the size's file when it makes the group again. Garments hold the bones under them still unless they say `swing: true` ([garments.md](garments.md)). The sliders do not change the swing yet. To tune it, open `testbed/interiors/running` in the viewer and save the file: the room reloads. `J` turns the swing off and on, and `L` is slow motion.

## Refresh: bones too

`refresh` also adds bones that the group's skeleton has and a piece lacks. It places them relative to their parent as in the skeleton, carrying no weight. So end bones added to `skeleton/mesh.glb` by hand, such as a ponytail chain under Head, reach every head and body. A head takes only the bones below Neck. Painting weights on them is a separate, per-piece job.
