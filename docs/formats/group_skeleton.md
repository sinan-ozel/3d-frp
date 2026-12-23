# Group skeleton: `<group>/skeleton/mesh.glb`

Every NPC in a group shares one skeleton, one set of skin weights and one set of animations. The group skeleton holds the first two. The animations are played on it.

## What it holds

One skinned glTF mesh: the body of the neck contract's source, untextured, with its skin weights, on its skeleton.

- **Bone names:** Godot's humanoid profile (ADR 0005). It must have the torso, neck, head, arm, hand, leg and foot bones. It may have extra bones, such as twist bones or eyelids.
- **Rests:** canonical, as in every piece of the group. Each bone's Y axis points at its main child and Z to the front; the eye bones are world-aligned.
- **Neck:** placed as in the neck contract (`docs/formats/neck_contract.md`).
- **Pose:** the source's rest pose.

| | `female_medium_humanoid_m` | `male_medium_humanoid_m` |
| --- | --- | --- |
| Source | `young_human`, made with MPFB | `young_man`, made with MPFB |
| Bones | 64 | 64 |

`human_group contract` writes it next to the neck contract, from the same source.

## How pieces use it

**A body** is put on the group's skeleton, in its rest pose and proportions, before its neck band is built:

- **Rigged:** each of its bones is turned and scaled onto the group's bone of the same name, moving the mesh with its own weights (linear blend skinning). Then it takes the group's skeleton. Weight on a bone the group lacks goes to its nearest ancestor that the group has.
- **Unrigged:** the reference body is fitted onto it, and it takes the reference's weights:
  1. The reference is moved so its Neck lands on the body's Neck.
  2. Each arm and leg is turned about the forward axis to the best match, then fitted bone by bone (articulated ICP, each bone growing or shrinking by up to 15%).
  3. Each finger is fitted the same way, from the middle finger out. The body's fingertips are found first (the points of the hand farthest from the wrist over its surface), so each reference finger goes to the body's finger of the same name. A coarse search shifts the finger across the hand, swings it sideways and curls all its joints, then each segment is fitted by ICP. Without this, a body whose hand is wider or more curled than the reference's takes one finger's weights on another, and the fingers tear when they bend.
  4. The reference is wrapped onto the body's surface.
  5. Each body vertex takes the weights of the nearest point of the wrapped reference that faces the same way.
  6. Each vertex is moved back through its own blend of the fitted bone transforms, into the group's rest pose.

**A head** carries the group's bones from Neck down the hierarchy: Neck, Head, Jaw, eyes and any others.

- Neck and Head sit relative to its seam as in the group's skeleton.
- Face bones the head has itself, such as Jaw, the eyes and the eyelids, stay where its face has them.
- Face bones it lacks are placed as in the group's skeleton and carry no weight.

So every body in a group has the same bones in the same rest pose, and one animation plays on all of them unchanged.

## Animations: `<group>/animations/<clip>.glb`

A group's clips are converted onto its skeleton once and play on every NPC in the group. One clip per file, and the file name is the clip name. A name ending in `_loop` loops.

Each file holds the group's skeleton, a placeholder triangle (engines import a skeleton only with a mesh on it) and one animation:

- a rotation track, sampled at 30 frames a second, for every bone the source drives;
- a translation track for Hips only.

Bones the source lacks get no track and stay at their rest relative to their parent. These are the twist bones, the jaw, the eyes and the eyelids. So a head's own face bones are left alone, and a facial clip or an eye look-at can drive them over any body clip.

### Converting

```bash
./run animations SOURCE.glb --bonemap quaternius --group packs/core/groups/male_medium_humanoid_m [--clips Idle_Loop,Walk_Loop] [--neutral UAL1_Standard.glb]
```

The source is a glTF with a skin and animations. The bone map (`tools/importers/bonemaps/`) renames its bones to the standard names. It must give at least the bones a group skeleton needs: torso, neck, head, arms, hands, legs and feet. A licence file `license.txt` must sit next to the source or up to two folders above it. Only CC0 is taken for now. The record goes into `animations/provenance.yaml` under `<source>.provenance.yaml`.

The tool:

1. Turns the source 180 degrees if it faces -Z (toes behind the ankles).
2. Gives the source's bones canonical frames from its rest pose, as the group's are given theirs. Y points to the main child, Z to the front.
3. For every frame, turns each group bone in one of three ways:
   - **Limbs** (arms, hands, fingers, legs, feet) take the source bone's world orientation in that frame. The tool copies directions, not raw rotations: an arm points where the source's arm points. So a T-pose source plays correctly on an A-pose group, and the source's bone roll does not matter.
   - **The torso** (Hips, Spine, Chest, UpperChest, Neck, Head) turns from the group's rest as the source bone turns from the source's rest. The two skeletons put their torso joints in different places, so these bones point different ways at rest. Copying directions would force the group's pelvis and spine into the source's shape: on Quaternius's clips, the hips turned 45 degrees and the spine bent back to make up, and a skirt hanging from the hips tilted with them.
   - **The collarbones** (LeftShoulder, RightShoulder) turn from the group's rest as the source's turn from where they are in the source's standing idle (`Idle_Loop`, averaged). The group's rest has the arms down and the shoulders relaxed. The source's rest is a T-pose, whose collarbones come forward as the arms come down, so counting from it hunches the shoulders, and copying directions pulls them back. A source without `Idle_Loop` needs `--neutral` with a glTF that has it on the same skeleton (UAL2 takes UAL1's). Another group's clips count from their own rest.
4. Moves Hips by the source's hip motion, scaled by the ratio of hip heights. The result is placed relative to the group's own hip height.
5. Writes local rotations, relative to each bone's parent in the group's skeleton.

Source clips named in `SKIP` (`A_TPose`) are left out.

### What a converted clip depends on

A clip stores rotations local to the parent bone, by bone name. The engine plays it on an NPC's skeleton by name and drops tracks for bones the NPC lacks. So:

- **Adding a leaf bone,** such as a ponytail or a prop socket under Hand, does not affect the clips. The bone stays at its rest relative to its parent and follows it.
- **Adding a bone between two existing ones,** such as a second spine bone, changes parent frames. Convert every clip again.
- **Moving or turning an existing bone's rest** changes what its local rotations mean. Convert every clip again.

### In use

| Source | Licence | Clips |
| --- | --- | --- |
| Quaternius, Universal Animation Library 1 and 2, Standard (`UAL1_Standard.glb`, `UAL2_Standard.glb` in `Unreal-Godot/`) | CC0 | 42 each: idles, walks, runs, sitting, talking, combat, farming, swimming, zombie |

Their base stance is a game stance: knees bent about 20 degrees, elbows about 30, hands out from the body. The conversion keeps it as it is.

## Changing it

Rebuilding the contract rewrites the skeleton. Fit every head and body, and convert every animation, again.

You can open `skeleton/mesh.glb` in Blender (File > Import > glTF 2.0) to look at it or edit it. After editing, export it as glTF binary with the skin and without animations. Keep the bone names, and keep +Y up. The tools do not rewrite an edited skeleton until the next `contract`, which overwrites it. Then fit the bodies and heads again (`body`, `head`) and convert the clips again. Hand edits to the rest pose are lost when the contract is rebuilt.
