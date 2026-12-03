# ADR 0003: Groups, folder conventions and path IDs for moddability

Date: 2026-11-28 · Status: accepted; partly superseded by ADR 0006 (group skeleton and animations)

## Context

The platform must be easy to mod. Modders should be able to drop a body, head, hair style, skin, face or piece of furniture into a folder and have it work, without writing manifests that repeat what the folder already shows.

## Decision

- **The folder is the class.** An asset is a folder of files with standard names: `mesh.glb`, `texture.png`, optional `normal.png` and similar maps, `texture_<variant>.png`, `animations/<name>.glb`. There is no manifest listing a folder's own files.
- **The mesh file carries its own data.** Skeleton, shape keys (sliders, expressions), physics weights (Blender custom properties exported as glTF extras), collision shapes (`-colonly` objects) and points (`marker_`, `grip_`, `socket_`, `hair_` empties) all live in `mesh.glb`.
- **YAML only for facts no file or folder can express:** `pack.yaml`, `game.yaml`, NPC files, `states.yaml`, `placements.yaml` and `provenance.yaml`.
- **Groups.** Character parts live in groups such as `core/groups/human/`. A group's `reference/` body and head are its contract, and the required animations are the files in their `animations/` folders. Everything in one group fits together. A pack adds to a group with a same-named folder that has no `reference/`.
- **Headgear.** Hair, hats and helmets are one asset type. The subfolder is the layer (`headgear/hair/`, `headgear/hats/`).
- **Static objects.** `static/<category>/<name>/`. The physics mode and the lighting follow from the mesh (no mass means it never moves). Only objects with states have a `states.yaml`. Tint is per placement.
- **IDs are paths** under the pack root without extension, such as `core/static/tables/a_usual_table`. Mods replace assets through `replaces:` in `pack.yaml`.
- The separate `shared` pack is dropped. `core` holds the platform definitions, the human group and the base content.

## Consequences

- An NPC can't mix parts from different groups. Very different necks, such as children's, need their own group.
- The linter must read glTF extras and node names, and rejects unknown files in asset folders.
- Renaming or moving an asset changes its ID. Use `replaces:` or keep the old path.
- Open questions 1, 2 and 10 are resolved. Open question 11 (hats over hair) is new.
