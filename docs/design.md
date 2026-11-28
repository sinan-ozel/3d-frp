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
  - a hair set: mesh, hair skeleton with physics weights, and texture
  - a body texture and a face texture chosen from separate collections, blended seamlessly
- Static objects with baked lighting, texture variants and a light tint.
- Several games on one platform. A shared set of assets is available to every game, and each game brings its own packs.
- Open-licence assets where possible. Assets we build ourselves only where nothing suitable exists.
- LLM-native development: a human or an LLM can make a change, run one command, and read the result as text and images.
- NPC behavior built from high-level, story-like actions written in a scripting language, such as "go to marker tavern_door" or "sit at the nearest free chair".
- Those actions exposed to an LLM as an MCP server, built last.

**Non-goals**

- Open worlds, outdoor terrain, multiplayer.
- A height or skeleton-scale slider. Height belongs to the body triplet.
- Runtime dependence on any third-party asset format. NIF, glTF and FBX are import formats only.

**Guiding principles**

1. **Packs, not paths.** Assets are referenced by ID and resolved through pack manifests.
2. **Contracts in core, variety in packs.** Core defines what a skeleton, seam, texture or slider must satisfy. Packs supply the variety.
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
| Head | A head mesh with its own face rig and facial animations. It attaches to a body at the neck seam. |
| Hair set | Hair mesh, hair skeleton with physics weights, and hair texture, attached to a head |
| Body texture | A skin texture set for bodies, from the body texture collection |
| Face texture | A skin texture set for heads, from the face texture collection |
| Slider | A morph weight from 0 to 1 that changes mesh shape only, never bones |
| NPC | A body plus a head plus a hair set, with slider values, a body texture, a face texture and a skin palette |
| Static object | One mesh, one baked lighting set, several texture variants and one light tint |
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
 source assets ──► cook + lint ──► packs (core, shared, testbed, game packs)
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

- One room, viewed from outside through a fourth wall. Each room declares its viewer walls. A wall between the camera and the room centre is hidden from the camera only: it still casts shadows, bounces baked light and blocks physics, so what you see is lit as if the room were closed.
- A free camera: orbit around a target, pan, zoom, and fly mode for getting close. Named camera bookmarks are saved per room, so humans and the harness can return to the same view.
- Pause, single-step, slow motion and a tick counter.
- Toggleable overlays: collision shapes, skeleton, per-bone physics shapes, contacts, seam gap heatmap, hair collision volumes, light volumes.
- Pickers for body, head, hair, body texture, face texture and skin palette, plus the sliders.

**What updates, and how**

| Change | What happens | Target (proposed) |
| --- | --- | --- |
| Pack data file (TOML) | Affected assets reload by ID in place. Simulation keeps running. | Under 1 s |
| Source asset saved (Blender export, texture) | The watcher re-cooks that asset, lints it, then hot-reloads its ID. A lint failure appears as an on-screen message and the old asset stays. | Under 3 s |
| Shader | Recompiled and swapped in place. | Under 2 s |
| Script or code | The app restarts and restores game, room, NPCs, slider values, camera and tick from a session file. | Under 10 s |

**From a visual find to a test**

A **save as test** key writes a scenario file from the current parts, textures, slider values, camera and tick. Something spotted by eye becomes a permanent headless check, and the scenario opens in the viewer again with one click.

**The LLM side of the loop**

An LLM uses the same running app through the control interface. It makes a change, waits for the reload event, captures a screenshot from a named camera bookmark, and reads the state log. A human can watch the same window while this happens.

## Content model

All content lives in packs, and the engine loads only the cooked form of each asset, never an authoring file.

**Pack kinds**

- **core**: contracts only. Skeleton schema, face rig schema, seam classes, UV layouts, slider names, socket names, the body and facial animation lists, physics materials and presets, skin palettes. It also holds the reference triplet that core animations are authored against.
- **shared**: the asset library available to every game. Bodies, heads, hair, body textures, face textures and common static objects.
- **testbed**: the smallest pack that exercises every contract. Plain mannequins, one room, a few static objects.
- **game packs**: belong to one game and live in that game's folder. Each declares a dependency on core and, usually, on shared.

Core and shared are separate so that a contract change and a new hairstyle are versioned separately. Contract changes are rare and break things; new shared assets are frequent and do not.

**Games**

A game is a folder with a `game.toml` that names the packs it loads, their versions and its starting room. Packs load in this order: core, then shared, then the game's own packs. A game pack may add new IDs and may override shared IDs. It may never override a core contract. A game can later move to its own repository, because it refers to platform packs only by ID and version.

```toml
# games/example_game/game.toml
id = "example_game"
version = "0.1.0"
platform = "0.1"
packs = ["core@0.1", "shared@0.1", "example_game_main@0.1"]
start_room = "example_game_main:room/tavern"
```

**Asset types**

| Type | Made of | Contract it must meet |
| --- | --- | --- |
| body | mesh, skeleton, body animations, physics weights, movement capsules, morph targets, sockets, hair collision volumes | Skeleton matches the core schema. Mesh is skinned only to that skeleton. Morphs never move the seam ring. Declares its seam class and UV layout. |
| head | mesh, face rig, facial animations, optional morph targets, skull collision volume | Neck ring matches the body's seam class. Face rig matches the core face rig schema. Declares its UV layout. |
| hair | mesh, hair skeleton chains, hair physics weights, hair texture | Chains hang from the head's hair socket. Unscaled bones. |
| body_texture | albedo, normal, roughness and occlusion maps, seam blend data | Declares the body UV layout it fits. Authored in the neutral skin range. |
| face_texture | albedo, normal, roughness and occlusion maps, seam blend data | Declares the head UV layout it fits. Authored in the neutral skin range. |
| static | one mesh, one baked lighting set, texture variants, one light tint, collision shape, optional interaction points | See Rendering. |
| room | shell geometry, collision, lights, reflection probes, baked lighting, placements, markers, viewer walls, camera bookmarks | Closed volume with a declared light budget. Marker names are unique within the room. |
| behavior | a manifest (name, typed parameters, preconditions, outcomes) and a script | Calls only core primitives and other behaviors. Failure reasons come from core's list. |
| npc | body, head, hair, body texture and face texture IDs, slider values, skin palette | Every referenced ID resolves and every pair is compatible. |

**IDs and resolution**

Every asset has an ID of the form `pack:type/name`, for example `testbed:body/mannequin_tall` or `shared:face_texture/freckled_a`. Packs load in the order the game lists them. A later pack may override an earlier ID unless the earlier pack marks it final. All core IDs are final. Nothing outside a manifest refers to a file path.

**Authoring to cooked**

Source files (Blender, NIF, glTF, FBX) live outside the packs. A cook step converts each into the cooked form, runs the linter, and writes the result into the pack. The proposed cooked form is glTF binary plus a TOML sidecar for each asset, with textures as KTX2. This choice is open; see Risks and open questions.

**Where assets come from**

Open-licence assets come first, and we build our own only to fill gaps. Every asset records its source, author, licence and any changes we made in a `provenance.toml` next to it. These candidates need checking for licence terms and contract fit:

| Need | Candidate sources (unverified) |
| --- | --- |
| Human bodies and heads | MakeHuman / MPFB for Blender, whose exported models are reported to be CC0 |
| Stylised characters and animations | Quaternius and similar CC0 libraries |
| Motion capture for body animations | CMU Graphics Lab Motion Capture Database |
| Props and room pieces | Kenney, Poly Haven (CC0) |
| Textures and lighting references | Poly Haven, ambientCG (CC0) |

Free-to-download libraries whose terms forbid redistribution may be used only in local, uncommitted packs, never in shared or game packs.

**Example manifests**

```toml
# packs/testbed/manifest.toml
id = "testbed"
version = "0.1.0"
depends = ["core@0.1"]
provides = ["body", "head", "hair", "body_texture", "face_texture", "static", "room", "npc"]
```

```toml
# packs/testbed/bodies/mannequin_tall/body.toml
id = "testbed:body/mannequin_tall"
mesh = "mesh.glb"
skeleton = "skeleton.glb"
animations = "animations/"         # override clips only; the rest are retargeted from core
physics = "physics.toml"           # per-bone mass, shape, joint limits
collision = "collision.toml"       # movement capsules, step height
hair_volumes = "hair_volumes.toml" # neck, shoulders, upper back
seam_class = "M"
uv_layout = "core:uv/body_v1"

[morphs]                           # name = maximum displacement in metres
weight = 0.04
muscle = 0.03
shoulder_width = 0.025
```

```toml
# packs/testbed/heads/round_a/head.toml
id = "testbed:head/round_a"
mesh = "mesh.glb"
face_rig = "face_rig.glb"          # jaw, eye and eyelid bones, expression blend shapes
animations = "animations/"         # clips named per core's facial animation list
hair_volumes = "hair_volumes.toml" # skull
seam_class = "M"
uv_layout = "core:uv/head_v1"
```

```toml
# packs/testbed/hair/short_a/hair.toml
id = "testbed:hair/short_a"
mesh = "mesh.glb"
skeleton = "hair_skeleton.glb"
physics = "physics.toml"           # per-chain or per-bone stiffness, drag, gravity, radius
textures = "textures/"
```

```toml
# packs/testbed/npcs/guard_01.toml
id = "testbed:npc/guard_01"
body = "testbed:body/mannequin_tall"
head = "testbed:head/round_a"
hair = "testbed:hair/short_a"
body_texture = "testbed:body_texture/plain_a"
face_texture = "testbed:face_texture/plain_a"
skin_palette = "core:skin/tone_04"
sliders = { weight = 0.3, muscle = 0.7, shoulder_width = 0.5 }
```

## Characters

An NPC's look is three parts and two textures taken together: a body triplet, a head and a hair set, plus a body texture and a face texture, shaped by sliders and tinted by a skin palette. Each joint between parts is a contract that the linter and a fuzz test check.

**Body triplet**

Mesh, skeleton and animation list are authored together at true size and live in one directory. Height and proportions belong to the triplet, so there is no height slider and no bone scaling anywhere. The skeleton must match core's skeleton schema: required bone names, hierarchy, axis conventions, sockets (head, hands, feet, hair attachment), metre units and a symmetric rest pose. Proportions may differ freely within that structure.

The skeleton carries **physics weights**: for each physics-relevant bone, a mass, a collision shape and joint limits. They come from the triplet, not from a global template, so a heavy-set body falls differently from a slight one. Core supplies a template of which bones have physics shapes and sensible default limits; each body fills in its own values.

**Head**

A head is a separate mesh with its own **face rig** and **facial animations**. The face rig follows a core schema: jaw, eye and eyelid bones, plus a named set of expression blend shapes. Core defines a facial animation list (for example blink, talk visemes, smile, frown, look-at). Every head's clips cover every name.

Head and body animations are layered. The body skeleton drives the neck and head bones, so the head follows body motion. Facial clips drive only the face rig, so a talking or blinking head plays over any body animation. Whether expressions are bones, blend shapes or both is open question 9.

**Hair**

A hair set is a mesh skinned to its own bone chains, with its own textures, attached at the head's hair socket. Its **physics weights** are per-chain or per-bone stiffness, drag, gravity and collision radius, stored as engine-neutral data and translated to the engine's spring-bone system at load time. In Godot that is `SpringBoneSimulator3D`, whose documentation warns that a scaled skeleton will likely not behave as expected. The no-scaling rule exists for that reason.

**Sliders**

Sliders are morph targets with weights from 0 to 1, applied to the rest mesh before skinning. They change shape only. Bones, skin weights, sockets and physics weights never change. Each body declares which sliders it supports and each one's maximum displacement, so collision can account for it.

**Seam contract**

Core defines a small set of neck seam classes (the count is an open question; the plan assumes S, M and L). Every body and head declares one class. A head fits any body of the same class. At the seam ring:

- Vertex count, position, normal, UV and skin weights are identical between head and body.
- Every slider morph has zero displacement on the ring and tapers outward from it.
- Facial expressions have zero displacement on the ring.

This turns geometric seam correctness into an exact check, not a judgement call. Texture continuity is covered under Rendering.

**Texture collections**

Body textures and face textures are separate collections, not parts of a body or head. Core defines UV layouts. Every body and head declares one, and every texture declares the layout it fits. Any body texture works on any body with the same UV layout, and any face texture on any head with the same layout. A new freckled face or tattooed torso is added once and works on every compatible part.

**Collision**

Each body carries movement capsules for walking and the per-bone physics weights for ragdolls. Both are fixed per triplet and must enclose the mesh at the extremes of every supported slider. Hair collision volumes are declared by role: the head declares the skull, and the body declares the neck, left shoulder, right shoulder and upper back. Hair refers to these roles, never to specific shapes, so any hair works on any head and body.

**Compatibility checks**

| Joint | Rule | Checked by |
| --- | --- | --- |
| Body and head | Same seam class, matching ring | Linter, then fuzz test over slider vectors |
| Body and animation list | Clips cover every name in core's body animation list | Linter, then animation tests |
| Head and facial animations | Face rig matches core schema, clips cover every facial name, no ring displacement | Linter, then expression test |
| Head and hair | Hair socket present, chains fit the skull volume | Linter, then hair motion test |
| Hair and body | Hair collision roles all present across head and body | Linter |
| Body and body texture | Same UV layout | Linter |
| Head and face texture | Same UV layout | Linter |
| NPC definition | Every ID resolves, every pair above passes | Load time, and the pack linter |

## Rendering

Rooms use baked lighting plus a few dynamic lights, static objects carry their own baked lighting, and NPC skin textures are blended so the boundary between body and face texture is not visible.

**Room lighting**

- Interiors only. Each room declares a light budget and a set of reflection probes.
- Static geometry uses baked global illumination (lightmaps). Dynamic lights are limited to what the room declares.
- NPCs sample the baked data through light probes, so a character standing in a dark corner is darker than one under a window.
- Viewer walls are hidden from the camera but still take part in lighting and shadows. In Godot this is the shadows-only cast mode on those walls' meshes.
- The engine's baking options (lightmaps, voxel GI, signed-distance GI) are compared in the testbed by measuring mean luminance and the brightest and darkest regions per room. The choice is a milestone decision, not a design assumption.

**Static objects**

A static object is one mesh, one baked lighting set, several texture variants and one RGB light tint. The final look is the chosen texture, lit by the object's baked lighting, multiplied by the tint:

```latex
C_{final} = C_{texture} \cdot L_{baked} \cdot T_{tint}
```

This is a reading of the requirement and is listed under open questions. Variants share the mesh and the lighting, so adding a variant costs only textures.

**Seamless skin across body and face textures**

Because body and face textures are chosen independently, any body texture must meet any face texture without a visible line. Each of the three layers below can be measured:

1. **Neutral authoring and palette.** Every skin texture is normalised at cook time to the core reference tone in Lab space, so all body and face textures agree before tinting. The NPC's skin palette then sets the final tone, applied in linear colour space. Freckles, scars and make-up survive normalisation because only the base tone statistics are matched.
2. **Seam-band data.** Each texture carries the colour, normal and roughness statistics of its seam band, a narrow strip next to the neck ring.
3. **Runtime seam blend.** A shader blends albedo, normal and roughness over a short band on each side of the seam, driven by a blend-mask vertex attribute that is 0 away from the ring and 1 at it. Normals are blended and renormalised.

Acceptance is a number. The colour difference (CIEDE2000) between samples on opposite sides of the seam, under neutral light, must stay below a threshold. The proposed starting value is 2.0 and will be tuned in the testbed. The harness measures every body texture against every face texture in the testbed, and new textures against reference ones, so the algorithm can be replaced freely.

**Hair**

Hair uses alpha-tested or alpha-blended cards with the same lighting probes as the NPC. A gradient mask at the hairline matches root colour to the scalp.

## Animation and physics

Body animations are authored once against a reference triplet and retargeted to every other triplet at cook time, with runtime foot IK. Facial animations are authored against the core face rig. Physics covers movement collision, ragdolls and hair, all on a fixed tick so runs can be replayed exactly.

**Animation lists**

Core defines two named lists. The body list holds clips such as idle, walk, run, turn, sit and fall. The facial list holds clips such as blink, visemes for speech, and basic expressions. Every body covers every body name, and every head covers every facial name. Each body entry is either retargeted from the reference clip or a per-triplet override authored by hand.

**Retargeting**

- Local rotations copy across by bone name, which the shared skeleton schema guarantees.
- Translations (root motion, hip height) scale by the ratio of leg lengths between the triplet and the reference.
- Runtime foot IK plants feet when scaling alone is not enough.
- The harness measures foot sliding, ground penetration and self-penetration for every clip on every triplet. A failing pair gets a hand-authored override.
- Godot ships a bone-mapping retargeting system. How well it handles differing proportions is unverified and is a milestone-two investigation.

**Movement collision**

Each triplet declares a capsule set and a step height. The testbed's collision scenarios define correct behavior: an NPC walking into a wall stops within tolerance of it, cannot pass a table, and climbs a stair only up to its declared step height. Jolt is the planned physics engine, and the Godot version that integrates it must be confirmed before milestone one.

**Ragdoll**

A ragdoll is built from the triplet's own physics weights: mass, collision shape and joint limits per bone. Core supplies the template of which bones take part. Nothing is scaled. Transition from animated to ragdoll is an explicit event. A ragdoll passes its test when it settles within a time limit, no bone ends below the floor, no value is NaN, and no joint exceeds its limit.

**Hair physics**

Spring-bone chains run after animation and before ragdoll takeover, using the hair set's physics weights. They produce secondary motion that returns to the animated pose, and they collide with the role volumes declared by head and body. They do not enter the main physics world.

**Determinism**

- Fixed simulation tick, proposed at 60 Hz.
- One seeded random generator per run.
- A state hash is written every tick.
- The same binary on the same platform must reproduce the same hashes. Cross-platform identical results are not promised.

## Testing

The live viewer is for finding problems, and the headless harness is for keeping them fixed. The engine is tested against a tiny pack with exact geometry, content is tested against contracts, and every run writes text and images that a human or an LLM can read after one command.

**Four layers**

1. **Pack validation, no engine.** A linter checks that every ID resolves, textures exist, skeletons and face rigs match the core schemas, meshes are skinned only to their own skeleton, UV layouts match, scale is in metres, physics weights, collision shapes and sockets are present, and provenance is recorded.
2. **Contract tests on the testbed pack.** Headless runs of collision, ragdoll, seam, hair, facial and body animation scenarios on known geometry.
3. **Game tests.** Each game folder carries its own scenarios, run with the same harness against that game's packs.
4. **Live visual QA.** The viewer, described in The live QA loop.

**Testbed pack**

Plain mannequins at deliberately different sizes: short, medium, tall, plus one odd proportion such as long legs and a short torso. At least two heads, two hair sets, two body textures, two face textures, a few static objects, and one room with a wall, a door, a table and a staircase at known coordinates. Because the geometry is known, expected values are exact.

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

Rooms declare named markers: a point with a facing, plus tags such as seat, door, counter or spawn. A static object's interaction points (pick up, use, sit) become markers automatically wherever the object is placed. A behavior refers to a place by marker name or by tag query, such as "nearest free seat", and never by coordinates. A story written for one room then works in any room that has the same markers.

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
- Data-only step lists in TOML with conditions.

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

Core defines the primitive names and the failure reasons. Shared provides the common catalogue listed above. Games add their own behaviors and routines, and may override shared ones.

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
3. **M2 Animation.** Core body animation list, retargeting, foot IK. Exit: foot sliding and penetration below thresholds on every mannequin.
4. **M3 Assembly.** Heads with face rigs and facial animations, sliders, seam contract, body and face texture collections, skin blending. Exit: seam fuzz passes, every body texture and face texture pair is below the seam colour threshold, and facial clips play over body clips.
5. **M4 Hair and ragdoll.** Spring-bone hair with physics weights and textures, ragdolls from per-bone physics weights. Exit: hair motion and ragdoll tests pass on every pair in the reference set.
6. **M5 Static objects and lighting.** Object model, variants, tint, baked-lighting comparison, room lighting decision. Exit: lighting statistics are stable between runs and every variant renders.
7. **M6 Behaviors, quests and first game.** Scripting runtime, primitives, markers, the shared behavior catalogue, quests, and a first game folder using shared and its own packs. Exit: every shared behavior passes its scenarios, and a scripted routine and quest complete headless in that game.
8. **M7 NPC MCP server.** Tools generated from the behavior catalogue, action queue, record and replay. Exit: schema tests pass and a recorded session replays identically.

A lighting spike may move earlier if the baking choice affects how the testbed room is built. An asset-sourcing spike runs alongside M0 and M1 to check which open-licence bodies, heads and animations fit the core contracts.

**Risks**

| Risk | Mitigation |
| --- | --- |
| Engine features differ by version (physics integration, spring bones) | Pin one engine version and confirm each feature in M0 |
| Hot reload is unreliable for some asset types | Fall back to the restart-and-restore path, which keeps camera and scene |
| No open-licence assets fit the skeleton or seam contracts | Sourcing spike in M0 and M1; adapt the best candidate with a cook-time conversion, or build our own |
| Retargeting looks poor across very different proportions | Measure in M2, allow per-triplet override clips |
| Seam artefacts appear under extreme slider values or texture pairs | Pin the ring, fuzz the slider space, measure every texture pair |
| Facial animation conflicts with body animation at the neck | Body owns neck and head bones; face clips touch only the face rig |
| Hair behaves badly on some bodies | Role-based collision volumes, motion tests per pair |
| Games fork the shared assets | Games override shared IDs in their own packs instead of editing shared |
| Cooked format choice is wrong | Decide by a small spike in M0, keep the cook step swappable |
| Lighting bake time or quality disappoints | Compare options numerically in the testbed before committing |
| Scope is large | Each milestone has an exit check, and the testbed comes first |
| LLM output is nondeterministic | Record and replay, with live evals kept apart |
| Behaviors are too coarse or too fine for an LLM to use well | Start with the shared catalogue, measure in recorded sessions, add routines where the LLM chains the same steps repeatedly |
| Scripts break determinism or hang the tick | Sandboxed runtime, per-tick instruction budget, seeded random generator only |

**Open questions**

1. What does the static object's single RGB represent: a per-object tint, or the colour of the light that reaches it?
2. How many neck seam classes should core define?
3. ~~Which language is the simulation core written in?~~ Decided 2026-11-28: C# for core and the engine adapter, using Godot's .NET build. Python for offline tools. Lua is the leading candidate for behavior scripts (question 4).
4. Which scripting language do behaviors, routines and quests use: Lua, a purpose-built language, or TOML step lists?
5. Which cooked format: glTF binary plus TOML sidecars, or something else?
6. Are body animations retargeted by default with per-triplet overrides, or authored separately for each triplet?
7. What are the target hardware and the frame budget for the testbed room?
8. Which engine and exact version? Pinned to Godot 4.7.2 (.NET) for now in versions.toml (ADR 0001). Revisit when 4.8 is stable.
9. Are facial expressions driven by bones, blend shapes, or both?
10. How many UV layouts should core define for bodies and heads? One of each keeps every texture compatible with every part.
