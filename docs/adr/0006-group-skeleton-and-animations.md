# ADR 0006: Each group owns its skeleton, skin weights and body animations; groups live under `groups/`

Date: 2026-12-03 · Status: accepted. Supersedes parts of ADR 0003, 0004 and 0005 (listed below).

## Context

ADR 0004 and 0005 planned one platform-wide library of body clips, in `core/animations/body/`. Every body in every group would play it, retargeted at cook time. In practice, the groups' heads and bodies come from many scans with different skeletons, or none. A clip retargeted per body would look different on every NPC of a group, and an unrigged body would have no bones to drive.

Group folders sat directly in a pack (`core/man/`), next to the pack's other kinds of content. The testbed pack held static objects that any pack could use.

## Decision

- **A group has one skeleton,** `<group>/skeleton/mesh.glb`. It is the contract source's skeleton, with standard bone names and canonical rests, plus its untextured, skinned body. Every body and head in the group is fitted onto it. A rigged piece is posed onto it. An unrigged one is given its bones and weights by fitting the reference body onto it.
- **A group has one set of skin weights:** those of the skeleton's body, carried onto every body in the group.
- **A group has one set of body animations,** `<group>/animations/<clip>.glb`. They are converted onto the group's skeleton once, by `./run animations`, and play unchanged on every NPC in the group. A clip ending in `_loop` loops.
- **Standard bone names still matter,** but as the input contract of the converter. One source clip converts onto any group because every group uses Godot's humanoid bone names.
- **Facial clips stay platform-wide,** in `core/animations/face/`. They drive only the ARKit 52 shapes and the Jaw and eye bones, which every group's heads share by name, so no conversion is needed.
- **Groups live under `<pack>/groups/<group>/`.** IDs follow: `core/groups/man/bodies/ecorche`.
- **Shared static objects live in `core/static/`.** The test table, lamp and ball moved there from `testbed/static/`. The testbed pack keeps its room and its NPCs.

Format details: `docs/formats/group_skeleton.md`.

## Consequences

- Every NPC in a group moves identically for the same clip, whichever head and body it wears.
- Rebuilding a group's neck contract rewrites its skeleton. Every head and body must be fitted again, and every clip converted again.
- Adding a leaf bone to a skeleton leaves the clips valid. Inserting a bone between two existing bones, or changing a rest pose, needs every clip converted again.
- Each group stores its own copy of each clip: about 6 MB per group for Quaternius's 84 clips.
- A mod adds to a group with `<mod>/groups/<group>/`, with no `reference/` and no `skeleton/`.

## What this replaces

- ADR 0003, "Groups": a group's required animations are its `animations/` folder, not files in its reference body's folder. Group paths gain `groups/`.
- ADR 0004, "Animations are shared across all groups": body animations are per group. Facial animations are still shared.
- ADR 0005: the humanoid bone names are the converter's contract, not a runtime retargeting contract.
