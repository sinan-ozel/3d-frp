# NPC World: Requirements Document

Nov 28, 2026 · @Sinan

## Purpose, scope and conventions

This document lists what NPC World must do. Each requirement has an ID, a priority, a milestone and a way to verify it, so a missing check is visible at a glance. The companion Design Document explains how each requirement is met.

**Scope.** A pack-driven 3D platform for several games set in lit interior rooms. It covers:

- a live viewer that updates as things change
- modular NPCs: a body triplet, a head with its own animations, a hair set, body and face texture collections, and sliders
- static objects, physics and a test harness
- story-like NPC behaviors written in a scripting language
- in the final phase, an MCP service that offers those behaviors to an LLM

**ID prefixes**

| Prefix | Area |
| --- | --- |
| PK | Content packs and games |
| CH | Characters |
| AN | Animation |
| PH | Physics |
| RN | Rendering |
| ST | Static objects |
| BH | Behaviors and scripting |
| QS | Quest layer |
| TH | Test harness and viewer |
| NP | NPC MCP service |
| NF | Non-functional |

**Priority.** MUST means the project fails without it. SHOULD means expected unless there is a recorded reason. MAY means optional.

**Milestone.** M0 to M7, as defined in the Design Document: M0 harness skeleton, M1 live testbed room and collision, M2 animation, M3 assembly, M4 hair and ragdoll, M5 static objects and lighting, M6 behaviors, quests and first game, M7 NPC MCP server.

**Verified by.**

- Lint: the pack linter, run with no engine.
- Test: an automated scenario or unit test.
- Fuzz: a randomised sweep.
- Visual: a rendered image or overlay checked by a human or an LLM.
- Review: a human read of a document or decision.

**Thresholds marked (proposed)** are starting values to be tuned in the testbed, not commitments.

## Content packs and games (PK)

| ID | Requirement | Priority | Milestone | Verified by |
| --- | --- | --- | --- | --- |
| PK-01 | Content is organised as packs. Each pack has a manifest with ID, version, dependencies and the asset types it provides. | MUST | M0 | Lint |
| PK-02 | Assets are referenced only by ID of the form pack:type/name. A file path outside a manifest is rejected. | MUST | M0 | Lint |
| PK-03 | Packs load in dependency order. A later pack may override an earlier ID unless the earlier pack marks it final. | MUST | M0 | Test |
| PK-04 | A missing or duplicate ID fails the load with a message naming the pack and the asset. | MUST | M0 | Test |
| PK-05 | The engine loads only cooked assets, never authoring files. | MUST | M0 | Test |
| PK-06 | The cook step converts glTF into the cooked form and runs the linter. Import of NIF and FBX is optional. | MUST for glTF, MAY for others | M0 | Test |
| PK-07 | The core pack provides contracts only: skeleton schema, face rig schema, seam classes, UV layouts, slider names, socket names, hair volume roles, body and facial animation lists, physics materials, body physics template, spring-bone presets, skin palettes and the reference skin tone. | MUST | M0 | Lint |
| PK-08 | The testbed pack provides at least three mannequin triplets of different sizes plus one odd proportion, two heads, two hair sets, two body textures, two face textures, three static objects, one room and NPC definitions. | MUST | M1 | Lint |
| PK-09 | The linter reports every violation with pack, asset, rule and offending value, and exits non-zero on any failure. | MUST | M0 | Test |
| PK-10 | A new body, head, hair set, body texture or face texture added only as a pack passes the linter and appears in the viewer pickers with no engine or core change. | MUST | M3 | Test |
| PK-11 | A game is a folder with a game.toml naming its packs and versions, its start room and its settings. The testbed app loads any game folder. | MUST | M0 | Test |
| PK-12 | A game loads core first, then shared, then its own packs. A game pack may override shared IDs. All core IDs are final. | MUST | M0 | Test |
| PK-13 | Every asset directory contains a provenance file recording source, author, licence and changes. | MUST | M0 | Lint |
| PK-14 | A shared pack provides assets available to every game, versioned separately from core. | MUST | M6 | Lint |

## Characters (CH)

| ID | Requirement | Priority | Milestone | Verified by |
| --- | --- | --- | --- | --- |
| CH-01 | A body is a triplet: one mesh, one skeleton with physics weights and one animation list, authored together at true size and stored in one directory. | MUST | M1 | Lint |
| CH-02 | Every skeleton conforms to the core schema: required bone names, hierarchy, axes, sockets, metre units, symmetric rest pose. | MUST | M1 | Lint |
| CH-03 | A body mesh is skinned only to its own skeleton. | MUST | M1 | Lint |
| CH-04 | There is no height slider and no bone scaling. Proportions come from the triplet. | MUST | M3 | Lint |
| CH-05 | Sliders are morph targets with weights from 0 to 1 that change shape only. | MUST | M3 | Fuzz |
| CH-06 | Each body declares the sliders it supports and the maximum displacement of each. | MUST | M3 | Lint |
| CH-07 | No slider value changes bones, skin weights, sockets or physics weights. | MUST | M3 | Fuzz |
| CH-08 | Each body and head declares exactly one neck seam class defined in core. | MUST | M3 | Lint |
| CH-09 | A head fits any body of the same seam class. | MUST | M3 | Test |
| CH-10 | Head and body seam rings have identical vertex count, position, normal, UV and skin weights. | MUST | M3 | Lint |
| CH-11 | Every slider and every facial expression has zero displacement on the seam ring. | MUST | M3 | Fuzz |
| CH-12 | The gap between head and body seam vertices stays below 0.5 mm (proposed) in the rest pose and in the standard test poses. | MUST | M3 | Test |
| CH-13 | The angle between head and body normals at the seam stays below 2 degrees (proposed) in the same poses. | MUST | M3 | Test |
| CH-14 | A morphed body mesh stays within 1 cm (proposed) of its declared collision envelope at every supported slider extreme. | MUST | M3 | Fuzz |
| CH-15 | Each body declares movement capsules, a step height, and physics weights for every bone in the core body physics template: mass, collision shape and joint limits. | MUST | M1 | Lint |
| CH-16 | Hair collision volumes are declared by role. The head declares the skull. The body declares the neck, left shoulder, right shoulder and upper back. | MUST | M4 | Lint |
| CH-17 | A hair set is a separate asset: a mesh, hair skeleton chains, hair physics weights (stiffness, drag, gravity, collision radius) and its own textures. It attaches at the head's hair socket. | MUST | M4 | Lint |
| CH-18 | An NPC definition names a body, head, hair set, body texture, face texture, skin palette and slider values. Loading fails if any pair is incompatible. | MUST | M3 | Test |
| CH-19 | Each new part or texture is tested against reference parts for the other slots. A full cross-product sweep runs on demand and reports only failures. | MUST | M3 | Test |
| CH-20 | A head has its own face rig conforming to the core face rig schema. | MUST | M3 | Lint |
| CH-21 | Body textures and face textures are separate collections, independent of any body or head. Each declares a core UV layout and fits every body or head with that layout. | MUST | M3 | Lint |

## Animation and physics (AN, PH)

| ID | Requirement | Priority | Milestone | Verified by |
| --- | --- | --- | --- | --- |
| AN-01 | Core defines a named body animation list. Every body's list covers every name. | MUST | M2 | Lint |
| AN-02 | Core body clips are authored against a reference triplet and retargeted at cook time: local rotations copy by bone name, translations scale by leg-length ratio. | MUST | M2 | Test |
| AN-03 | A per-triplet override clip may replace any retargeted clip and takes precedence. | MUST | M2 | Lint |
| AN-04 | Runtime foot IK plants feet on the ground. | SHOULD | M2 | Test |
| AN-05 | Foot sliding stays below 2 cm (proposed) per step cycle for every clip on every testbed triplet. | MUST | M2 | Test |
| AN-06 | Feet penetrate the ground by less than 1 cm (proposed), and self-penetration stays within tolerance, for every clip on every testbed triplet. | MUST | M2 | Test |
| AN-07 | Core defines a named facial animation list. Every head's clips cover every name. | MUST | M3 | Lint |
| AN-08 | Facial clips play over any body clip. The body drives the neck and head bones, and facial clips drive only the face rig. | MUST | M3 | Test |
| PH-01 | The simulation runs on a fixed tick, proposed at 60 Hz, independent of frame rate. | MUST | M0 | Test |
| PH-02 | One seeded random generator per run. The same seed and inputs give the same state hashes on the same binary and platform. | MUST | M0 | Test |
| PH-03 | An NPC cannot pass through static solids and stops within 2 cm (proposed) of a wall. | MUST | M1 | Test |
| PH-04 | An NPC climbs steps up to its declared step height and no higher. | MUST | M1 | Test |
| PH-05 | Movement capsules come from the triplet's declared collision profile. | MUST | M1 | Lint |
| PH-06 | A ragdoll is built from the triplet's own per-bone physics weights, using the core template for which bones take part. | MUST | M4 | Test |
| PH-07 | A ragdoll settles within 5 seconds (proposed), with no bone below the floor, no NaN value and no joint beyond its limit. | MUST | M4 | Test |
| PH-08 | Hair is spring-bone chains driven by the hair set's physics weights. It returns to the animated pose and collides with the role volumes. | MUST | M4 | Test |
| PH-09 | Hair penetrates head and shoulder volumes by less than 1 cm (proposed) during the standard motion set: idle, fast head turn, walk, run, jump and land. | MUST | M4 | Test |
| PH-10 | No hair bone strays beyond 1.5 times its rest distance from its chain root (proposed), which detects an exploding simulation. | MUST | M4 | Test |
| PH-11 | Hair jitter, measured as high-frequency motion, stays below a threshold set in the testbed. | SHOULD | M4 | Test |
| PH-12 | No skeleton bone has a scale other than 1 at any tick. | MUST | M3 | Test |

## Rendering and static objects (RN, ST)

| ID | Requirement | Priority | Milestone | Verified by |
| --- | --- | --- | --- | --- |
| RN-01 | A room is an interior volume with a declared light budget and reflection probes. | MUST | M5 | Lint |
| RN-02 | Static geometry uses baked lighting. Dynamic lights stay within the room's declared budget. | MUST | M5 | Test |
| RN-03 | NPCs are lit by probes that sample the room's baked lighting. | MUST | M5 | Visual |
| RN-04 | The lighting bake options are compared by mean luminance and brightest and darkest regions per room, and the decision is recorded. | MUST | M5 | Review |
| RN-05 | Skin textures declare a palette from core. The NPC's palette is applied in linear colour space. | MUST | M3 | Lint |
| RN-06 | The cook step normalises every body and face texture to the core reference skin tone in Lab space, preserving detail such as freckles, and stores seam-band statistics. | MUST | M3 | Test |
| RN-07 | A runtime shader blends albedo, normal and roughness across a seam band using a blend-mask vertex attribute, and renormalises normals. | MUST | M3 | Visual |
| RN-08 | The CIEDE2000 colour difference across the seam under neutral light stays below 2.0 (proposed) for every body texture and face texture pair in the testbed. | MUST | M3 | Test |
| RN-09 | A gradient mask at the hairline matches hair root colour to the scalp. | SHOULD | M4 | Visual |
| RN-10 | Per-room lighting statistics repeat within tolerance across runs. | MUST | M5 | Test |
| RN-11 | Each room declares its viewer walls. A viewer wall between the camera and the room is hidden from the camera but still casts shadows, contributes to lighting and collides. | MUST | M1 | Visual |
| ST-01 | A static object is one mesh, one baked lighting set, one or more texture variants and one RGB light tint. | MUST | M5 | Lint |
| ST-02 | Final colour is texture times baked lighting times tint. This depends on open question 1. | MUST | M5 | Test |
| ST-03 | Variants share the mesh and the lighting. Adding a variant needs only textures. | MUST | M5 | Lint |
| ST-04 | Each static object declares a collision shape. | MUST | M5 | Lint |
| ST-05 | A static object may declare interaction points such as pick up and use. | SHOULD | M5 | Lint |
| ST-06 | Every variant of every testbed object renders with no missing texture. | MUST | M5 | Visual |

## Test harness and viewer (TH)

| ID | Requirement | Priority | Milestone | Verified by |
| --- | --- | --- | --- | --- |
| TH-01 | One command builds, runs a named scenario set headlessly and prints the path of the result folder. | MUST | M0 | Test |
| TH-02 | A scenario file defines the game or pack set, room, seed, NPC definitions, scripted inputs, camera bookmarks, capture points and assertions. | MUST | M0 | Test |
| TH-03 | Each run writes summary.json, a JSON-lines state log, screenshots, a contact sheet, lighting statistics, seam colour differences and state hashes, each from the milestone that introduces its subject. | MUST | M0 | Test |
| TH-04 | The testbed app runs as a viewer window and as a headless process through the same scenario runner. | MUST | M1 | Test |
| TH-05 | The viewer offers orbit, pan, zoom and fly camera controls, named camera bookmarks per room, pause, single-step and slow motion. | MUST | M1 | Review |
| TH-06 | The viewer offers pickers for body, head, hair, body texture, face texture and skin palette, plus the sliders. | MUST | M3 | Review |
| TH-07 | The viewer offers toggleable overlays: collision shapes, skeleton, per-bone physics shapes, contacts, seam heatmap, hair volumes, light volumes. Each arrives with the milestone that introduces its subject. | MUST | M1 | Visual |
| TH-08 | A save-as-test key writes a scenario file from the current parts, textures, slider values, camera and tick. | MUST | M3 | Test |
| TH-09 | A gallery scene assembles every NPC combination on a labelled grid with seam highlights and a turntable. | SHOULD | M3 | Review |
| TH-10 | A fuzz test draws 2,000 (proposed) random slider vectors plus the range corners for each body. A failing vector is saved as a scenario. | MUST | M3 | Test |
| TH-11 | A control interface supports: load game, load scene, reload asset IDs, step N ticks, query entity, capture screenshot from a bookmark, run scenario, fetch log. | MUST | M1 | Test |
| TH-12 | A contact sheet stitches named-camera screenshots into one image. | MUST | M1 | Test |
| TH-13 | Screenshot comparison uses a perceptual diff with a tolerance. Reference images change only through an explicit command. | SHOULD | M3 | Test |
| TH-14 | Physics scenarios run headless without a GPU. Screenshot capture documents the display or software renderer it needs. | MUST | M1 | Test |
| TH-15 | LLM responses are recorded and replayed in the normal suite. Live evaluations run separately and never gate a commit. | MUST | M7 | Test |
| TH-16 | Saving a pack data file reloads the affected assets in the running viewer within 1 second (proposed), keeping the camera and simulation state. | MUST | M1 | Test |
| TH-17 | Saving a source asset re-cooks, lints and reloads it in the running viewer within 3 seconds (proposed). A lint failure is shown on screen and the previous asset stays loaded. | MUST | M1 | Test |
| TH-18 | A code change restarts the app and restores game, room, NPCs, slider values, camera and tick from a session file within 10 seconds (proposed). | MUST | M1 | Test |
| TH-19 | The control interface emits an event when a reload finishes, naming the IDs reloaded, so an LLM can capture a screenshot after the change. | MUST | M1 | Test |
| TH-20 | Each game folder carries its own scenarios, run by the same harness against that game's packs. | MUST | M6 | Test |

## Behaviors and scripting (BH)

The scripting language itself is open question 4. These requirements hold whichever language is chosen.

| ID | Requirement | Priority | Milestone | Verified by |
| --- | --- | --- | --- | --- |
| BH-01 | NPCs act only through behaviors. LLMs, quests, routines and scenarios never call primitives or the engine directly. | MUST | M6 | Test |
| BH-02 | Rooms declare named markers with a position, a facing and tags. Static object interaction points become markers wherever the object is placed. | MUST | M6 | Lint |
| BH-03 | Behaviors refer to places by marker name or tag query, never by coordinates. | MUST | M6 | Lint |
| BH-04 | Each behavior declares typed parameters, preconditions, outcomes with failure reasons from a core list, and whether and how it can be interrupted. | MUST | M6 | Lint |
| BH-05 | Behaviors, routines and quests are written in one sandboxed scripting language with no file, network or engine access beyond the primitives. | MUST | M6 | Test |
| BH-06 | Scripts run on the simulation tick, use only the run's seeded random generator, can suspend across ticks, and are stopped by a per-tick instruction budget. | MUST | M6 | Test |
| BH-07 | Behavior and routine scripts hot-reload in the running viewer. | SHOULD | M6 | Test |
| BH-08 | The shared pack provides go\_to, look\_at, sit\_on, stand\_up, pick\_up, put\_down, give, use, say, emote, follow, wait and wait\_until. | MUST | M6 | Lint |
| BH-09 | Each behavior has scenarios for its success case and for every failure reason it declares. | MUST | M6 | Test |
| BH-10 | The viewer can trigger any behavior on a selected NPC. | SHOULD | M6 | Review |

## Quest layer and NPC MCP service (QS, NP)

The quest format depends on open question 4. The NPC service is the final phase and starts only when the M0 to M6 exit criteria are met.

| ID | Requirement | Priority | Milestone | Verified by |
| --- | --- | --- | --- | --- |
| QS-01 | Quests are written in the behavior scripting language and run in the core runtime, a pure library with its own tests and no dependency on rendering. | MUST | M6 | Test |
| QS-02 | Quest state is readable as data and events so NPC tools can use it. | MUST | M6 | Test |
| QS-03 | A scripted quest completes in a headless scenario of the first game. | MUST | M6 | Test |
| QS-04 | Quest content lives in game packs, not in core or shared. | MUST | M6 | Lint |
| NP-01 | The NPC service is a separate process that speaks MCP. | MUST | M7 | Review |
| NP-02 | The service talks to the game only through the control interface and cannot modify packs, files or engine settings. | MUST | M7 | Test |
| NP-03 | The service generates one tool per behavior in the loaded game's catalogue, plus perceive and get\_state. A behavior becomes a tool only when its scenarios pass. | MUST | M7 | Test |
| NP-04 | Every call is a strict typed action. The game checks preconditions and rejects an invalid action with a reason. A rejected action changes nothing. | MUST | M7 | Test |
| NP-05 | Accepted actions enter a per-NPC queue with IDs and can be cancelled by ID. | MUST | M7 | Test |
| NP-06 | Per-NPC rate limits and call budgets are enforced. | MUST | M7 | Test |
| NP-07 | Text passed to say is length-limited and sanitised. | MUST | M7 | Test |
| NP-08 | The service exposes the NPC profile, the room's marker list and the behavior catalogue with descriptions as resources. | SHOULD | M7 | Test |
| NP-09 | A fake client replays recorded sessions, and a replay produces identical state hashes. | MUST | M7 | Test |
| NP-10 | Conformance tests send valid and invalid actions to every tool. | MUST | M7 | Test |
| NP-11 | No NPC service work starts before the M0 to M6 exit criteria are met. | MUST | M7 | Review |

## Non-functional requirements (NF)

| ID | Requirement | Priority | Milestone | Verified by |
| --- | --- | --- | --- | --- |
| NF-01 | Linux is the primary development and automation platform. Other platforms are unconfirmed. | MUST | M0 | Review |
| NF-02 | One engine version is pinned. It changes only through a recorded decision. | MUST | M0 | Review |
| NF-03 | The testbed room runs at 60 frames per second or better on the reference hardware. The hardware is undefined; see open question 7. | SHOULD | M5 | Test |
| NF-04 | The core collision scenario set completes headlessly in under 2 minutes (proposed). | SHOULD | M1 | Test |
| NF-05 | Every failing assertion prints the expected value, actual value, tolerance and scenario step as text. | MUST | M0 | Test |
| NF-06 | Open-licence assets are preferred. Assets whose licence forbids redistribution are used only in uncommitted local packs and never in shared or game packs. | MUST | M0 | Lint |
| NF-07 | Run reports, viewer sessions and engine build output are generated and kept out of source control. Cooked packs are committed, with large binaries stored through an LFS-style mechanism. | MUST | M0 | Review |
| NF-08 | Architecture decisions are recorded as short documents in docs/adr. | SHOULD | M0 | Review |
| NF-09 | Every pack, tool and game has a README stating its purpose and how to run it. | SHOULD | M1 | Review |
| NF-10 | Every script runs in a Docker container defined in the repository. Only the viewer, interactive Blender and one thin wrapper that calls Docker run on the host. | MUST | M0 | Review |
| NF-11 | Container base images and library versions are pinned. The headless Godot image and the host viewer use the same engine version from one version file. | MUST | M0 | Test |
| NF-12 | Containers run as the host user with the repository mounted, and write only to build/ and to the pack being cooked. | MUST | M0 | Test |

## Assumptions, open questions and traceability

Ten open questions affect the requirements above, and every requirement maps to exactly one milestone.

**Assumptions**

- Every body uses the one human skeleton schema in core, and every head the one face rig schema. A non-human skeleton would need its own schema and is out of scope.
- Godot 4.x is the engine, with Jolt for physics and spring bones for hair. Godot 4.4 is believed to be the first release with both; this is unconfirmed.
- Body animations are retargeted by default with per-triplet overrides.
- The static object's single RGB is a light tint applied to the final colour.
- Behaviors, routines and quests share one scripting language and one runtime, which is a pure library, not part of the engine. Quest content belongs to games.
- Suitable open-licence bodies, heads and animations exist or can be adapted. This is checked by a sourcing spike in M0 and M1.
- Development and automation run on Linux.

**Open questions and what they affect**

| # | Question | Requirements affected |
| --- | --- | --- |
| 1 | Is a static object's RGB a per-object tint, or the colour of the light that reaches it? | ST-01, ST-02 |
| 2 | How many neck seam classes does core define? | CH-08 to CH-11 |
| 3 | Which language is the simulation core written in? GDScript would tie core to the engine. | PK-03, PH-01, PH-02, TH-01, TH-18 |
| 4 | Which scripting language do behaviors, routines and quests use? | BH-05 to BH-07, QS-01 to QS-04 |
| 5 | Which cooked format is used? | PK-05, PK-06, TH-17 |
| 6 | Are body animations retargeted by default, or authored per triplet? | AN-02, AN-03 |
| 7 | What are the target hardware and frame budget? | NF-03, NF-04, TH-16 to TH-18 |
| 8 | Which exact engine version is pinned? | NF-02, PH-01 to PH-12 |
| 9 | Are facial expressions driven by bones, blend shapes, or both? | CH-11, CH-20, AN-07, AN-08 |
| 10 | How many UV layouts does core define for bodies and heads? | CH-21, RN-06, RN-08 |

**Traceability by milestone**

| Milestone | Requirements |
| --- | --- |
| M0 Harness skeleton | PK-01 to PK-07, PK-09, PK-11 to PK-13, PH-01, PH-02, TH-01 to TH-03, NF-01, NF-02, NF-05 to NF-08, NF-10 to NF-12 |
| M1 Live testbed room and collision | PK-08, CH-01 to CH-03, CH-15, PH-03 to PH-05, RN-11, TH-04, TH-05, TH-07, TH-11, TH-12, TH-14, TH-16 to TH-19, NF-04, NF-09 |
| M2 Animation | AN-01 to AN-06 |
| M3 Assembly | PK-10, CH-04 to CH-14, CH-18 to CH-21, AN-07, AN-08, PH-12, RN-05 to RN-08, TH-06, TH-08 to TH-10, TH-13 |
| M4 Hair and ragdoll | CH-16, CH-17, PH-06 to PH-11, RN-09 |
| M5 Static objects and lighting | RN-01 to RN-04, RN-10, ST-01 to ST-06, NF-03 |
| M6 Behaviors, quests and first game | PK-14, BH-01 to BH-10, QS-01 to QS-04, TH-20 |
| M7 NPC MCP server | NP-01 to NP-11, TH-15 |
