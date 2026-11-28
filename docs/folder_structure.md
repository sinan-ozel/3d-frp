# NPC World: Folder Structure

Nov 28, 2026 · @Sinan

## Top-level layout

The repository keeps the platform (code and tools), the shared packs and the games apart. A game can change without touching the platform, and a game folder can later move to its own repository.

```text
3d-frp/
├── README.md
├── run                          thin host wrapper: ./run <tool> → docker compose run <tool>
├── compose.yaml                 one service per tool
├── versions.toml                pinned Godot, .NET and Blender versions, read by host and images
├── docker/                      shared base images
│   ├── python/Dockerfile
│   ├── blender/Dockerfile       headless Blender for batch exports
│   └── godot/Dockerfile         headless Godot .NET for scenario runs
├── docs/
│   ├── design.md                design document
│   ├── requirements.md          requirements document
│   ├── folder_structure.md      this document
│   ├── glossary.md
│   └── adr/                     architecture decision records
│
├── packs/                       platform packs, cooked and committed
│   ├── core/                    contracts only: schemas, lists, palettes
│   ├── shared/                  asset library every game may use
│   └── testbed/                 smallest pack that exercises every contract
│
├── source_assets/               authoring files for platform packs, never loaded by the engine
│   ├── core/                    reference triplet, reference clips
│   ├── shared/
│   │   ├── bodies/
│   │   ├── heads/
│   │   ├── hair/
│   │   ├── body_textures/
│   │   ├── face_textures/
│   │   └── statics/
│   ├── testbed/
│   └── imports/                 raw downloads (NIF, FBX, glTF) before conversion
│
├── games/                       one folder per game
│   └── example_game/
│       ├── game.toml            packs to load, versions, start room, settings
│       ├── packs/               this game's own packs
│       │   └── example_game_main/
│       ├── source_assets/       authoring files for this game's packs
│       └── tests/
│           └── scenarios/       this game's scenarios
│
├── core/                        engine-independent library
│   ├── pack_loader/
│   ├── game_loader/             reads game.toml, resolves pack order and overrides
│   ├── scenario/                scenario file format and runner logic
│   ├── control_protocol/        control interface command definitions
│   ├── behavior_runtime/        sandboxed script runtime for behaviors, routines, quests
│   ├── quests/                  quest state and events (quest content lives in game packs)
│   ├── npc_actions/             action schema and queue shared with the NPC service
│   └── state_hash/
│
├── engine/                      Godot project
│   ├── adapter/                 rendering, physics, animation, skeletons, spring bones
│   ├── primitives/              engine side of each primitive: navigate, play clip, IK reach
│   ├── shaders/                 skin seam blend, hair, room lighting
│   ├── testbed_app/             viewer window and headless entry point
│   ├── viewer/                  free camera, bookmarks, fourth wall, pickers, overlays
│   ├── hot_reload/              receives changed IDs, swaps assets, session restore
│   └── control_interface/       server side of the control protocol
│
├── tools/                       Python scripts; each tool has its own Dockerfile and requirements.txt
│   ├── cook/                    source files to cooked assets
│   ├── lint/                    pack linter
│   ├── watch/                   file watcher: re-cook, lint, notify the running app
│   ├── retarget/                body animation retargeting
│   ├── skin_normalise/          Lab normalisation and seam-band data for skin textures
│   ├── import/                  converters for outside assets into core contracts
│   └── iterate/                 one-command build, run and report
│
├── npc_service/                 MCP server, final phase; tools generated from behaviors
│
├── tests/                       platform tests
│   ├── unit/
│   ├── contract/                testbed scenarios: collision, seam, hair, animation, face, behaviors
│   ├── scenarios/               scenario files, including saved-as-test ones
│   ├── fuzz/
│   ├── golden/                  reference images and hashes
│   └── llm_cassettes/           recorded model responses
│
└── build/                       generated, not committed
    ├── reports/                 one folder per run
    └── sessions/                viewer session files for restart and restore
```

**Why it is laid out this way**

- **packs/ against games/.** `packs/` holds only what every game shares. Anything one game needs goes in that game's folder, so the platform never collects game-specific content.
- **core/ against packs/core/.** `core/` is code. `packs/core/` is data: the contracts that code enforces. They have the same name because they are two halves of one idea.
- **shared/ against core.** Shared is a content library and changes often. Core holds contracts and changes rarely. Keeping them apart lets a new hairstyle ship without a contract version bump.
- **source_assets/ next to every set of packs.** Platform packs have theirs at the top level, and each game has its own. The cook step always knows which pack a source file feeds.

## Pack internals

Every pack has a `manifest.toml` at its root. Every asset lives in its own directory with one TOML manifest named after its type, plus a `provenance.toml` recording source, author, licence and changes.

**Core pack (contracts only)**

```text
packs/core/
├── manifest.toml
├── schema/
│   ├── skeleton_schema.toml     body bone names, hierarchy, axes, units
│   ├── face_rig_schema.toml     jaw, eye, eyelid bones, expression blend shape names
│   ├── sockets.toml             head, hands, feet, hair attachment
│   ├── seam_classes.toml        neck ring classes (S, M, L assumed)
│   ├── uv_layouts.toml          body and head UV layouts textures must fit
│   ├── sliders.toml             slider names and ranges
│   ├── hair_volume_roles.toml   skull, neck, shoulders, upper back
│   ├── body_animation_list.toml required body clip names
│   ├── face_animation_list.toml required facial clip names
│   ├── primitives.toml          primitive names and parameter types scripts may call
│   ├── failure_reasons.toml     the fixed list of behavior failure reasons
│   └── marker_tags.toml         standard marker tags: seat, door, counter, spawn
├── reference/
│   ├── reference_triplet/       triplet the core body clips are authored against
│   └── reference_head/          head the core facial clips are authored against
├── animations/
│   ├── body/                    reference body clips, retargeted at cook time
│   └── face/                    reference facial clips
├── physics/
│   ├── materials.toml
│   ├── body_physics_template.toml  which bones take physics shapes, default limits
│   └── spring_bone_presets.toml
└── skin/
    ├── palettes.toml
    └── reference_tone.toml      neutral tone every skin texture is normalised to
```

**Asset directories (shared, testbed and game packs)**

Shared, testbed and game packs all use the same layout. The testbed is shown with its real contents. A pack contains only the asset-type directories it provides.

```text
packs/testbed/
├── manifest.toml
│
├── bodies/                          body triplets: mesh, skeleton, animations together
│   ├── mannequin_short/
│   │   ├── body.toml
│   │   ├── provenance.toml
│   │   ├── mesh.glb
│   │   ├── skeleton.glb
│   │   ├── physics.toml             physics weights: per-bone mass, shape, joint limits
│   │   ├── collision.toml           movement capsules, step height
│   │   ├── hair_volumes.toml        neck, left and right shoulder, upper back
│   │   ├── morphs/                  one file per slider
│   │   └── animations/              override clips only; the rest are retargeted
│   ├── mannequin_medium/
│   ├── mannequin_tall/
│   └── mannequin_odd/               long legs, short torso
│
├── heads/                           head meshes with their own animations
│   ├── round_a/
│   │   ├── head.toml
│   │   ├── provenance.toml
│   │   ├── mesh.glb
│   │   ├── face_rig.glb             jaw, eye, eyelid bones and expression blend shapes
│   │   ├── animations/              facial clips: blink, visemes, expressions
│   │   ├── morphs/                  head shape sliders
│   │   └── hair_volumes.toml        skull
│   └── narrow_a/
│
├── hair/                            separate hair objects
│   ├── short_a/
│   │   ├── hair.toml
│   │   ├── provenance.toml
│   │   ├── mesh.glb
│   │   ├── hair_skeleton.glb
│   │   ├── physics.toml             physics weights: stiffness, drag, gravity, radius
│   │   └── textures/                albedo with alpha, normal, root-to-tip gradient
│   └── long_a/
│
├── body_textures/                   body skin collection, independent of any body
│   ├── plain_a/
│   │   ├── body_texture.toml        UV layout, seam-band statistics
│   │   ├── provenance.toml
│   │   ├── albedo.ktx2
│   │   ├── normal.ktx2
│   │   ├── roughness.ktx2
│   │   └── occlusion.ktx2
│   └── plain_b/
│
├── face_textures/                   face skin collection, independent of any head
│   ├── plain_a/
│   │   ├── face_texture.toml        UV layout, seam-band statistics
│   │   ├── provenance.toml
│   │   ├── albedo.ktx2
│   │   ├── normal.ktx2
│   │   ├── roughness.ktx2
│   │   └── occlusion.ktx2
│   └── plain_b/
│
├── statics/
│   ├── crate/
│   │   ├── static.toml              mesh, tint, collision shape, interaction points
│   │   ├── provenance.toml
│   │   ├── mesh.glb
│   │   ├── collision.toml
│   │   ├── lighting/                baked lighting set
│   │   └── textures/
│   │       ├── pine/                one directory per variant
│   │       ├── painted/
│   │       └── worn/
│   ├── table/
│   └── lamp/
│
├── rooms/
│   └── test_room/
│       ├── room.toml                light budget, viewer walls
│       ├── shell.glb                walls, floor, ceiling, door, stairs
│       ├── collision.toml
│       ├── lights.toml
│       ├── probes.toml              reflection and light probes
│       ├── lighting/                baked lighting
│       ├── cameras.toml             named camera bookmarks for viewer and harness
│       ├── markers.toml             named points with facing and tags
│       └── placements.toml          static objects and NPCs, with positions
│
├── behaviors/                       test behaviors; the common catalogue lives in shared
│   └── walk_square/
│       ├── behavior.toml            parameters, preconditions, outcomes, interruptible
│       └── behavior.lua             script body (extension depends on open question 4)
│
└── npcs/
    └── guard_01.toml                body + head + hair + body texture + face texture
```

The shared pack's `behaviors/` holds the common catalogue: go\_to, look\_at, sit\_on, stand\_up, pick\_up, put\_down, give, use, say, emote, follow, wait and wait\_until.

**Game packs**

`games/<game>/packs/<pack>/` uses the same layout. It may also hold asset types only games use, such as `quests/`, and its own behaviors and routines in `behaviors/`. A game pack lists core and, usually, shared as dependencies. It may override shared IDs but not core ones.

## Conventions

An asset ID maps to a directory by a fixed rule, a pack's location is found through the game being loaded, and everything generated is kept out of source control.

**ID to path**

Directory and file names use lowercase snake\_case. The ID names the type in the singular, and the directory uses the plural. Pack locations are resolved by the game loader: platform packs from `packs/`, and game packs from `games/<game>/packs/`. So `testbed:body/mannequin_tall` resolves to `packs/testbed/bodies/mannequin_tall/`, and `example_game_main:room/tavern` to `games/example_game/packs/example_game_main/rooms/tavern/`.

| ID type | Directory | Manifest file |
| --- | --- | --- |
| body | bodies/ | body.toml |
| head | heads/ | head.toml |
| hair | hair/ | hair.toml |
| body_texture | body_textures/ | body_texture.toml |
| face_texture | face_textures/ | face_texture.toml |
| static | statics/ | static.toml |
| room | rooms/ | room.toml |
| npc | npcs/ | one TOML file per NPC |
| behavior | behaviors/ | behavior.toml plus one script file (behaviors and routines) |
| quest | quests/ | one script file per quest, in the behavior language (game packs only) |

**Committed or generated**

| Path | Committed | Notes |
| --- | --- | --- |
| packs/, games/\*/packs/ | Yes | Cooked assets. Large binaries go through an LFS-style mechanism. |
| source\_assets/, games/\*/source\_assets/ | Yes | Authoring files, never loaded by the engine. Only redistributable licences. |
| source\_assets/imports/ | No | Raw downloads before conversion. Kept locally, listed in provenance. |
| core/, engine/, npc\_service/, tools/ | Yes | Code. |
| tests/, games/\*/tests/ | Yes | Scenarios, reference images and recorded model responses. |
| docs/ | Yes | Including architecture decision records. |
| build/ | No | Run reports, viewer sessions and engine build output. Each run writes build/reports/\<run-id>/. |

**Rules**

- Nothing refers to an asset by file path outside a manifest.
- Every script runs through Docker, started with `./run <tool>`. No tool assumes Python packages on the host.
- Every asset directory has a provenance.toml. The linter fails an asset without one.
- Assets whose licence forbids redistribution live only in uncommitted local packs.
- Every pack, tool and game has a README.md stating its purpose and how to run it.
- Reference images in tests/golden change only through an explicit update command.
- A scenario saved from the viewer lands in the loaded game's tests/scenarios/, or in tests/scenarios/ for the testbed. Its name records the date and the part IDs.

**The scaffold**

A scaffold can be generated from this document: every directory above with a README.md in each, manifest.toml files for the core, shared and testbed packs, and a game.toml for example\_game. It has no assets and no engine project.
