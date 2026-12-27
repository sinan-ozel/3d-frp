# NPC World: Folder Structure

Nov 28, 2026 · @Sinan

## Top-level layout

The repository keeps the platform (code and tools), the packs and the games apart. A game or a mod can change without touching the platform, and a game folder can later move to its own repository.

```text
3d-frp/
├── README.md
├── LICENSE
├── run                          thin host wrapper: ./run <tool> → docker compose run <tool>
├── compose.yaml                 one service per tool
├── versions.yaml                pinned Godot, .NET and Blender versions, read by host and images
├── docker/                      shared base images
│   ├── python/Dockerfile
│   ├── blender/Dockerfile       headless Blender for batch exports
│   └── godot/Dockerfile         headless Godot .NET for scenario runs
├── docs/
│   ├── design.md
│   ├── requirements.md
│   ├── folder_structure.md      this document
│   ├── mpfb.md                  for modders: make people in Blender, turn them into a group
│   ├── glossary.md
│   └── adr/                     architecture decision records
│
├── packs/                       platform packs, cooked and committed
│   ├── core/                    base pack: platform contracts, the human group, base content
│   └── testbed/                 mannequins and test room that exercise every contract
│
├── mods/                        standalone mods, usable by any game
│
├── source_assets/               authoring files for platform packs, never loaded by the engine
│   ├── core/
│   ├── testbed/
│   └── imports/                 raw downloads (NIF, FBX, glTF, DDS) before an import tool converts them
│
├── games/                       one folder per game
│   └── example_game/
│       ├── game.yaml            packs to load, versions, start room, settings
│       ├── packs/               this game's own packs
│       │   └── example_game_main/
│       ├── source_assets/
│       └── tests/
│           └── scenarios/
│
├── core/                        C# engine-independent library (not the core pack)
│   ├── pack_loader/             IDs, groups, replacements, load order
│   ├── game_loader/             reads game.yaml
│   ├── scenario/
│   ├── control_protocol/
│   ├── behavior_runtime/        sandboxed scripts: behaviors, routines, quests
│   ├── quests/
│   ├── npc_actions/
│   └── state_hash/
│
├── engine/                      Godot .NET project
│   ├── adapter/                 rendering, physics, animation, skeletons, spring bones
│   ├── primitives/              engine side of each primitive
│   ├── shaders/                 skin seam blend, hair, room lighting
│   ├── testbed_app/             viewer window and headless entry point
│   ├── viewer/                  free camera, bookmarks, fourth wall, pickers, overlays
│   ├── hot_reload/
│   └── control_interface/
│
├── tools/                       Python scripts, each with its own Dockerfile and requirements.txt
│   ├── cook/
│   ├── lint/
│   ├── watch/
│   ├── retarget/
│   ├── skin_normalise/
│   ├── importers/               sketchfab, human_group, mpfb, inspect_gltf, uv_transfer, eye_remap (docs/asset_sources.md)
│   ├── testbed_assets/          generates the testbed pack's procedural assets
│   └── iterate/
│
├── npc_service/                 MCP server, final phase; tools generated from behaviors
│
├── tests/                       platform tests
│   ├── unit/
│   ├── contract/
│   ├── scenarios/
│   ├── fuzz/
│   ├── golden/
│   └── llm_cassettes/
│
└── build/                       generated, not committed
    ├── reports/
    └── sessions/
```

`core/` (C# code) and `packs/core/` (the base pack) share a name. Code always refers to the pack by its ID, `core`, so the two don't collide. They can be renamed if the overlap causes confusion.

## The folder is the class

Assets are defined by convention, not by configuration. An asset is a folder, and its files have standard names. What a folder contains, and where it sits, says everything about the asset. There is no manifest listing a folder's own files.

**Standard file names**

| File | Meaning |
| --- | --- |
| `mesh.glb` | The mesh, plus its skeleton if it has one, its shape keys and its collision shapes |
| `texture.png` | The colour texture |
| `normal.png`, `roughness.png`, `ao.png` | Optional extra maps. If a map is missing, a neutral default is used. |
| `texture_<variant>.png` | Optional texture variants, such as `texture_worn.png` |
| `animations/<name>.glb` | One clip per file. The file name is the clip name. |
| `states.yaml` | Only for objects with states (see Static objects) |
| `provenance.yaml` | Source, author and licence. Required. |

**What lives inside `mesh.glb`**

Everything that belongs to the mesh is authored in Blender and exported in the one glTF file, so nothing is repeated in YAML:

- **Skeleton and skin weights.** glTF stores the skeleton together with the skinned mesh.
- **Sliders and expressions.** Shape keys. Sliders are named after the group's reference body's shape keys. Expressions use the ARKit 52 names (ADR 0005).
- **Standard bone names.** Bones carry Godot's humanoid profile names (`Hips`, `Spine`, `Head`, `LeftEye`, ...). The cook step renames source bones to them.
- **Physics weights.** Blender custom properties on bones or objects, exported as glTF extras: `mass`, `joint` (`hinge` or `ball`), `axis`, `limits`. glTF has no ratified physics standard yet; if one settles, it can replace the extras without changing the folder layout.
- **Light sources.** Point, spot and directional lights, as standard glTF lights (`KHR_lights_punctual`). A lamp carries its own light. Point and spot intensities are in candela, as glTF specifies. The engine converts them to its own units at load, with 1.0 standing for 800 lumens, about one 60 W bulb. Glowing surfaces, such as a lampshade, use an emissive material, because area lights do not export. Shadow settings are custom properties.
- **Collision shapes.** Child objects whose names end in `-colonly`, which is Godot's import convention. A shape parented to a bone moves with that bone.
- **Points.** Empties with standard name prefixes: `marker_<action>` (where an NPC stands), `grip_<name>` (where hands go), `socket_<name>`, `hair_<role>` (hair collision volumes).

The linter reads these out of the glTF and checks them. The cook step turns them into the engine's form.

**What still needs YAML**

Only facts that no folder or file can express:

| File | Holds |
| --- | --- |
| `pack.yaml` | version, dependencies, replacements |
| `game.yaml` | packs to load, start room |
| `npc/<name>.yaml` | which body, head, skin, face, eyes and headgear make up an NPC |
| `states.yaml` | an object's states, and which animation moves between them |
| `placements.yaml` | what stands where in a room |
| `provenance.yaml` | where an asset came from |

## Inside a pack

```text
packs/core/
├── pack.yaml
│
├── platform/                            platform-wide definitions
│   ├── primitives.yaml                  primitive names and parameter types scripts may call
│   ├── failure_reasons.yaml
│   └── physics_materials.yaml           wood, metal, cloth, stone
│
├── eyes/                                eyes for every group's heads (docs/formats/eyes.md)
│   └── grey_blue/
│       ├── iris.png                     the eye seen from the front, about 2048 pixels
│       ├── eye.yaml                     where its pupil and iris are, how the pupil closes
│       └── provenance.yaml
│
├── animations/
│   └── face/                            platform-wide facial clips, ARKit shapes only, with their sound: talk_test.glb,
│                                        talk_test.wav, ... (docs/formats/face_clips.md)
│
├── groups/human/                        a group: one or more characters sharing mesh, UVs, skeleton
│   ├── skeleton/
│   │   └── mesh.glb                     the group's skeleton and skin weights, on an untextured body (docs/formats/group_skeleton.md)
│   ├── animations/                      the group's body clips, converted onto its skeleton: idle_loop.glb, walk_loop.glb, ...
│   ├── sliders/mesh.glb                 the group's sliders, as shape keys on its reference body (docs/formats/sliders.md)
│   ├── expressions/mesh.glb             the ARKit face shapes, as shape keys on its reference body (docs/formats/expressions.md)
│   ├── reference/                       the group's contract, by example
│   │   ├── neck/
│   │   │   └── mesh.glb                 the neck contract: rings of points every head and body meets.
│   │   │                                Optional: only for groups that swap heads
│   │   ├── body/
│   │   │   ├── mesh.glb                 skeleton with humanoid bone names, neck ring, body UVs, slider shape keys,
│   │   │   │                            default physics weights, sockets, hair volumes
│   │   ├── head/
│   │   │   ├── mesh.glb                 neck ring, head UVs, ARKit 52 shape keys,
│   │   │   │                            Jaw, LeftEye and RightEye bones
│   │   └── skin_palettes.yaml           palettes and the reference skin tone
│   │
│   ├── bodies/
│   │   └── athletic_male/
│   │       ├── mesh.glb
│   │       ├── provenance.yaml
│   │       └── animations/              only clips that replace the group's clips for this body
│   │
│   ├── heads/
│   │   └── john/
│   │       ├── mesh.glb
│   │       ├── provenance.yaml
│   │       ├── front.yaml, front.png    optional: the face's own surface (docs/high_res_textures.md, step 2)
│   │       └── animations/              only clips that replace platform facial clips for this head
│   │
│   ├── skins/                           body textures, one PNG each
│   │   ├── hirsute.png
│   │   ├── hirsute.normal.png
│   │   └── provenance.yaml              one entry per texture
│   │
│   ├── faces/                           face textures, one PNG each, eyebrows painted in
│   │   ├── john.png
│   │   ├── john.front.png               optional: the face's own picture, for a head with front.yaml
│   │   └── provenance.yaml
│   │
│   └── headgear/                        the subfolder is the layer
│       ├── hair/
│       │   └── short_messy/
│       │       ├── mesh.glb             bone chains with physics weights
│       │       ├── texture.png
│       │       └── provenance.yaml
│       └── hats/
│           └── flat_cap/
│               ├── mesh.glb
│               ├── texture.png
│               └── provenance.yaml
│
├── npc/
│   └── john.yaml
│
├── static/                              the subfolder is the category
│   ├── tables/
│   │   └── a_usual_table/
│   │       ├── mesh.glb
│   │       ├── texture.png
│   │       └── provenance.yaml
│   ├── lamps/
│   │   └── oil_lamp/
│   │       ├── mesh.glb                 includes a point light and an emissive glass material
│   │       ├── texture.png
│   │       └── provenance.yaml
│   ├── crates/
│   │   └── pine_crate/
│   │       ├── mesh.glb                 mass on the root object, so it can be knocked over
│   │       ├── texture.png
│   │       ├── texture_worn.png
│   │       └── provenance.yaml
│   └── chests/
│       └── oak_chest/
│           ├── mesh.glb                 bones base and lid; hinge on lid; marker_open
│           ├── texture.png
│           ├── states.yaml
│           ├── provenance.yaml
│           └── animations/
│               ├── open.glb
│               └── close.glb
│
├── interiors/                          an interior holds one or more rooms
│   └── tavern/
│       ├── mesh.glb                    walls, floor, -colonly collision, glTF lights,
│       │                                cameras (bookmarks), marker_ empties, viewer_ walls
│       ├── placements.yaml
│       └── provenance.yaml
│
└── behaviors/
    ├── go_to.lua                        parameters and outcomes declared in the script
    ├── sit_on.lua
    └── say.lua
```

## Groups

A group is one or more characters that share a mesh topology, UV layout and skeleton: a single imported character with its outfits, or a family of characters on one base mesh. A group is defined by its `reference/` folder. The reference body and head **are** the contract. Every body in the group has the reference body's skeleton, UV layout and slider shape keys. In a group that splits heads from bodies, every head and body shares the reference neck ring and every head has the reference head's UV layout. There is no separate schema to keep in sync. A group is also one clothing size and one creature size, named like `female_medium_humanoid_m` (docs/design.md, Groups): every body in it wears every garment in it.

Every head keeps its own eyeballs, on its `LeftEye` and `RightEye` bones. An eye, `<pack>/eyes/<name>/`, fits any of them in any group: the engine gives the eyeballs a surface of their own and lays the eye's picture on it from the front (docs/formats/eyes.md).

**The groups today** work differently from the above, as a first step. Their heads and bodies come from different sources, each with its own mesh, UVs and texture. What a group's heads and bodies share is its neck contract, `reference/neck/mesh.glb` (docs/formats/neck_contract.md): next to the seam, every head and body has its neck rebuilt as a band that passes through the contract's rings and ends in its exact seam points, so any head joins any body without a gap or a crease. Until heads share one UV layout, a face texture goes only with its own head and a skin only with its own body, and heads keep their own eyeballs, which `eyes:` gives a picture of its own. How the groups are built from downloads is in `packs/core/README.md`; adding a head or body, step by step, is in `docs/agents/recover_head.md`. Each group has its own contract (`female_medium_humanoid_m` measured from the neck of `young_human`, made with MPFB, `male_medium_humanoid_m` from `young_man`); heads and bodies do not mix between them.

All bones in the group have canonical rest orientations: each bone's Y axis points at its main child and Z to the front; the eye bones are world-aligned. Each head and body also has its Neck bone moved along the neck so the seam sits at a fixed distance below the eyes. So the neck's frame means the same thing on every skeleton, which is what lets any head sit on any body.

Inside a group, everything fits with everything: any body, any head, any skin, any face, any eyes, one headgear item per layer. Across groups, parts and textures do not transfer.

Every NPC in a group shares the group's skeleton (`skeleton/mesh.glb`), skin weights and body animations (`animations/`); docs/formats/group_skeleton.md. Clips reach every group by conversion: each group follows Godot's humanoid bone names (ADR 0005), so one source clip converts onto any group. A group whose characters are single meshes has no `heads/` folder; the face shapes are on the body mesh.

A pack that has a `groups/human/` folder **without** a `reference/` folder adds to the existing human group. A pack that has a folder **with** a `reference/` folder defines a new group. Defining a group whose name already exists is an error.

**An NPC file**

```yaml
# packs/core/npc/john.yaml
group: human
body: athletic_male
skin: hirsute
head: john
face: john
eyes: grey_blue
headgear: [hair/short_messy]
palette: tone_04
sliders: { weight: 0.3, upper_body_tone: 0.7 }
```

An NPC belongs to one group and takes every part from it, so the file names the group once and each part by its short name: `body: athletic_male` is the group's `bodies/athletic_male/`, `skin: hirsute` its `skins/hirsute.png`, `headgear: [hair/short_messy]` its `headgear/hair/short_messy/`. The eyes are the exception: `eyes: grey_blue` is any pack's `eyes/grey_blue/`, since an eye fits every group. A part may come from any pack that defines or extends the group; the pack check at start keeps those names unique. A path such as `core/groups/human/bodies/athletic_male` is an error: parts cannot be taken from another group.

## Static objects

`static/<category>/<name>/` is one kind of object, such as a table or a chest. The category is free-form, and it doubles as a tag for behaviors ("go to the nearest table").

**What the files decide**

| Object | Files | Physics |
| --- | --- | --- |
| a_usual\_table | mesh.glb, texture.png | no mass, so it never moves |
| pine\_crate | mesh.glb with mass on the root | can be knocked over, pushed or picked up |
| oak\_chest | mesh.glb with bones and joints, animations, states.yaml | parts move by animation or joint |

The physics mode follows from what is in the mesh. Nobody declares it.

A moving object's root node carries glTF extras: `mass` in kilograms, which makes it a rigid body, plus optional `bounce` (0 dead to 1 perfectly elastic, default 0) and `friction` (default 1). Its `-colonly` children are its collision shapes. On a `-colonly` node, the extra `shape: sphere` or `shape: box` asks for an exact primitive fitted to that mesh's bounds; otherwise the shape is the mesh's convex hull. An object with mass and no `-colonly` child collides with the convex hull of its visible meshes. Example: `packs/core/static/toys/bouncy_ball/`. Lighting is the same for every object: real-time, from the glTF lights in the interior and its objects.

**`states.yaml`**

Only an object with states has this file. It lists each state and the actions that leave it. An action's name is the name of its animation file, and of its marker in the mesh:

```yaml
# static/chests/oak_chest/states.yaml
initial: closed
closed:
  open: open      # action "open" plays animations/open.glb and ends in state open
open:
  close: closed
```

A table has no `states.yaml` and no animations: just a mesh and a texture.

**Tint**

The light tint is set per placement in an interior's `placements.yaml`, not on the object, so the same table can sit under a warm lamp in one place and in cool daylight in another. This also settles open question 1: the tint is the colour of the light that reaches the object.

Each placement is keyed by an instance name, which behaviors use to mean that particular object ("the bar chest", not "a chest"). Positions are in metres, with Y up. Facing is in degrees around the vertical axis.

```yaml
# interiors/tavern/placements.yaml
bar_table:
  object: core/static/tables/a_usual_table
  at: [2.0, 0.0, 1.5]
  facing: 90
  tint: [1.0, 0.92, 0.80]
bar_chest:
  object: core/static/chests/oak_chest
  at: [4.0, 0.0, 0.5]
  facing: 180
  variant: worn
lamp:
  object: core/static/lamps/oil_lamp
  at: [2.0, 3.0, 1.5]
```

The full format, with every field, the coordinate system and the error messages, is in [formats/placements.md](formats/placements.md). A working example is `packs/testbed/interiors/test_room/`: one room, one table and one ceiling lamp. NPC placement is not designed yet.

## Mods

A mod is a pack. It lives in `mods/`, or in a game's `packs/` folder if it belongs to one game. It can do four things:

- **Add parts to a group.** It adds a `groups/human/` folder with no `reference/` inside. For example, `mods/more_hair/groups/human/headgear/hair/braids/` creates the ID `more_hair/groups/human/headgear/hair/braids`, and any human NPC can wear it.
- **Add objects, NPCs, interiors or behaviors.** It drops folders into `static/`, `npc/`, `interiors/` and `behaviors/`.
- **Replace an asset.** It lists the replacement in `pack.yaml`. Every reference to the old ID then resolves to the new one.
- **Define a new group.** It adds a folder such as `elf/` with its own `reference/`.

```yaml
# mods/hd_faces/pack.yaml
version: 0.1.0
depends: [core@0.1]
replaces:
  core/groups/human/faces/john: hd_faces/groups/human/faces/john
```

A pack's ID is its folder name, so `pack.yaml` does not repeat it.

**Group names are checked at start.** A `groups/<name>/` folder that holds `reference/` or `skeleton/` defines the group `<name>`; one without either extends the group that another pack defines. The viewer refuses to start, and `./run packcheck` and `./run human_group check` fail, when:

- two packs define the same group, such as `core/groups/man` and `testbed2/groups/man` both with a `skeleton/`. Rename one, or drop its `reference/` and `skeleton/` so that it extends the other;
- a pack extends a group that no pack defines;
- an extending pack has a part the defining pack already has, such as `bodies/ecorche`, and its `pack.yaml` does not list the old ID (`core/groups/man/bodies/ecorche`) under `replaces:`. A part is an entry two levels down in the group, named without extensions, so `skins/carla.normal.png` is part of `skins/carla`.

## Conventions

**IDs are paths**

An ID is the asset's path under the pack root, starting with the pack name and without a file extension:
- `core/static/tables/a_usual_table` is the folder `packs/core/static/tables/a_usual_table/`.
- `core/groups/human/skins/hirsute` is the file `packs/core/groups/human/skins/hirsute.png`.
- An entry inside a YAML file adds the entry name: `core/platform/physics_materials/wood`.

The loader finds platform packs in `packs/`, standalone mods in `mods/` and game packs in `games/<game>/packs/`. References always use the full ID.

**Committed or generated**

| Path | Committed | Notes |
| --- | --- | --- |
| packs/, mods/, games/\*/packs/ | Yes | Cooked assets. Large binaries go through Git LFS. |
| source\_assets/, games/\*/source\_assets/ | Yes | Authoring files. Only redistributable licences. |
| source\_assets/imports/ | No | Raw downloads before conversion. |
| packs/local/, mods/local/ | No | Packs holding assets that may not be redistributed. |
| core/, engine/, npc\_service/, tools/, docker/ | Yes | Code. |
| tests/, games/\*/tests/ | Yes | Scenarios, reference images, recorded model responses. |
| docs/ | Yes | Including architecture decision records. |
| build/ | No | Run reports, viewer sessions and engine build output. |

**Rules**

- Directory and file names use lowercase snake\_case.
- An asset folder contains only standard file names. The linter rejects unknown files.
- Blender exports use one pinned set of glTF export settings, including the lighting unit mode, so light intensities mean the same thing in every pack.
- YAML only for facts no file or folder can express. A YAML file never lists files that sit next to it.
- References use full IDs, never file paths or extensions.
- Every NPC's parts come from one group.
- A group's reference folder is its contract. A pack can add to a group but never change its reference.
- Every asset has a `provenance.yaml`. For single-file assets such as skins, one `provenance.yaml` in the folder has an entry per file. The linter fails an asset without one.
- Assets whose licence forbids redistribution live only in `packs/local/` or `mods/local/`.
- Every script runs through Docker, started with `./run <tool>`.
- Every pack, tool, game and mod has a README.md.
