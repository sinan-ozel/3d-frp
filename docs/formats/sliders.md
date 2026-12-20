# Sliders: `<group>/sliders/mesh.glb`

A slider changes an NPC's shape: fuller or slimmer, more or less muscle, a wider nose. A group defines its sliders once, and every head, body and garment in the group gets them. An NPC file sets their values, and a game script can change them at any time (below). Sliders change the mesh, the collision shapes and the mass, never the bones (CH-04, CH-07), so animations and the neck seam are unaffected.

## The slider mesh

`<group>/sliders/mesh.glb` is the group's reference body: the same mesh as `skeleton/mesh.glb`, untextured, head included, in the group's rest pose. Each shape key on it is one slider, and the key's name is the slider's name.

- **Body sliders** move the body below the neck, such as `weight`.
- **Face sliders** move the head, such as `nose_width`.
- A slider may move both.

Each slider goes from -1 to 1, and has two shape keys: one for 0 to 1, named as the slider (`waist`), and one for 0 to -1, named with `_minus` (`waist_minus`). At a value of 1 the first moves its vertices fully; at -1 the second does. A slider with one key, such as `nose_width`, goes from 0 to 1.

The body sliders of `female_humanoid` and `male_humanoid` are MakeHuman's own targets (CC0), on the base mesh in the shape of the group's first body. Each moves the body as far as MakeHuman's slider at its end.

| Slider | What it changes | MakeHuman's targets, at 1 and at -1 |
| --- | --- | --- |
| `weight` | everything: fuller or thinner | the young average-muscle body at maximum and minimum weight, less the average one |
| `upper_body_tone` | muscle above the waist: arms, shoulders, chest, back | the same at maximum and minimum muscle, from the waist up |
| `lower_body_tone` | muscle below the waist: hips, buttocks, legs | the same, from the waist down |
| `breasts` | breast size | the maximum and minimum cup, at average firmness |
| `waist` | waist width | `measure-waist-circ-incr` and `-decr` |
| `belly` | the stomach | half of `stomach-pregnant-incr`, and all of `-decr` |
| `hips` | hips and buttocks | `measure-hips-circ`, with half of `buttocks-volume` |
| `thighs` | the thighs | `measure-thigh-circ` |
| `nose_width` | the nostrils, 6.5 mm wider on each side (0 to 1) | drawn by the tool |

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
group: female_humanoid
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
- **Mass.** The volume inside the skin is shared out among the bones. Each bone's density is that of what it is mostly made of: 1100 kg/m³ for hands and feet, 1070 for the head, 1060 to 1080 for the limbs, 980 to 1010 for the torso, which holds the lungs. What a slider adds is fat (900 kg/m³; breasts 940) or, for the tones, muscle (1060); taking away tone adds fat. So the mass is volume times density, at any slider values. `female_humanoid`'s `young_human` with a head weighs about 51 kg at 1.6 m; `weight` at 1 adds about 3 kg (it covers half of MakeHuman's weight range, `WEIGHT_RANGE`, so its ends stay one clothing size). The masses at each slider are in `bodies/young_human/README.md`.
- Each bone's mass is in its body's `mass` metadata, and `NpcPhysics.Mass` is the NPC's total, ready for ragdolls. `--collisions` in the viewer shows the shapes.

## Refresh: bones too

`refresh` also adds bones that the group's skeleton has and a piece lacks. It places them relative to their parent as in the skeleton, carrying no weight. So end bones added to `skeleton/mesh.glb` by hand, such as a ponytail chain under Head, reach every head and body. A head takes only the bones below Neck. Painting weights on them is a separate, per-piece job.
