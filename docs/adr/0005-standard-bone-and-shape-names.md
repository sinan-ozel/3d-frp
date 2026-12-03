# ADR 0005: Standard bone names and facial blend-shape names across all groups

Date: 2026-11-28 · Status: accepted; partly superseded by ADR 0006 (group skeleton and animations)

## Context

Characters come from many sources, each with its own mesh, UV layout and skeleton (ADR 0004). Inside a group, parts are interchangeable. Across groups, nothing about the meshes is shared. We still want one library of body animations and one library of facial animations that play on every character, whatever group it is in.

## Decision

Two name standards are the contract between every character and every animation. Meshes, UVs, proportions and extra bones stay free.

**Body animation contract: Godot's `SkeletonProfileHumanoid` bone names.**

- Every character's skeleton maps onto the profile's bone names: `Root`, `Hips`, `Spine`, `Chest`, `UpperChest`, `Neck`, `Head`, `LeftEye`, `RightEye`, `Jaw`, shoulders, arms, hands, fingers, legs, feet and toes.
- Required: the torso, neck, head, arm, hand, leg and foot bones. Optional: fingers, toes, `Jaw`, `LeftEye`, `RightEye`, `UpperChest`. A clip's tracks for an optional bone the character lacks are dropped.
- Extra bones, such as twist bones, are allowed. They are not part of the contract and no shared clip drives them.
- The cook step renames a source skeleton to the profile, from a bone map stored with the source. The cooked `mesh.glb` carries profile names, so the engine never sees source names.
- Body clips are authored or imported once, against the profile, and retargeted to each body: rotations copy by name, translations scale by hip height.

**Facial animation contract: the ARKit 52 blend-shape names.**

- The mesh holding a character's face has shape keys with these exact names:
  - Eyes (14): `eyeBlinkLeft`, `eyeLookDownLeft`, `eyeLookInLeft`, `eyeLookOutLeft`, `eyeLookUpLeft`, `eyeSquintLeft`, `eyeWideLeft`, and the same seven ending in `Right`
  - Jaw (4): `jawForward`, `jawLeft`, `jawRight`, `jawOpen`
  - Mouth (23): `mouthClose`, `mouthFunnel`, `mouthPucker`, `mouthLeft`, `mouthRight`, `mouthSmileLeft`, `mouthSmileRight`, `mouthFrownLeft`, `mouthFrownRight`, `mouthDimpleLeft`, `mouthDimpleRight`, `mouthStretchLeft`, `mouthStretchRight`, `mouthRollLower`, `mouthRollUpper`, `mouthShrugLower`, `mouthShrugUpper`, `mouthPressLeft`, `mouthPressRight`, `mouthLowerDownLeft`, `mouthLowerDownRight`, `mouthUpperUpLeft`, `mouthUpperUpRight`
  - Brows (5): `browDownLeft`, `browDownRight`, `browInnerUp`, `browOuterUpLeft`, `browOuterUpRight`
  - Cheeks and nose (5): `cheekPuff`, `cheekSquintLeft`, `cheekSquintRight`, `noseSneerLeft`, `noseSneerRight`
  - Tongue (1): `tongueOut`
- Facial clips animate only these shape keys, plus the `Jaw`, `LeftEye` and `RightEye` bones. Gaze turns the eye bones; the `eyeLook*` shapes move the lids with them.
- Speech visemes, smiles and other expressions are clips built from these 52 shapes, not extra shapes.
- A missing shape is a lint warning, not an error: clips still play, without that motion. A character with no face shapes plays no facial clips.
- The cook step renames source shape keys from a shape map stored with the source, as for bones.

## Consequences

- One walk clip and one blink clip work on every character on the platform.
- ARKit names are what face-capture apps, VRM tools and many commercial character exports already use, so facial animation and capture can come from outside.
- Characters whose source has no ARKit shapes need them authored, usually by posing the source's facial rig 52 times and saving each pose as a shape key. That is real work per character, and an import tool can help but not remove it.
- Open question 9 (bones or blend shapes for expressions) is answered: blend shapes, plus the jaw and eye bones.
