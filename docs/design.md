# NPC World: Design Document

Nov 28, 2026 · @Sinan

## Overview and goals

NPC World is a pack-driven 3D platform for lit interior rooms. It is meant to host several games. NPCs are assembled from swappable parts, and every change can be seen at once in a live room and checked by an automated harness.

**Goals**

- A fast visual QA loop. Change an asset or code, and the room you are looking at updates. You watch through an invisible fourth wall and can orbit, pan, zoom and fly the camera.
- Realistic lighting inside rooms. Open terrain is out of scope.
- Physics for collision, ragdolls and hair.
- NPCs built from three parts plus textures:
  - a body triplet: mesh, skeleton and animations, with physics weights on the skeleton
  - a head: mesh and its own facial animations
  - headgear (hair, a hat or a helmet): mesh, optional bone chains with physics weights, and textures
  - a skin (body texture) and a face texture, chosen separately and blended seamlessly. Eyebrows are painted into the face texture.
  - eyes: an eyeball mesh with an eye texture, turning to look at things
  - all from one group, whose parts are guaranteed to fit together. A group is one character or a family of characters on one base mesh.
- One body animation library per group, converted onto the group's shared skeleton from sources with standard bone names (Godot's humanoid profile), and one facial animation library for every character on the platform, through standard facial blend-shape names (ARKit 52).
- Static objects (tables, crates, chests, doors): a mesh and a texture, with physics weights, and sometimes a skeleton, animations and states.
- Several games on one platform, and deep moddability. The core pack is available to every game. Each game, and any mod, brings its own packs, which can add parts, replace assets or define new groups.
- Open-licence assets where possible. Assets we build ourselves only where nothing suitable exists.
- LLM-native development: a human or an LLM can make a change, run one command, and read the result as text and images.
- NPC behavior built from high-level, story-like actions written in a scripting language, such as "go to marker tavern_door" or "sit at the nearest free chair".
- Those actions exposed to an LLM as an MCP server, built last.

**Non-goals**

- Open worlds, outdoor terrain, multiplayer.
- Large height changes within a group. The height slider moves only a little; a much shorter or taller character is another group.
- Runtime dependence on any third-party asset format. NIF, glTF and FBX are import formats only.
- Skyrim compatibility beyond importing: no tint masks, no model-space normal maps at runtime, no HKX animations (ADR 0004).

**Guiding principles**

1. **Packs, not paths.** Assets are referenced by ID and resolved through pack manifests.
2. **Contracts in groups, variety in packs.** A group such as human defines what a skeleton, seam, texture or slider must satisfy. Packs, including mods, supply the variety.
3. **The platform knows nothing about any one game.** A game is a folder of packs and settings on top of the platform.
4. **See it live, then pin it as a test.** Problems are found by eye in the live room and fixed as recorded scenarios.
5. **Test the engine on a tiny known pack.** The testbed room is built from plain mannequins with exact geometry, so "correct" has a number attached.
6. **Text first, pixels second.** Every test writes state as text. Images are for the questions text cannot answer.
7. **LLM last, behind record and replay.** Model output never enters a test unless it was recorded.

**Terms used in this document**

| Term | Meaning |
| --- | --- |
| Body triplet | One mesh, one skeleton with physics weights, and one animation list, authored together at true size |
| Physics weights | Per-bone physics data. On a body: mass, collision shape and joint limits. On hair: stiffness, drag, gravity and collision radius. |
| Head | The mesh holding the face, with the ARKit 52 shape keys. In a group that swaps heads it is a separate mesh joined at the neck seam; otherwise it is part of the body mesh. |
| Group | One or more characters that share a mesh topology, UV layout and skeleton, so all their bodies, heads, skins, faces and headgear fit together. A single character is a group of one. |
| Body animation contract | Godot's `SkeletonProfileHumanoid` bone names. Every skeleton maps onto them, so one body clip plays on every character (ADR 0005). |
| Facial animation contract | The ARKit 52 blend-shape names, plus the `Jaw`, `LeftEye` and `RightEye` bones. Every face has them, so one facial clip plays on every character (ADR 0005). |
| Headgear | Hair, a hat or a helmet: mesh, optional bone chains with physics weights, and textures, attached to a head. Each item occupies one layer, such as hair or hat. |
| Skin | A body texture: a PNG plus optional normal, roughness and occlusion maps |
| Face | A face texture, made the same way as a skin. Eyebrows are part of it. |
| Eyes | An eye texture on the group's eyeball mesh, which turns with the `LeftEye` and `RightEye` bones |
| Slider | A morph weight from 0 to 1 that changes mesh shape only, never bones |
| NPC | A YAML file naming a body, a head, headgear, a skin, a face and eyes from one group, with a skin palette and slider values |
| Interior | A place made of one or more rooms: a mesh for the architecture, plus placed static objects. Starts with one room. |
| Static object | Room furniture: a folder with a mesh and a texture, and sometimes animations and a states file |
| Marker | A named point in a room with a facing and tags such as seat, door or counter |
| Primitive | A low-level engine action: navigate to a point, play a clip, reach with IK, attach an item |
| Behavior | A story-like action written in the scripting language, such as go_to(marker), built from primitives |
| Routine | A longer script made of behaviors, such as opening the tavern for the day |
| Pack | A directory with a manifest that provides typed, ID-addressed assets |
| Game | A folder that names the packs it uses, carries its own packs and has its own settings |
| Viewer | The testbed app in window mode: a live room seen through a fourth wall, with a free camera |
| Testbed | The smallest pack that exercises every contract: one room, a few mannequins, a few objects |

## Architecture

Packs feed an engine-independent core, a thin engine adapter draws and simulates the result, and one control interface serves the viewer, the test harness and, later, the NPC service.

```text
 source assets ──► cook + lint ──► packs (core, testbed, game packs, mods)
       ▲               ▲                         │
       │               │                         ▼
   file watcher ───────┘               core library (engine-independent)
                                                 │
                                                 ▼
                                    engine adapter (Godot): render, physics,
                                    skeletons, spring bones, lighting
                                                 │
                                                 ▼
                                    testbed app: viewer window or headless
                                                 │
                                        control interface
                                   ┌─────────────┼──────────────┐
                                   ▼             ▼              ▼
                              live reload   scenario runner   NPC MCP service
                                            + report writer   (built last)
```

**Layers**

- **Source assets and tools.** Authoring files stay outside the packs. The cook and lint tools convert, retarget, normalise skin colour and validate them offline.
- **File watcher.** Watches source assets and packs. When a file is saved, it re-cooks only the affected assets and tells the running app which IDs changed.
- **Packs.** Content and contracts, addressed by ID.
- **Core library.** Engine-independent logic: pack loader, game loader, scenario format, behavior runtime, quest logic, NPC action schema, state hashing. It has no rendering code and runs without a GPU.
- **Behavior runtime.** Runs behavior, routine and quest scripts in a sandbox on the simulation tick. Scripts reach the world only through primitives.
- **Engine adapter.** Rendering, lighting, skeletons, spring bones and physics. Physics scenarios run in the engine's headless mode, which needs no GPU.
- **Testbed app.** One executable. It opens the viewer window or runs headless, and loads any game folder or the testbed alone.
- **Control interface.** A small typed command set over a local socket: load a game or scene, reload asset IDs, step N ticks, query an entity, capture a screenshot, run a scenario, fetch the log.
- **Harness.** Scenario runner and report writer, built on the control interface.
- **NPC MCP service.** Built last. It calls the same control interface and exposes NPC actions to an LLM client.

**Technology choices (proposed)**

- Godot 4.x, .NET build, as the engine, with Jolt for physics and `SpringBoneSimulator3D` for hair. The latest stable release on 2026-11-28 is 4.7.2, and 4.8 is at release candidate 1. The exact release to pin is open question 8.
- C# for the core library and the engine adapter. Python for scripts.
- Docker for every script. See Scripts and containers.

**Scripts and containers**

Every script runs in a Docker container defined in the repository. Nothing runs against host-installed Python or host libraries.

- **What counts as a script.** The cook, lint, retarget and skin-normalise tools, the file watcher, the one-command iteration runner, contact sheets and report writing, Blender batch exports, and the NPC MCP service.
- **What runs on the host.** The viewer window (it needs the desktop session), interactive Blender, the editor, and a single thin `./run` wrapper that calls `docker compose run <tool>`. Nothing else.
- **Images.** Each tool has its own Dockerfile. Shared base images (Python, Blender headless, Godot headless with .NET) live in one place. Base images and library versions are pinned. The Godot version in the headless image is read from the same version file the host viewer uses, so both run the same engine.
- **Runtime.** Containers run as the host user, with the repository mounted, and write only to `build/` and to the pack being cooked. Headless scenario runs use the GPU through the NVIDIA container runtime when screenshots are needed. Physics-only runs need no GPU.
- **Live reload.** The watcher container sees host file changes through the bind mount and notifies the host viewer over the control interface's local socket.
- Linux as the primary development platform, because headless runs, shell scripts and local model serving are simplest there. Other platforms are unconfirmed.
- glTF binary as the working interchange format, with Blender as the authoring tool.

## The live QA loop

The viewer is where most problems are first seen. Whatever is changed, the room on screen reflects it within a few seconds, without losing the camera position.

**What you see**

- One room, viewed from outside through a fourth wall. Viewer walls are the objects in a room's `mesh.glb` named `viewer_`. A wall between the camera and the room centre is hidden from the camera only: it still casts shadows, bounces light and blocks physics, so what you see is lit as if the room were closed.
- A free camera: orbit around a target, pan, zoom, and fly mode for getting close. Named camera bookmarks are saved per room, so humans and the harness can return to the same view.
- Pause, single-step, slow motion and a tick counter.
- Toggleable overlays: collision shapes, skeleton, per-bone physics shapes, contacts, seam gap heatmap, hair collision volumes, light volumes.
- Pickers for group, body, head, headgear, skin, face and skin palette, plus the sliders.

**What updates, and how**

| Change | What happens | Target (proposed) |
| --- | --- | --- |
| Pack data file (YAML) | Affected assets reload by ID in place. Simulation keeps running. | Under 1 s |
| Source asset saved (Blender export, texture) | The watcher re-cooks that asset, lints it, then hot-reloads its ID. A lint failure appears as an on-screen message and the old asset stays. | Under 3 s |
| Shader | Recompiled and swapped in place. | Under 2 s |
| Script or code | The app restarts and restores game, room, NPCs, slider values, camera and tick from a session file. | Under 10 s |

**From a visual find to a test**

A **save as test** key writes a scenario file from the current parts, textures, slider values, camera and tick. Something spotted by eye becomes a permanent headless check, and the scenario opens in the viewer again with one click.

**The LLM side of the loop**

An LLM uses the same running app through the control interface. It makes a change, waits for the reload event, captures a screenshot from a named camera bookmark, and reads the state log. A human can watch the same window while this happens.

## Content model

All content lives in packs, and packs are built to be modded. Assets are defined by **convention, not configuration**: an asset is a folder of files with standard names, and where the folder sits says what it is. YAML holds only facts that no file or folder can express. The full layout and naming rules are in the Folder Structure document.

**Packs**

- **core**: the base pack. Platform definitions in `core/platform/` (primitives, failure reasons, physics materials), the `human` group, and base NPCs, static objects, rooms and behaviors.
- **testbed**: the smallest pack that exercises every contract. Plain mannequins in the `human` group, one room, one static object of each kind.
- **game packs and mods**: live in a game's folder or stand alone. A mod can add parts to a group, add objects, NPCs, rooms and behaviors, replace assets, or define a new group.

**The folder is the class**

| Asset | Folder | Contents |
| --- | --- | --- |
| body | `<group>/bodies/<name>/` | `mesh.glb` (skinned, with skeleton, slider shape keys and physics weights), `animations/` for override clips only |
| head | `<group>/heads/<name>/` | `mesh.glb` (with the ARKit 52 shape keys), `animations/` for override clips only. Only in groups that split heads from bodies. |
| skin | `<group>/skins/<name>.png` | one PNG, optional `<name>.normal.png` and others |
| face | `<group>/faces/<name>.png` | the same as a skin |
| eyes | `<group>/eyes/<name>.png` | one PNG on the reference eyeball's UV layout, optional `<name>.normal.png` |
| headgear | `<group>/headgear/<layer>/<name>/` | `mesh.glb` (with bone chains and physics weights), `texture.png`. The subfolder is the layer, such as hair or hats. |
| static object | `static/<category>/<name>/` | `mesh.glb`, `texture.png`, optional `texture_<variant>.png`, `animations/`, `states.yaml` |
| interior | `interiors/<name>/` | `mesh.glb` (walls, floor, ceiling, collision, fixed lights, cameras, markers), `placements.yaml` |
| behavior | `behaviors/<name>.lua` | one script, declaring its own parameters and outcomes |
| npc | `npc/<name>.yaml` | which parts make up the NPC |

Every asset also has a `provenance.yaml`.

**What lives inside `mesh.glb`**

Everything about a mesh is authored in Blender and exported in the one glTF file:

- the skeleton and skin weights
- sliders and expressions, as shape keys
- physics weights, as Blender custom properties exported as glTF extras (`mass`, `joint`, `axis`, `limits`)
- light sources, as standard glTF lights (`KHR_lights_punctual`: point, spot, directional), with shadow settings as custom properties. Glowing surfaces use emissive materials.
- collision shapes, as child objects whose names end in `-colonly` (Godot's import convention)
- points, as empties with standard prefixes: `marker_`, `grip_`, `socket_`, `hair_`

The linter reads these from the glTF and checks them, so the mesh file is the single source of truth.

**What still needs YAML**

`pack.yaml` (version, dependencies, replacements), `game.yaml`, NPC files, `states.yaml`, a room's `placements.yaml`, and `provenance.yaml`. A YAML file never lists the files next to it.

**Groups**

A group is one or more characters that share a mesh topology, UV layout and skeleton. It can be a single character, such as one imported film character with its own outfits, or a family of characters on one base mesh, such as a MakeHuman crowd. Characters come from many sources (ADR 0004), and each source with its own mesh becomes its own group.

A group is defined by its `reference/` folder. The reference body and head **are** the group's contract. Every body in the group has the reference body's skeleton, UV layout and slider shape keys. If the group splits heads from bodies, every head has the reference head's neck ring and UV layout, and every body has the same neck ring. The group's eyeball mesh is `reference/eyes/mesh.glb`. Skin palettes sit next to them.

Inside a group, any body works with any head, skin, face, eyes, headgear and garment. Across groups, parts and textures do not transfer. What does transfer is animation: every group follows the same two name standards, below.

A group is also **one clothing size and one creature size**. As in life, clothes made for one size do not fit another, so a heavier build, a different size of shirt or a much taller kind of person is a new group, not a body in the same one. Groups are named for this: sex, then the size category of D&D 5e (tiny, small, medium, large), then `humanoid`, then the clothing size, such as `female_medium_humanoid_s`, `female_medium_humanoid_m` and `female_medium_humanoid_l`. The bodies inside a group are different meshes of the same size: a satyr can sit next to a human, on the same skeleton, wearing the same garments where its shape allows. Within a size, sliders (weight, tone, a little height and others) give each person their build. The clothing sizes of one creature size (`_s`, `_m`, `_l`) share one height and meet at their borders: the lightest `_m` is the heaviest `_s`, so an NPC can move to the next size. Creature sizes do not meet: `small` groups are shorter than `medium` ones by a gap no slider bridges.

A pack with a folder of an existing group's name and no `reference/` inside adds parts to that group. A pack with a folder that has its own `reference/` defines a new group.

**The two animation contracts**

All groups share two name standards (ADR 0005). They are the only contract between characters and animations. Meshes, UVs, proportions and extra bones stay free.

| Contract | Standard | What it guarantees |
| --- | --- | --- |
| Body animation | Godot's `SkeletonProfileHumanoid` bone names: `Hips`, `Spine`, `Chest`, `Neck`, `Head`, arms, legs, and optionally fingers, toes, `Jaw` and the eyes | Any body clip plays on any character. Extra bones, such as twist bones, are allowed and are not driven by shared clips. |
| Facial animation | The ARKit 52 blend-shape names (`eyeBlinkLeft`, `jawOpen`, `mouthSmileLeft`, ...), on the mesh holding the face, plus the `Jaw`, `LeftEye` and `RightEye` bones | Any facial clip plays on any face. Visemes and expressions are clips built from these shapes. |

A source character rarely uses these names. The cook step renames its bones and shape keys from a bone map and a shape map kept with the source, so cooked `mesh.glb` files always carry the standard names. A character whose source has no ARKit shapes needs them authored once.

**Games**

A game is a folder with a `game.yaml` that names the packs it loads and its start room. Packs load in the listed order, with core first.

```yaml
# games/example_game/game.yaml
version: 0.1.0
platform: "0.1"
packs: [core@0.1, example_game_main@0.1]
start_interior: example_game_main/interiors/tavern
```

**IDs and replacing assets**

An asset's ID is its path under `packs/` without the extension, such as `core/groups/human/bodies/athletic_male` or `core/static/tables/a_usual_table`. A pack replaces another pack's asset by listing it under `replaces:` in `pack.yaml`. A group's reference can't be replaced.

**An NPC**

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

**File formats**

YAML for the few data files, glTF binary for meshes, skeletons and animations, PNG for textures, and Lua (proposed) for behaviors.

**Authoring to cooked**

Source files (Blender, NIF, glTF, FBX) live outside the packs. A cook step converts each into the cooked form, runs the linter, and writes the result into the pack. Nothing about lighting is precomputed.

**Where assets come from**

Open-licence assets come first, and we build our own only to fill gaps. Each candidate is judged on its own for licence terms and quality. The full list, with links, rejected uploads and import steps, is in [asset_sources.md](asset_sources.md):

| Need | Sources |
| --- | --- |
| Hero characters | Blender Studio's character library (CC-BY): film and training rigs such as Snow, Rain, Einar and Ellie. High quality; Blender rigs that need converting. |
| More characters | Sketchfab models under CC-BY or CC0, from their original authors only. Quality varies; judge each one. |
| Crowds and background characters | MakeHuman through MPFB2 for Blender: bundled assets CC0, add-on code GPLv3. Some extra asset packs are CC-BY. One optional group (ADR 0004). |
| Body animations | Quaternius Universal Animation Library 1 and 2, free Standard versions, CC0. Chosen as the starting set (ADR 0004). |
| Motion capture for body animations | CMU Graphics Lab Motion Capture Database |
| Furniture and room pieces | Kenney, Poly Haven (CC0) |
| Textures and lighting references | Poly Haven, ambientCG (CC0) |

Free-to-download libraries whose terms forbid redistribution may be used only in local, uncommitted packs.

Not accepted, whatever licence label an upload carries: fan-made copies of characters from games, films and other owned properties, and characters made with tools whose terms forbid redistributing their output in raw form, such as Reallusion Character Creator, Daz 3D content and MetaHuman.

**Imported community assets**

The Skyrim modding community has a large inventory of skins, eyes and hair with physics. They come in through import tools, one per asset type, each a Docker tool that writes ordinary pack assets:

| Asset | Import |
| --- | --- |
| Eye textures | Remapped from the source iris layout to the group's (`./run eye_remap`) |
| Hair | NIF converted to glTF, fitted to a group's reference head, HDT-SMP or CBPC physics translated to spring-bone physics weights |
| Skin and face textures | Re-baked from the source body's UV layout onto a group's by projecting between the two meshes (`./run uv_transfer`). Colour and normals carry over; tint masks do not. |

Body meshes, skeletons and HKX animations are not imported. Each imported asset keeps its source, author and licence in `provenance.yaml`. That record decides where it goes: a committed pack of its own if the licence allows redistribution, otherwise `packs/local/`, which git ignores.

## Characters

An NPC's look is up to three parts and three textures, all from one group: a body, a head and headgear, plus a skin, a face and eyes, shaped by sliders and tinted by a skin palette. Each joint between parts is part of the group's contract, and the linter and a fuzz test check it. Body animation belongs to the group: its clips are converted onto the group's skeleton and play on every NPC in it (docs/formats/group_skeleton.md). The standard bone names let one source clip be converted onto every group.

**Body**

Mesh, skeleton and animations are authored together at true size and live in one folder. Height belongs to the group: every clothing size of one creature size has the same height. A height slider changes it only a little, because stretching bones looks wrong at larger ranges (planned). It sets the bones' offsets from their parents, so the skin, garments, head and eyes follow by skinning; clips move only the Hips, whose movement scales by the same factor. The breast bones move the same way with the breasts slider. The skeleton must match the group's reference body and carry the standard humanoid bone names.

The skeleton carries **physics weights**: for each bone in the group's physics template, a mass, a collision shape and joint limits. They come from the body, not from a global template, so a heavy-set body falls differently from a slight one.

**Head**

The head is the mesh that holds the face. Its expressions are the ARKit 52 shape keys, plus the `Jaw`, `LeftEye` and `RightEye` bones. Facial clips (blink, speech visemes, smile, frown, look-at) are platform-wide and animate only those, so every clip plays on every face. A character may add its own clip files to override one.

A head does not have to be a separate mesh. Shape keys work on any mesh, so a character imported as one piece keeps its face on its body mesh. A group splits heads from bodies only when it wants to swap them; then each head is its own mesh, joined at the group's neck seam.

Head and body animations are layered. The body skeleton drives the neck and head bones, so the head follows body motion. Facial clips drive only the facial shapes and the jaw and eye bones, so a talking or blinking head plays over any body animation.

**Eyes**

Eyes are separate meshes, because they turn. Each eyeball is attached to the `LeftEye` or `RightEye` bone of the humanoid profile. The group's eyeball mesh is the same for every head in the group, and an eye texture chosen in the NPC file covers both. Looking at something turns the eye bones with a look-at modifier, driven by behaviors and facial clips; the `eyeLook*` shapes move the lids along.

Eyebrows are painted into the face texture: no separate brow meshes. Separate eyelashes may be added later as a headgear-style layer if close-ups need them.

**Headgear**

Hair, hats and helmets share one asset type, headgear. The subfolder it sits in is its layer: `headgear/hair/` or `headgear/hats/`. An NPC wears at most one item per layer, so a hat can sit over hair. Whether a hat hides or compresses the hair under it is open question 11.

Headgear attaches at the head's hair socket. Hair and anything else that moves has bone chains with **physics weights**: per-chain or per-bone stiffness, drag, gravity and collision radius. These are stored as engine-neutral data and translated to the engine's spring-bone system at load time. In Godot that is `SpringBoneSimulator3D`, whose documentation warns that a scaled skeleton will likely not behave as expected. The no-scaling rule exists for that reason. A rigid helmet needs no chains.

**Sliders**

Sliders are morph targets with weights from 0 to 1, applied to the rest mesh before skinning. They change shape only. Bones, skin weights, sockets and physics weights never change. The sliders are the reference body's shape keys. A body supports a slider by having a shape key of that name, and the cook step measures each one's maximum displacement, so collision can account for it.

**Seam contract**

This applies only to groups that split heads from bodies, which is each group's choice. It is worth having only to put several faces on one body; a deer or a dragon is one piece, with no seam (docs/formats/neck_contract.md). Every body and head in such a group shares the group's neck seam ring. At the ring:

- Vertex count, position, normal, UV and skin weights are identical between head and body.
- Every slider morph has zero displacement on the ring and tapers outward from it.
- Facial expressions have zero displacement on the ring.

This turns geometric seam correctness into an exact check, not a judgement call. Texture continuity is covered under Rendering.

The groups meet this with a neck contract each (docs/formats/neck_contract.md): a few rings of points around the neck either side of the seam. Heads and bodies end in the contract's exact seam points, weighted fully to Neck and with its normals, and pass through its rings on their side, so the surface keeps its slope across the seam. Their UVs are their own, not shared.

**Skins and faces**

Skins (body textures), faces (face textures) and eye textures are separate from bodies and heads. Every skin fits the group's body UV layout, every face fits its head UV layout, and every eye texture fits the reference eyeball. A skin or face is a colour PNG with optional normal, roughness and occlusion maps, tinted by one RGB multiply from the skin palette. There are no tint masks. Any skin works on any body in the group, and any face on any head. A new freckled face or tattooed torso is added once and works on every part in the group.

**Collision**

Each body carries movement capsules for walking and the per-bone physics weights for ragdolls. Both are fixed per body and must enclose the mesh at the extremes of every supported slider. Movement capsules and hair collision volumes are collision shapes in `mesh.glb`, named by role: `hair_skull` on the head, and `hair_neck`, `hair_left_shoulder`, `hair_right_shoulder` and `hair_upper_back` on the body. Headgear refers to these roles, never to specific shapes.

**Compatibility checks**

| Rule | Checked by |
| --- | --- |
| Every part an NPC uses is in the same group, or in a group that extends it | Linter, and at load time |
| Body skeleton matches the group's reference body | Linter |
| Bones carry the standard humanoid names, with every required bone present | Linter |
| The face mesh has the ARKit 52 shape keys; a missing one is a warning | Linter |
| Body and head seam rings match the group's ring | Linter, then fuzz test over slider vectors |
| Every group body clip plays on every body in the group without foot sliding or penetration beyond tolerance | Animation tests |
| Every platform facial clip plays on every face, with no ring displacement in split groups | Expression test |
| Skins and faces fit the group's UV layouts | Linter |
| Headgear chains fit the skull volume, and every hair collision role is present across head and body | Linter, then hair motion test |
| An NPC wears at most one headgear item per layer | Linter |

## Rendering

All light comes from glTF lights inside `.glb` files: the interior's `mesh.glb` and the static objects placed in it. Nothing is baked, and the engine adds no ambient fill or sky. Real-time global illumination bounces that light around the room, and NPC skin textures are blended so the boundary between body and face texture is not visible.

**Room lighting**

- Interiors only. Fixed lights, such as a window's daylight, are glTF lights in the interior's `mesh.glb`. Lamps bring their own lights in their `mesh.glb`. All of them count toward a platform-wide light budget. A mesh whose extras say `cast_shadow: false` casts none: a lamp's own parts round its light (the candles and wheel of a chandelier), whose shadows would streak the walls.
- Every light is real-time and casts shadows unless its glTF extras turn shadows off. Moving a lamp, opening a door or carrying a lantern changes the lighting at once.
- Bounce light comes from the engine's real-time global illumination (in Godot, SDFGI), so a character standing in a dark corner is darker than one under a lamp. GI is a renderer setting, not a light source.
- Viewer walls are hidden from the camera but still take part in lighting and shadows. In Godot this is the shadows-only cast mode on those walls' meshes.
- The engine's real-time GI options are compared in the testbed by measuring mean luminance and the brightest and darkest regions per room. The choice is a milestone decision, not a design assumption.

**Static objects**

A static object is part of a room's furniture: a table, a crate, a chest, a door. It has no face and belongs to no group. `static/<category>/<name>/` holds one kind of object. The category, such as tables or chests, is free-form and doubles as a tag for behaviors ("go to the nearest table").

What is in the folder decides how the object behaves. Nothing is declared twice:

| Example | What the folder has | Physics |
| --- | --- | --- |
| a table | `mesh.glb`, `texture.png` | no mass in the mesh, so it never moves |
| a crate | the same, with mass on the root object | can be knocked over, pushed or picked up |
| a chest | bones with joints in the mesh, `animations/`, `states.yaml` | parts move by animation or joint |

Every object is lit the same way, by real-time lights, so whether it moves makes no difference to its lighting.

**Light sources** live in the object's `mesh.glb`, so a lamp brings its own light, and the light moves with the object. Every light counts toward the interior's light budget wherever the object is placed.

**Physics weights** sit in `mesh.glb` as Blender custom properties: mass, joint type, axis and limits, on the root object or on each bone. Collision shapes are `-colonly` child objects. A missing collision shape falls back to the mesh's convex hull.

**States** are the only YAML a static object can have. `states.yaml` lists each state and the actions that leave it. An action's name is also the name of its animation file and of its `marker_` empty in the mesh, where an NPC stands to perform it:

```yaml
initial: closed
closed:
  open: open      # plays animations/open.glb, ends in state open
open:
  close: closed
```

A table has no `states.yaml` and no animations.

**Colour.** The final look is the texture, lit by the real-time lights, multiplied by a tint:

```latex
C_{final} = C_{texture} \cdot L \cdot T_{tint}
```

The tint is set per placement in a room's `placements.yaml`, so the same table can sit under a warm lamp in one room and in cool daylight in another. Texture variants (`texture_worn.png`) share the mesh and its lighting, and a placement picks one.

**Seamless skin across skins and faces**

Because skins and faces are chosen independently, any skin must meet any face in the group without a visible line. Each of the three layers below can be measured:

1. **Neutral authoring and palette.** Every skin texture is normalised at cook time to the group's reference tone in Lab space, so all skins and faces agree before tinting. The NPC's skin palette then sets the final tone, applied in linear colour space. Freckles, scars and make-up survive normalisation because only the base tone statistics are matched.
2. **Seam-band data.** Each texture carries the colour, normal and roughness statistics of its seam band, a narrow strip next to the neck ring.
3. **Runtime seam blend.** A shader blends albedo, normal and roughness over a short band on each side of the seam, driven by a blend-mask vertex attribute that is 0 away from the ring and 1 at it. Normals are blended and renormalised.

Built so far, in `engine/adapter/NeckBlend.cs`: a simpler form of steps 1 and 3, done on a copy of the skin texture when an NPC is assembled, without a shader and without touching the mesh.

- **Tone.** The whole skin is multiplied by one colour, the ratio of the cheeks' colour to that of the body's neck, so body, arms and legs match the face. The cheeks are free of hair and beard, and a photo's neck is often in the chin's shade. The ratio is limited to 0.4 to 2.5.
- **Strip.** Every head and body has a strip in its texture for the skin next to the seam, laid out the same way (docs/formats/neck_contract.md, `neck_strip`). The head's strip is mirrored over the seam into the body's, and fades out over its 4 cm. At the seam both sides show the same texels, so there is no line. Hair at the nape fades out three times sooner.

Colour only: normals and roughness are not blended yet. A head or body without `neck_strip` is not blended, with a warning.

Acceptance is a number. The colour difference (CIEDE2000) between samples on opposite sides of the seam, under neutral light, must stay below a threshold. The proposed starting value is 2.0 and will be tuned in the testbed. The harness measures every skin against every face in the testbed, and new textures against reference ones, so the algorithm can be replaced freely.

**Shared assets**

NPCs and objects in a room share what is the same (`engine/adapter/AssetCache.cs`):

- **Textures** are found by a hash of the file's content, so the same picture in two groups, such as a garment's in each clothing size, is in memory once. A skin blended with a face is shared by the NPCs that have both.
- **Meshes** are shared by the NPCs and objects of one room, while it loads. Each body still has its own, without the skin its garments cover.
- **Animation clips** are one set for all NPCs whose groups have the same clip files and bones.

Nothing is kept for later: what no NPC or object uses any more leaves the memory. A file that changes has a new hash, so edits are picked up.

**Hair**

Hair uses alpha-tested or alpha-blended cards, lit by the same real-time lights as the NPC. A gradient mask at the hairline matches root colour to the scalp.

## Animation and physics

Body animations are converted once onto each group's skeleton and play on every NPC of the group, with runtime foot IK (ADR 0006). Facial animations are authored once against the ARKit 52 shapes and play on every face unchanged. Physics covers movement collision, ragdolls and hair, all on a fixed tick so runs can be replayed exactly.

**Animation lists**

Each group's body list is the files in its `animations/` folder, such as `core/groups/male_medium_humanoid_m/animations/`. It holds clips such as idle, walk, run, sit and fall. Every NPC in the group plays every clip, unless its body has an override clip of its own. The facial list is the files in `core/animations/face/`, for the whole platform. It holds clips such as blink, visemes for speech, and basic expressions. Every face plays every facial clip.

**Converting clips onto a group**

- Bone names follow Godot's `SkeletonProfileHumanoid`. A source animation on any humanoid rig, such as Quaternius's, is renamed through a bone map and converted with `./run animations` (docs/formats/group_skeleton.md).
- Bone directions, not raw rotations, are copied frame by frame. So a T-pose source plays correctly on an A-pose group.
- Hip translation scales by the ratio of hip heights between the group's skeleton and the clip's source skeleton.
- Every body and head in the group is fitted onto the group's skeleton, so the clip needs no further retargeting at runtime.
- Runtime foot IK plants feet when scaling alone is not enough.
- The harness measures foot sliding, ground penetration and self-penetration for every clip on every group. A failing clip gets a hand-authored override.

**Movement collision**

Each body's `mesh.glb` has its movement capsules, with its step height as a custom property. The testbed's collision scenarios define correct behavior: an NPC walking into a wall stops within tolerance of it, cannot pass a table, and climbs a stair only up to its declared step height. Jolt is the planned physics engine, and the Godot version that integrates it must be confirmed before milestone one.

**Ragdoll**

A ragdoll is built from the triplet's own physics weights: mass, collision shape and joint limits per bone. Core supplies the template of which bones take part. Nothing is scaled. Transition from animated to ragdoll is an explicit event. A ragdoll passes its test when it settles within a time limit, no bone ends below the floor, no value is NaN, and no joint exceeds its limit.

**Hair physics**

Spring-bone chains run after animation and before ragdoll takeover, using the headgear item's physics weights. They produce secondary motion that returns to the animated pose, and they collide with the role volumes declared by head and body. They do not enter the main physics world.

**Determinism**

- Fixed simulation tick, proposed at 60 Hz.
- One seeded random generator per run.
- A state hash is written every tick.
- The same binary on the same platform must reproduce the same hashes. Cross-platform identical results are not promised.

## Testing

The live viewer is for finding problems, and the headless harness is for keeping them fixed. The engine is tested against a tiny pack with exact geometry, content is tested against contracts, and every run writes text and images that a human or an LLM can read after one command.

**Four layers**

1. **Pack validation, no engine.** A linter checks that every ID resolves, textures exist, every NPC's parts are in one group, skeletons match the group's reference and carry the standard bone names, faces carry the ARKit 52 shapes, meshes are skinned only to their own skeleton, textures fit the group's UV layouts, scale is in metres, physics weights, collision shapes and sockets are present, and provenance is recorded.
2. **Contract tests on the testbed pack.** Headless runs of collision, ragdoll, seam, hair, facial and body animation scenarios on known geometry.
3. **Game tests.** Each game folder carries its own scenarios, run with the same harness against that game's packs.
4. **Live visual QA.** The viewer, described in The live QA loop.

**Testbed pack**

Plain mannequins at deliberately different sizes: short, medium, tall, plus one odd proportion such as long legs and a short torso. All in the human group. At least two heads, two headgear items (one hair, one hat), two skins, two faces, three static objects (a table that never moves, a crate that can fall, a chest with states), and one room with a wall, a door, a table and a staircase at known coordinates. Because the geometry is known, expected values are exact.

**Scenarios and fuzzing**

A scenario is a data file: game or pack set, room, seed, NPC definitions, scripted inputs, camera bookmarks, capture points and assertions. Slider space is continuous, so sampled tests supplement hand-written ones. The fuzz test draws thousands of random slider vectors plus the corners of the range for each body. It checks that the seam ring is untouched, skin weights are unchanged, the mesh stays inside the collision envelope, and hair volumes still enclose the head. A failing vector is saved as a permanent scenario.

To avoid testing every combination of body, head, hair and textures, each new part is tested against reference parts for the other slots. A full cross-product sweep runs on demand and reports only failures.

**What each run writes**

Every run writes one folder containing:

- `summary.json` with pass or fail per assertion and the key numbers.
- A state log in JSON lines: entity positions, bone transforms, contacts, quest flags and NPC actions per tick.
- Screenshots from named camera bookmarks at named ticks, plus one contact sheet that stitches them.
- Lighting statistics per room and seam colour differences per NPC.
- State hashes for determinism checks.

**The iteration loop**

A single command builds, runs a named scenario set headlessly, and prints the path of the result folder. The LLM reads the summary first, the state log when something fails, and the contact sheet only for visual questions. For visual checks during live work, it captures screenshots from the running viewer through the control interface. Computer use on the window is the fallback.

**LLM testing**

Model responses are recorded to files keyed by prompt and replayed in the normal suite. Live-model evaluations run separately against a rubric and never gate a commit.

## Behaviors and scripting

NPCs act through behaviors: high-level, story-like actions such as "go to marker tavern_door" or "sit at the nearest free chair". An LLM, a quest or a scenario chooses among behaviors. None of them steer bones, set velocities or call the engine directly.

**Three levels**

| Level | Examples | Written by | Called by |
| --- | --- | --- | --- |
| Primitives | navigate to point, turn to face, play body clip, play facial clip, reach with IK, attach item to hand | Engine adapter, in code | Behaviors only |
| Behaviors | go\_to(marker), sit\_on(seat), stand\_up, pick\_up(item), put\_down(item, marker), give(item, to), use(object), say(text, to), look\_at(target), emote(expression), follow(entity), wait(seconds), wait\_until(condition) | Scripts in packs | LLM through MCP, quests, routines, scenarios |
| Routines | open the tavern: walk to the door, unlock it, go behind the counter, greet the first customer | Scripts in game packs | The same as behaviors |

**Markers**

Markers are `marker_<name>` empties in a room's `mesh.glb`: a point with a facing. A static object's markers, such as `marker_open` on a chest, become room markers wherever it is placed. A static object's category (tables, chests) also works as a tag. A behavior refers to a place by marker name or by tag query, such as "nearest free seat", and never by coordinates. A story written for one room then works in any room that has the same markers.

**What a behavior declares**

- Its name and typed parameters: marker, entity, item, text or duration.
- Preconditions: item within reach, seat free, hands not full.
- A script body that calls primitives and other behaviors.
- Outcomes: success, or failure with a reason from a fixed core list (unreachable, occupied, not visible, interrupted, timed out).
- Whether it can be interrupted, and what it does when cancelled, such as standing up before leaving a seat.

The behavior catalogue is the NPC's vocabulary. The MCP service generates its tools from it, so adding a behavior to a pack adds a tool without changing the service.

**The scripting language**

Behaviors, routines and quests are all written in one sandboxed scripting language, run by the core behavior runtime. It must be:

- **Embeddable and sandboxed.** No file, network or engine access beyond the primitives it is given.
- **Deterministic.** It runs on the simulation tick and uses the run's seeded random generator.
- **Able to suspend.** A go\_to takes many ticks, so a script must pause and resume across ticks without blocking the simulation.
- **Readable as a story.** A routine should read like stage directions.
- **Hot-reloadable** in the viewer like any other pack data.

The candidates are:

- Lua: small, built to embed, and its coroutines fit actions that span many ticks. Bindings exist for C#, Rust and Godot.
- A small purpose-built language parsed by core.
- Data-only step lists in YAML with conditions.

The choice is open question 4. An illustrative routine in a Lua-like form:

```lua
-- example_game_main:behavior/open_tavern
routine("open_tavern", {}, function(npc)
  npc:go_to(marker("front_door"))
  npc:use(object("front_door"), "unlock")
  npc:go_to(nearest({ tag = "behind_counter" }))
  npc:wait_until(function() return npc:sees({ tag = "customer" }) end)
  npc:say("Welcome in.", { to = nearest({ tag = "customer" }) })
end)
```

**Where behaviors live**

Core defines the primitive names and the failure reasons in `core/platform/`, and provides the common catalogue listed above in `core/behaviors/`. Games and mods add their own behaviors and routines, and may replace core ones.

**Testing behaviors**

Every behavior has testbed scenarios for its success case and for each failure reason it can return. Scenarios call behaviors directly, so a story can be tested headless with no LLM involved. In the viewer, a behavior can be triggered from a picker on a selected NPC.

## NPC MCP server

In the final phase, each NPC's behaviors are exposed as MCP tools by a separate service. The game stays authoritative, and an LLM only proposes actions.

**Shape**

The service is its own process. It speaks MCP to the LLM client and talks to the game through the same local control interface the test harness uses. Nothing in the service can change packs, files or engine settings.

**Tool surface**

The service generates one tool per behavior in the loaded game's catalogue, with the behavior's typed parameters as the tool schema. Two read-only tools are always present:

| Tool | Purpose |
| --- | --- |
| `npc.perceive` | What this NPC currently sees and hears: nearby entities, objects, markers in view, quest state |
| `npc.get_state` | Position, current behavior, queued behaviors, carried items, declared stats |
| `npc.<behavior>` | One per behavior, for example `npc.go_to`, `npc.sit_on`, `npc.say` |

Resources cover the NPC's profile, the room's marker list and the behavior catalogue with descriptions. A behavior becomes a tool only when its scenarios pass.

**Action schema**

Every tool call is a strict, typed action. The game checks preconditions (reachable, in range, not already busy) and either accepts it or returns a reason. A rejected action changes nothing, and the reason is returned to the model so it can try again.

**Timing**

Model latency is long compared with a simulation tick. Accepted actions go into a per-NPC queue with IDs. An NPC finishes or idles on its current action while the next one is being decided, and an action can be cancelled by ID.

**Limits**

Per-NPC rate limits and call budgets, a cap on text length, and no tool that mutates the world beyond what the NPC could physically do.

**Testing**

A fake client replays recorded model responses so the normal suite stays deterministic. Schema conformance tests send valid and invalid actions to every tool. Live-model runs are scored separately against a rubric.

**Quests**

Quests are written in the same scripting language as behaviors and run in the same runtime, which is a pure library in core with its own tests. Quest content belongs to each game's packs. Quest state is exposed as events and data that `npc.perceive` can read.

## Milestones, risks and open questions

Work proceeds in eight milestones, each with an exit criterion the harness can check. The live viewer arrives early, because it is how most work gets checked, and the LLM service comes last.

**Milestones**

1. **M0 Harness skeleton.** Simulation core, fixed tick, state dump, pack and game loaders, scenario runner, linter shell, the one-command iteration script. Exit: a scripted scenario runs headless and writes a result folder.
2. **M1 Live testbed room and collision.** Viewer window with fourth-wall room, free camera and bookmarks, file watcher and hot reload, three mannequins, capsule collision, debug overlays. Exit: all collision scenarios pass, and editing a pack file updates the running room.
3. **M2 Animation.** Group body animation lists, conversion onto group skeletons, foot IK. Exit: foot sliding and penetration below thresholds on every mannequin.
4. **M3 Assembly.** Heads with ARKit shapes and facial animations, headgear layers, sliders, seam contract, skins and faces, skin blending. Exit: seam fuzz passes, every skin and face pair is below the seam colour threshold, and facial clips play over body clips.
5. **M4 Hair and ragdoll.** Spring-bone hair with physics weights and textures, ragdolls from per-bone physics weights. Exit: hair motion and ragdoll tests pass on every pair in the reference set.
6. **M5 Static objects and lighting.** Static objects, variants, tint, objects with states, real-time GI comparison, light budget. Exit: lighting statistics are stable between runs and every variant renders.
7. **M6 Behaviors, quests and first game.** Scripting runtime, primitives, markers, the core behavior catalogue, quests, and a first game folder using core and its own packs, plus a sample mod. Exit: every core behavior passes its scenarios, the sample mod adds a body to the human group with no core change, and a scripted routine and quest complete headless in that game.
8. **M7 NPC MCP server.** Tools generated from the behavior catalogue, action queue, record and replay. Exit: schema tests pass and a recorded session replays identically.

A lighting spike may move earlier if the GI choice affects how the testbed room is built. An asset-sourcing spike runs alongside M0 and M1 to check which open-licence bodies, heads and animations fit the core contracts.

**Risks**

| Risk | Mitigation |
| --- | --- |
| Engine features differ by version (physics integration, spring bones) | Pin one engine version and confirm each feature in M0 |
| Hot reload is unreliable for some asset types | Fall back to the restart-and-restore path, which keeps camera and scene |
| No open-licence assets fit the skeleton or seam contracts | Sourcing spike in M0 and M1; adapt the best candidate with a cook-time conversion, or build our own |
| Retargeting looks poor across very different proportions | Measure in M2, allow per-body override clips |
| A good source character has no ARKit shapes | Author them once per character by posing its facial rig; an import tool can help |
| Seam artefacts appear under extreme slider values or texture pairs | Pin the ring, fuzz the slider space, measure every texture pair |
| Facial animation conflicts with body animation at the neck | Body owns neck and head bones; face clips touch only facial shapes and the jaw and eye bones |
| Hair behaves badly on some bodies | Role-based collision volumes, motion tests per pair |
| Games and mods fork core assets | Mods replace core IDs through their manifest instead of editing core |
| A mod breaks a group's compatibility | Group contracts are final; the linter checks every part a mod adds against the group |
| Cooked format choice is wrong | Decide by a small spike in M0, keep the cook step swappable |
| Light intensities differ between packs because of Blender's light-unit export setting | Pin one set of glTF export settings and have the linter check light units |
| Real-time GI quality or cost disappoints | Compare GI options numerically in the testbed, and keep the light budget small |
| Scope is large | Each milestone has an exit check, and the testbed comes first |
| LLM output is nondeterministic | Record and replay, with live evals kept apart |
| Behaviors are too coarse or too fine for an LLM to use well | Start with the core catalogue, measure in recorded sessions, add routines where the LLM chains the same steps repeatedly |
| Scripts break determinism or hang the tick | Sandboxed runtime, per-tick instruction budget, seeded random generator only |

**Open questions**

1. ~~What does a static object's single RGB represent?~~ Resolved: a tint set per placement in the room, standing for the light that reaches it.
2. ~~How many neck seam classes should core define?~~ Replaced by groups: one neck ring per group. Very different necks, such as children's, go in a separate group.
3. ~~Which language is the simulation core written in?~~ Decided 2026-11-28: C# for core and the engine adapter, using Godot's .NET build. Python for offline tools. Lua is the leading candidate for behavior scripts (question 4).
4. Which scripting language do behaviors, routines and quests use: Lua, a purpose-built language, or YAML step lists?
5. Which cooked format? Proposed: glTF binary with physics and points in glTF extras and named empties, PNG textures, and YAML only where files can't express a fact.
6. ~~Are body animations retargeted by default with per-triplet overrides, or authored separately for each triplet?~~ Resolved (ADR 0005, revised by ADR 0006): converted once onto each group's skeleton through the humanoid profile, with per-body overrides.
7. What are the target hardware and the frame budget for the testbed room?
8. Which engine and exact version? Pinned to Godot 4.7.2 (.NET) for now in versions.yaml (ADR 0001). Revisit when 4.8 is stable.
9. ~~Are facial expressions driven by bones, blend shapes, or both?~~ Resolved (ADR 0005): the ARKit 52 blend shapes, plus the jaw and eye bones.
10. ~~How many UV layouts should core define?~~ Replaced by groups: one body and one head UV layout per group.
11. Does a hat hide the hair under it, swap it for a flattened variant, or compress it with a morph?
