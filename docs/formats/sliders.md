# Sliders: `<group>/sliders/mesh.glb`

A slider changes an NPC's shape: fuller or slimmer, more or less muscle, a wider nose. A group defines its sliders once, and every head, body and garment in the group gets them. An NPC file sets their values, and a game script can change them at any time (below). Sliders change the mesh, the collision shapes and the mass. Only `height`, the eyes' distance and a few soft-tissue end bones move bones (below, Bones); the bones the animations turn keep their rotations, and the neck seam is unaffected.

## The slider mesh

`<group>/sliders/mesh.glb` is the group's reference body: the same mesh as `skeleton/mesh.glb`, untextured, head included, in the group's rest pose. Each shape key on it is one slider, and the key's name is the slider's name.

- **Body sliders** move the body below the neck, such as `weight`.
- **Face sliders** move the head, such as `nose_width`.
- A slider may move both.

Each slider goes from -1 to 1, and has two shape keys: one for 0 to 1, named as the slider (`belly`), and one for 0 to -1, named with `_minus` (`belly_minus`). At a value of 1 the first moves its vertices fully; at -1 the second does. A slider with one key goes from 0 to 1.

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
| `breast_lift` | the breasts higher on the chest at 1, lower at -1, their size kept. Only in women's groups. Mostly for garments that shape the body (garments.md) | `breast-trans-up`, `-down` |
| `breast_closeness` | the breasts closer together at 1, further apart at -1. Only in women's groups | `breast-dist-decr`, `-incr` |
| `height` | the whole body, 10% taller or shorter | no shape key: the bones (below, Bones) |
| `nose_width` | the nostrils, 6.5 mm wider on each side at 1, 3 mm narrower at -1 | drawn by the tool (`face_keys`) |
| `nose_length` | the nose's tip and nostrils 15 mm lower at 1, higher at -1; the lip stays | drawn by the tool |
| `mouth_width_left`, `_right` | that half of the lips stretched out from the middle, about 5 mm at the corner at 1; drawn in at -1 | drawn by the tool |
| `mouth_corner_left`, `_right` | that corner of the mouth 5.5 mm up at 1, down at -1 | drawn by the tool |
| `upper_lip_left`, `_right` | that half of the upper lip fuller: its outer edge up to 5 mm up at 1, 5.3 mm down at -1 | drawn by the tool |
| `lower_lip` | the lower lip, between the corners, fuller: its outer edge up to 6.5 mm down at 1, 8 mm up at -1 (the lip's inner edge stays) | drawn by the tool |
| `eye_width_left`, `_right` | that eye's skin 15% wider from its middle at 1, narrower at -1 | drawn by the tool (`eye_keys`) |
| `eye_height_left`, `_right` | the lids apart: the upper 3 mm up and the lower 1.5 mm down, in the middle, at 1; closed by 0.8 of that at -1 | drawn by the tool |
| `eye_distance_left`, `_right` | that eye, lids, socket and eyeball, 5 mm out from the nose at 1, in at -1. The eyeball rides on its bone (below, Bones) | drawn by the tool |
| `eye_tilt_left`, `_right` | that eye turned 12 degrees about its middle, the outer corner up at 1 (elves), down at -1 | drawn by the tool |
| `upper_lid_tilt_left`, `_right` | the upper lid's outer half 2.5 mm up and its inner half down at 1; the other way at -1; the corners stay | drawn by the tool |
| `lower_lid_tilt_left`, `_right` | the same for the lower lid. With `lower_lid_curve` near -1, an S | drawn by the tool |
| `lower_lid_curve_left`, `_right` | the lower lid's middle 2 mm down at 1, a deeper curve; 3.5 mm up at -1, about flat (past it, upside down) | drawn by the tool |
| `chin_length` | the chin 13 mm down at 1, 20 mm up at -1, the skin from the mouth down stretching or gathering evenly; the front of the neck under it fading out | drawn by the tool (`chin_keys`) |
| `chin_width` | the chin 40% wider from its middle at 1, 30% narrower at -1 | drawn by the tool |
| `chin_point` | the chin's middle 6 mm down and its sides a little up at 1, a pointed chin; at -1 the other way, a square one | drawn by the tool |
| `jaw_width_left`, `_right` | that side of the jaw, from outside the mouth's corner to its angle and back to below the ear, 8 mm out at 1, 12 mm in at -1; the chin's middle and the neck behind stay | drawn by the tool (`jaw_keys`) |
| `jaw_height_left`, `_right` | that side's jaw angle, its lower edge, 14 mm up at 1 (where the jaw turns towards the chin, higher), down at -1 | drawn by the tool |
| `cheek_width_left`, `_right` | that side of the face, most at the cheekbone, fading up the temple and down to the jaw, 10 mm out at 1, 12 mm in at -1; the eyes, the nose and the ears behind stay | drawn by the tool (`cheek_keys`) |
| `face_width` | the face from the brows down, the fronts of the ears with it, 10% wider from its middle at 1 (up to 7.3 mm), 10% narrower at -1; the eyes ride along on their bones | drawn by the tool (`face_width_keys`) |
| `brow_inner_left`, `_right`, `brow_middle_left`, `_right`, `brow_outer_left`, `_right` | that part of the brow, and the skin from the lid's fold up the forehead, 10 mm up at 1, down at -1; the three of a side together move the whole brow. The brow's cards ride on the skin | drawn by the tool (`brow_keys`) |
| `brow_distance` | the brows' inner ends 4 mm out from the nose each at 1, in at -1 | drawn by the tool |
| `nose_jut` | depth: the nose (the skin the nose sliders move) 5 mm forward at 1, back at -1 | drawn by the tool |
| `mouth_depth` | depth: the lips and the skin round them 4 mm forward at 1, back at -1 | drawn by the tool |
| `brow_jut` | depth: the brow ridge (the skin the brow sliders move, most at the brow) 4 mm forward at 1, back at -1 | drawn by the tool |

**Depth sliders.** `nose_jut`, `mouth_depth` and `brow_jut` move the face only towards and away from the front (`DEPTH_SLIDERS`): a photo from the front cannot measure them, so the face fit leaves them at 0, and they are set by hand. The heads took only these new keys, their others kept as they were: a full `refresh` also redraws the mouth's expression keys, by up to 0.6 mm (`mouthClose`) each time it runs, more after several runs.

**Tone takes fat off.** On a man, each tone at 1 makes `weight` above 0 count for 0.29 less (`EASED`, stored in the body's extras as `eased`): at `weight` 1 he weighs 75 kg, and 68 kg with both tones at 1. The engine does this when either slider changes.

`weight` and the two tones set who the person is; the rest fine-tune them. A woman's group takes MakeHuman's female targets and a man's the male ones (`--sex`).

The face sliders that come in pairs are one a side, `_left` the NPC's own left, so the two sides of a face can differ: one eye a little bigger, one corner of the mouth higher. `./run sliders face --group <group>` draws them all again and keeps the body sliders (docs/agents/face_from_photo.md). A slider mesh with the older one-for-both names (`mouth_width`, `eye_width` and so on) loses them. The female groups (S, M, L) and male M have the face sliders; `young_human`, `young_man` and `darker_complexion` have been refreshed with them.

**The lips closed.** MPFB's head rests with its lips 1.4 mm apart in the middle, which shows as a dark line. `refresh` closes them on a head (`close_lips`): across the middle of the mouth each lip's edge moves half the gap towards the other, fading over 4 mm, until they are 0.1 mm apart. The gap is taken as no wider out than in the middle: near the corners the lips curve back, and a column measured there can show a false gap of several millimetres, which once pulled young_man's lips into points like fangs. A closed mouth is left as it is. A head made with expression keys of its own (MPFB's young_man, darker_complexion) is marked `extras.own_expressions`: `refresh` keeps those keys instead of carrying the group's, which open its mouth differently.

**The lids.** `refresh` also writes a head's `lids.png` (`lid_mask`): in the head's texture's UVs, 1 over each upper lid from its edge up into its fold, half that in a band under the lower lid. An NPC's `lid_shade` (0 to 1) and `lid_hue` (degrees, default 20, a warm brown) multiply the skin there towards a dark colour of that hue, the skin's own detail staying: the shadow of a lid's fold, which a face texture from a photo may have lost. Not make-up.

```yaml
lid_shade: 0.35
lid_hue: 15
```

**A head's own shape.** `./run sliders shape heads/NAME slider=value...` bakes face slider values into a head's rest shape (`shape_head`), from the head's own keys, and refreshes it: the head rests as it looked at those values, and each slider reaches as far again from there. `face_width` narrows the face round the eyes but not the eyes, whose bones are the group's. The skin under the jaw, where a shorter, narrower chin meets the neck, is then relaxed (smoothed without shrinking), fading out before the neck's band, so the seam stays; a shorter chin by its key alone leaves a crease there. The values add up in the head's `extras.shaped`. young_human of the female M group is shaped by `face_width -1, chin_length -0.5, chin_width -0.4, jaw_height 0.4 (each side), brow_inner 0.9, brow_middle 0.5, brow_outer 0.15 (each side), brow_distance -0.5`: broader, longer-chinned and lower-browed than every portrait fitted to it, its fits ended at the sliders' limits. It was first shaped harder (`chin_length -1, chin_width -0.8, chin_point 0.8, jaw_height 0.9, jaw_width -0.4`); every portrait fitted to that asked for the chin back down by 8 mm and squarer, and from the side the chin and jaw ran into the neck as one lump: the chin looked cut off. young_man of the male M group is shaped by `brow_inner 0.8, brow_middle 0.6, brow_outer 0.5 (each side), brow_distance 0.4, face_width -0.4, chin_width -0.5, chin_length -0.3, chin_point 0.3, jaw_height 0.6, eye_height -0.4, eye_distance 0.25, eye_tilt -0.25, temple_width 0.25 (each side)`: against the first four portraits of men every brow slider ended near 1, `jaw_height` near 1 and `chin_width` near -1, the same pattern as young_human's.

`./run sliders seed --group <group> --force` makes them again. It needs a body with `makehuman.glb` (docs/mpfb.md) and `tools/importers/mh_targets.npz`, which `./run sliders targets FOLDER` packs from MPFB's `data/targets` folder (in Blender's extensions folder; copy it into `build/` first, since tools see only the repository). A new body slider added to `body_sliders` reaches a group that has its sliders already with `./run sliders body --group <group>`, which draws the body sliders again and keeps the rest (the face sliders); then `refresh`.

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
sliders:
  weight: 0.8
  upper_body_tone: -0.3
  nose_width: 1.0
```

The engine sets each slider's keys on every part of the NPC that has them: head, body and garments. A name no part has gives a warning. A slider left out is 0. Write them one to a line, as above: the tools do.

### Averaging NPCs

A new NPC between two or more others, of one group:

```bash
./run npc_average packs/testbed/npc/elves/f09.yaml packs/testbed/npc/elves/f11.yaml \
    --out packs/testbed/npc/elves/f09_f11.yaml
```

- Each slider is the average of the NPCs' values; one an NPC leaves out counts as 0.
- `--weights 2,1` gives the first twice the share of the second.
- Everything else (body, head, face, skin, hair, outfit, animation) comes from the first file, or from the N-th with `--like N`. The face picture stays that file's: the average moves the shape, not the picture.
- `--overwrite` replaces a file that exists. Put the new NPC in a room's `placements.yaml` to see it.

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
- **The eyes**, `LeftEye` and `RightEye`, move with `eye_distance_left`, `_right` and `face_width` (`EYE_CARRY`): the key moves the lids and the socket, and `bone_moves` moves the eye's bone by as much. Unlike the soft-tissue bones, the eyeball's skin is not held back by the bind pose: the bone carries it, so the eyeball goes with the lids and still turns about its own middle. A head's eyeballs are wholly on their eye bones (`rigid_eyes`, at `refresh`): MPFB weights them half to the Head, so they turned half as far as the bone and bent as they turned.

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
