# ADR 0004: Character groups from many sources; community assets by import

Date: 2026-11-28 · Status: accepted; partly superseded by ADR 0006 (group skeleton and animations)

## Context

We need human characters under licences we can commit. Two directions were considered.

- **One shared base mesh for everyone,** such as MakeHuman. Every part fits every other part, but the characters look plain, and every character shares one look.
- **Skyrim compatibility,** for its very large community inventory. That means Skyrim's skeleton, UV layouts, texture conventions (tint masks, model-space normals, `.dds` naming) and formats (NIF meshes, HKX animations). The formats are old and closed, HKX especially, the tint system is more complex than we need, and much of the inventory derives from Bethesda's assets or does not allow redistribution.

Better-looking characters exist under open licences, but each comes with its own mesh, UVs and skeleton.

## Decision

- **A group is one or more characters that share a mesh topology, UV layout and skeleton.** A single good-looking character is a group of one. A family of characters built on one base, such as MakeHuman's, is one group. Inside a group, parts and textures are interchangeable. Across groups, they are not.
- **Animations are shared across all groups** through standard names, not shared meshes: Godot's humanoid bone names for body clips and the ARKit 52 blend-shape names for facial clips (ADR 0005).
- **Sources, judged one character at a time:**
  - Blender Studio's open-movie and training characters (CC-BY): high quality, but Blender rigs that need converting.
  - Sketchfab models under CC-BY or CC0, from their original authors only.
  - MakeHuman through MPFB2 (assets CC0, add-on GPLv3 and never shipped): an optional group, for crowds and background characters.
- **Body animations start from Quaternius's Universal Animation Library 1 and 2,** the free Standard versions, which are CC0.
- **Animation, IK, hair and ragdoll systems are Godot's:** glTF animations, `AnimationTree`, the 4.6 IK modifiers, `SpringBoneSimulator3D` and `PhysicalBoneSimulator3D` on Jolt.
- **Textures stay simple:** a skin or face is one PNG with optional normal, roughness and occlusion maps, and tint is one RGB multiply. Eyebrows are painted into the face texture.
- **Skyrim-family assets come in through import tools,** one Docker tool per asset type: eye textures (UV remap), hair (NIF to glTF, fitted to a head, HDT-SMP or CBPC physics translated to spring-bone weights), and skin and face textures (re-baked from the source UV layout onto a group's). Tint masks, model-space normals at runtime and HKX animations are not supported.
- **Where an asset goes is decided by its provenance.** Assets whose licence allows redistribution go into committed packs. Everything else goes into `packs/local/`, which git ignores.
- **Not accepted, whatever the label says:** fan-made copies of characters from games, films or other owned properties, and characters made with tools whose terms forbid redistributing their output in raw form, such as Reallusion Character Creator, Daz 3D content and MetaHuman.

## Consequences

- Hero characters can look as good as the best open sources allow. Variety within one character comes from its own skin and outfit variants.
- A skin, face or hair item made for one group does not fit another. The import tools re-bake or refit per group.
- Each imported character needs a bone map, a shape map and, often, authored ARKit shapes (ADR 0005).
- A Blender Docker image enters the toolchain, for converting Blender Studio rigs, MPFB2 export and the import tools.
- Retargeting is done at cook time, because the viewer loads `.glb` files at runtime and Godot's retarget options run in its editor import.
