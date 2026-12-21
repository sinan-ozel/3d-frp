# Asset sources

Where characters, animations and textures can come from, what was rejected and why, and how to bring each kind in with the import tools. Decisions behind this: ADR 0004 (sources) and ADR 0005 (standard bone and blend-shape names).

Every import keeps its source, author and licence in `provenance.yaml`. Raw downloads go to `source_assets/imports/`, which git ignores. Converted assets go to a committed pack only if their licence allows redistribution, otherwise to `packs/local/`.

## Import tools

All run in Docker through `./run`, with paths relative to the repository. Each prints its own `--help`.

| Tool | Does | Example |
| --- | --- | --- |
| `sketchfab` | Checks a Sketchfab model's licence against the rules and `tools/importers/denylist.yaml`, writes `provenance.yaml`, and downloads the GLB if `SKETCHFAB_API_TOKEN` is set | `./run sketchfab https://sketchfab.com/3d-models/...` |
| `uv_transfer` | Re-bakes colour and normal maps from one mesh's UV layout onto another's: Skyrim body to our body, MakeHuman skin to an imported character, and so on | `./run uv_transfer src.obj target.glb --color skin_d.dds skin.png` |
| `eye_remap` | Moves and scales an eye texture so its iris matches another layout | `./run eye_remap eye.dds eye.png --target-like our_eye.png` |
| `inspect_gltf` | Summarises glTF files: meshes, bones, shape keys, size, pose (T or A), textures, licence | `./run inspect_gltf downloaded/*/scene.gltf` |
| `human_group` | Builds a character group (`female_medium_humanoid_m`, `male_medium_humanoid_m`) around its neck contract (`docs/formats/neck_contract.md`). `contract` measures the contract from one source's neck; `head` and `body` recover a source's head (rigged or not) or body (rigged or not) with its own mesh and texture, the neck next to the seam rebuilt as a band that fits the contract; `check` tests them. Bone maps live in `tools/importers/bonemaps/`. Step by step: `docs/agents/recover_head.md`. | `./run human_group head downloaded/x/scene.gltf --bonemap renderpeople --name x` (all commands: `packs/core/README.md`) |
| `mpfb` | Turns a character made in Blender with MPFB into a new group, or into one more head and body of a group made this way. Step by step, from installing MPFB: `docs/mpfb.md`. | `./run mpfb downloaded/lyra.glb --pack mods/my_people --group elf --name lyra` |
| `mpfb_faceunits` | Rebuilds `tools/importers/mpfb_faceunits.npz`, the face shapes of MakeHuman's base mesh that `mpfb` uses (CC0). Needed only if MakeHuman changes its mesh. | `./run mpfb_faceunits base.obj faceunits01.zip` |
| `makehuman` | Finds and downloads things from MakeHuman's community collection, with their credits. The site's community pages closed in October 2026; the files are still served. | `./run makehuman find leather` |
| `paint_skin` | Paints underwear into a skin, in the outline of MakeHuman clothes. `docs/mpfb.md`. |
| `garment` | Turns clothes into a garment of a group: a MakeHuman download (`.mhclo`), or what a person wears in a Blender export. `docs/formats/garments.md`. |
| `mhclo` | What MakeHuman clothes hang on: `form` adds `makehuman.glb` to a body imported before that file existed; `pack` rebuilds `tools/importers/mhclo_basemesh.npz`, MakeHuman's base mesh (CC0). |
| `importers_selftest` | Checks `uv_transfer`, `eye_remap`, the texture merging, the mesh fitting, pack rules and the Sketchfab rules on synthetic data with known answers | `./run importers_selftest` |

A Sketchfab API token is under sketchfab.com > Settings > Password & API. Pass it for one command only: `SKETCHFAB_API_TOKEN=... ./run sketchfab <url>`. Without it, the tool still checks the licence and writes the provenance file; download the glTF from the model page yourself.

## Characters

### Sketchfab, CC-BY (judged one by one)

Only CC-BY or CC0 uploads by their original authors. A search for rigged human CC0 models found none, only museum scans, so expect attribution for every character.

| Model | Author | Notes |
| --- | --- | --- |
| [Rigged T-Pose Human Male w 50 Face Blendshapes](https://sketchfab.com/3d-models/rigged-t-pose-human-male-w-50-face-blendshapes-cc7e4596bcd145208a6992c757854c07) | Mike Alger | A scan of the author, released for any use. 50 face blend shapes (High Fidelity avatar set, to be mapped to ARKit names). Colour texture only. About 55k triangles. Sketchfab's generated glTF has **no blend shapes**: the face shapes are probably only in the original-format download. Clothes, hair and shoes are separate meshes sharing one texture. Was in `core/human` under the earlier wrap approach; taken out for now (a hood hides his neck). |
| [Eric Rigged 001](https://sketchfab.com/3d-models/none-a46bc9f67aaa415bb4f3241eef900e7f) | Renderpeople | Photoreal rigged scan, about 20k triangles, clothes fused to the body, no face shapes. Released by the company itself. Was in the older group `man`, since removed; not used now. |
| [Carla Rigged 001](https://sketchfab.com/3d-models/none-acf520f450d14dd799f98a6fede3edf5) | Renderpeople | As above, female. **In `core/groups/female_medium_humanoid_m`** as `carla` (head). |
| [Claudia Rigged 002](https://sketchfab.com/3d-models/none-c659bd0accab47c6bbe390cf822a2b92) | Renderpeople | As above, female. **In `core/groups/female_medium_humanoid_m`** as `claudia` (head). |
| [Sophia Animated 003](https://sketchfab.com/3d-models/none-dc448c3be0e74f96a55fb475a13433cf) | Renderpeople | As above, with one baked mocap animation. |
| [Human 3D model scanned with iPhone X](https://sketchfab.com/3d-models/none-73e467dfc8a04914bb314a9410077858) | in3D | Phone scan, auto-rigged. Realistic texture, rough rig. |
| [Basic Human Male](https://sketchfab.com/3d-models/none-598d1d1866df48f999fabadb017429d1), [Basic Human Female](https://sketchfab.com/3d-models/none-aa64062267dc4324a04dfdd15f2d2c42) | DNC44 | Plain rigged base meshes. Mannequins, not characters. **Not usable as downloaded:** no UVs, and the bind pose has a non-uniform scale (the body comes out 1.6 times too wide). |
| [Character head 3d model free](https://sketchfab.com/3d-models/character-head-3d-model-free-1d0ea8f5c0fe49fd85ed61855afee552) | iRahulRajput | A head only, made with Tripo (image-to-3D). 950k triangles, unrigged. Fits with `--head-only`. Was in the core pack as `tripo`; taken out for its size. |
| [Scarlet Stride](https://sketchfab.com/3d-models/scarlet-stride-12bec63086774c23943d85905f95c60a), [Polished City Stroll](https://sketchfab.com/3d-models/polished-city-stroll-36a8adae1bff49aeb3c25a7aa1af5f49) | Grauwolf | Unrigged full-body scans in walking poses, 0.5M and 1.9M triangles, normalised to 1.9 m. Fragmented texture atlases; normal maps on a second UV set. Were in the core pack as heads, `scarlet` and `polished`; taken out for their size. |
| [Ecorche - Body](https://sketchfab.com/3d-models/ecorche-body-c1e6dec953b64c66bde06d90f7664428) | VeryCrunchyTaco | Unrigged, hand-painted male body in briefs, about 19k triangles; skin texture with painted hair and stubble, a separate hair mesh, flat-colour shorts. Specular-glossiness materials. Was in the older group `man`, since removed; not used now. |
| [@mmatiniere](https://sketchfab.com/3d-models/mmatiniere-8b2b5cb6b7d54d3ba146e4cdfbe59703) | CODAME | Unrigged photo scan of a seated person (looks like a woman), 195k triangles. **Not usable as is:** she sits hunched with her head bowed, so `human_group` cannot find her neck from horizontal slices (the upper back is at the same height). |
| [Casual Trekker](https://sketchfab.com/3d-models/casual-trekker-dc0371679e0b4d2c92662a0e1ec6600a), [Casual Portrait Of A Man In A Black T-Shirt](https://sketchfab.com/3d-models/casual-portrait-of-a-man-in-a-black-t-shirt-dd550cb5a06a4c4d8c5655a288914030), [Casual Portrait In Black T-Shirt](https://sketchfab.com/3d-models/casual-portrait-in-black-t-shirt-d5ca4924d52f43a4b013a9a8a32bcca4), [Casual Portrait In A White T-Shirt](https://sketchfab.com/3d-models/casual-portrait-in-a-white-t-shirt-1892c624b9c84cca83e306e60d44b3c6) | restore50 | Unrigged full-body scans of men, 0.2M to 0.3M triangles, normalised to 1.9 m. The portraits store their UVs shrunk 16 times and scale them back with KHR_texture_transform. **In `core/groups/male_medium_humanoid_*`** as `trekker`, `black_tee`, `bearded_black_tee`, `white_tee` (heads). |

### Blender Studio (CC-BY)

The [character library](https://studio.blender.org/characters/) is free under CC-BY. Credit line format: `<Name> Rig (CC-BY) Blender Foundation | studio.blender.org`. All have bone-driven Blender facial rigs, not ARKit shapes: making them fit means posing each face 52 times and saving the poses as shape keys. Hair may use Blender-only features that do not export to glTF. Converting needs the Blender Docker image (not built yet).

| Character | Notes |
| --- | --- |
| [Rain v4](https://studio.blender.org/characters/rain/) | Animation training rig, stylised. Blender 5.2 LTS, November 2026: the most current, so the easiest to convert. 64 MB. |
| [Snow v4](https://studio.blender.org/characters/snow/) | Animation training rig. Blender 4.1, May 2025. 106 MB. |
| [Einar](https://studio.blender.org/characters/einar/) | From the film *Charge*: an Icelandic tinkerer with a robotic arm. Very detailed. Blender 3.5, 553 MB. |
| [Ellie](https://studio.blender.org/characters/ellie/) | From *Sprite Fright*: a British teenager, stylised. Blender 3.0, 2021. |

### MakeHuman (CC0), for crowds

[MakeHuman](https://static.makehumancommunity.org/) through the [MPFB2 Blender add-on](https://extensions.blender.org/add-ons/mpfb/). Bundled assets and exports are CC0 ([licence](https://static.makehumancommunity.org/about/license.html), [2020 change](https://static.makehumancommunity.org/oldsite/faq/what_changed_regarding_the_license_in_2020.html)); the add-on's code is GPLv3 and is never shipped. Some [asset packs](https://static.makehumancommunity.org/assets/assetpacks/index.html) are CC-BY. One shared base mesh, so every MakeHuman skin fits every MakeHuman body. How to make one and bring it in: `docs/mpfb.md`.

### Not accepted

Labelled CC-BY on Sketchfab, but the uploaders do not hold the rights, or the characters come from tools whose terms forbid redistributing their output in raw form. The machine-readable list is `tools/importers/denylist.yaml`; the importer also refuses descriptions that mention MetaHuman, Character Creator, Daz and similar unless checked by hand.

| Model | Reason |
| --- | --- |
| [Connor RK900](https://sketchfab.com/3d-models/none-623e3f52b7da4116a4576f38479eaaaf), [Gavin Reed](https://sketchfab.com/3d-models/none-0161bd8ecbaa44cb9da40ba4f2f80aaf), [Zoey](https://sketchfab.com/3d-models/none-c97f266d10b249b98117171442c02723), [Kara](https://sketchfab.com/3d-models/none-b1b4c9ebcf7b4c3aa18a12abce39f783) | Fan copies, *Detroit: Become Human* |
| [Sarah Miller](https://sketchfab.com/3d-models/none-7a594c808efb412ea9621d9cd3826f1f) | Fan copy, *The Last of Us* |
| [Kindred](https://sketchfab.com/3d-models/none-06a32da82b0441c39950296315307400) | Fan copy, *League of Legends* |
| [Hornet](https://sketchfab.com/3d-models/none-57d431b977c841ef8c117af82f109890) | Fan art, *Silksong* |
| [Mint](https://sketchfab.com/3d-models/none-d29dd26ffcbc4ef0a1fd326f34ae6d14), [Mint Swimsuit](https://sketchfab.com/3d-models/none-6dbe3e3dc6704a36bb3acef80b0bc5e4), [Black Bird](https://sketchfab.com/3d-models/none-0eecbcce8b6e4a44a38a8b1b7adf53a1), [Dafodil](https://sketchfab.com/3d-models/none-39f0f37ad5e24127ad4640c2ab791f5f), [Esper Zero](https://sketchfab.com/3d-models/none-1ada850ff2de4d3d8a317052c2144a88) | Fan copies, *Neverness to Everness* |
| jungle\_jim's characters, such as [Alina Ip](https://sketchfab.com/3d-models/none-600d4d4aa71c4181b2567a3605ce8c57), [Realistic Old Russian Guy](https://sketchfab.com/3d-models/none-6b8009a6e4f747f59ccadb121adc3679), [Balthazar](https://sketchfab.com/3d-models/none-dbf9fe0cb81d4758ad2525a56d10e2fc) | Made with FaceGen, Daz 3D and Character Creator 4, per their descriptions |
| [Hight Quality Realistic Girl Character](https://sketchfab.com/3d-models/none-e604d0b19f2f44c08f58bacad2ed03d8) and [its twin](https://sketchfab.com/3d-models/none-baba4b0b710745ceabfea9a9aede7f42) | Tagged `cc-character`: Character Creator |
| [5 Piece Platemail - MetaHuman](https://sketchfab.com/3d-models/none-d5a36fd5d69640b29bb7e92f72f61608) | MetaHuman-based |

**Reallusion Character Creator.** A commercial tool for realistic characters with full facial rigs. Its [content EULA](https://www.reallusion.com/Content/EULA/EULA.htm) forbids distributing content to third parties, its [software EULA](https://www.reallusion.com/Content/EULA/AP/EULA_AP.htm) keeps the base topology and rigs as Reallusion's property, and many assets need a separate [export licence](https://www.reallusion.com/license/content.html). Fine for a compiled commercial game, not for open, moddable packs. The same goes for Daz 3D and MetaHuman.

**Using a Character Creator character yourself.** If you have the rights to a CC3 or CC4 character, convert it into your local pack, which git ignores and which must not be shared:

```bash
./run charactercreator downloaded/<folder>/scene.gltf --group female_medium_humanoid_m --name <name>
```

The source is glTF: a Sketchfab download, or a CC export brought through Blender (import the FBX, export glTF Binary with skinning). The command fits the head and body to the group with the `charactercreator` bone map, writes them to `packs/local/groups/<group>/` and an NPC file to `packs/local/npc/<name>.yaml`, and scales a source exported at the wrong size to the group's height. Place it in a room with `npc: local/npc/<name>`. `human_group head` and `body` refuse a `CC_Base_*` rig, or a licence other than CC0, CC-BY or CC-BY-SA, unless `--out` points into a local pack; `inspect_gltf` warns about Character Creator, Daz and MetaHuman rigs.

## Animations

| Source | Licence | Notes |
| --- | --- | --- |
| [Quaternius Universal Animation Library](https://quaternius.com/packs/universalanimationlibrary.html) | CC0 (free Standard version) | In use: all 42 Standard clips (the paid Pro version has about 120) on one humanoid rig: locomotion, sitting, swimming, deaths. Converted with `./run animations` (docs/formats/group_skeleton.md). [itch.io](https://quaternius.itch.io/universal-animation-library), [OpenGameArt](https://opengameart.org/content/universal-animation-library). |
| [Quaternius Universal Animation Library 2](https://quaternius.com/packs/universalanimationlibrary2.html) | CC0 (free Standard version) | In use: all 42 Standard clips (Pro: about 130), same rig, January 2026. |
| [CMU Graphics Lab Motion Capture Database](http://mocap.cs.cmu.edu/) | Free to use | Large raw mocap set (BVH conversions exist). Needs cleanup. |
| [100STYLE](https://zenodo.org/record/8127870) | CC BY 4.0 | Realistic mocap (Xsens, BVH at 60 fps), one actor in 100 styles, each with idle and walks in all directions. Raw takes; `Frame_Cuts.csv` gives trim points. No gestures or sitting. |
| Bandai Namco Motiondataset, Ubisoft LAFAN1, AMASS, SFU | Non-commercial | Rejected. |
| Mixamo, ActorCore, Mocap Online | No redistribution of the files | Rejected for committed packs. |

Facial animation:

| Source | Licence | Notes |
| --- | --- | --- |
| [ICT-FaceKit](https://github.com/USC-ICT/ICT-FaceKit), ICT Face Model Light | MIT | In use: the face shapes. A generic face with 53 ARKit-style expression shapes, carried onto each group's reference head by `./run expressions seed` (docs/formats/expressions.md). |
| [Rhubarb Lip Sync](https://github.com/DanielSWolf/rhubarb-lip-sync) | MIT (its output is yours) | In use: lip-sync from a WAV file, nine mouth shapes, CPU only. `./run lipsync` (docs/formats/face_clips.md). |
| [espeak-ng](https://github.com/espeak-ng/espeak-ng) | GPL (the program, not its speech) | In use: test lines for lip-sync, robotic voice. |
| [NVIDIA Audio2Face-3D](https://github.com/NVIDIA/Audio2Face-3D-SDK) | SDK MIT; models NVIDIA Open Model License (commercial use allowed) | Not used yet: whole-face animation from audio. Needs an NVIDIA GPU (CUDA, TensorRT), about 1 GB of video memory per stream for the regression models. |
| [MediaPipe Face Landmarker](https://ai.google.dev/edge/mediapipe/solutions/vision/face_landmarker) | Apache 2.0 | Not used yet: ARKit weights from any video, CPU only. Less precise than a depth camera. |
| Live Link Face (Epic, iPhone with Face ID) | Free app; the recordings are yours | Not used yet: 52 ARKit weights and head and eye turns per frame as CSV, at 60 fps. |

Body clips are converted onto each group's skeleton by bone name (Godot's humanoid profile) with `./run animations`, which copies bone directions frame by frame (docs/formats/group_skeleton.md).

## Textures from other ecosystems

The point is compatibility: skins, faces and eyes made for other characters, brought onto ours. Only colour and normals carry over. Skyrim's tint masks do not, and HKX animations are not imported.

### Skyrim (Nexus Mods)

The [Skyrim Special Edition mods](https://www.nexusmods.com/skyrimspecialedition) have the largest inventory. Female bodies are mostly CBBE and CBBE 3BA (3BBB), which share CBBE's UV layout, or UNP; male bodies mostly use the vanilla male layout. **Every mod has its own permissions** on its page: many forbid re-uploading, and many textures derive from Bethesda's originals. Unless a mod's permissions clearly allow redistribution and use outside Skyrim, its converted output goes to `packs/local/` only.

**Skin and face textures**

1. Get the body mesh the texture was made for (for CBBE, the CBBE body `.nif`), and the textures: `*_d.dds` colour, `*_msn.dds` normals.
2. Convert the `.nif` to OBJ with [NifSkope](https://github.com/niftools/nifskope): File > Export > Export .OBJ.
3. Re-bake onto our target mesh:

   ```bash
   ./run uv_transfer source_assets/imports/skyrim/cbbe_body.obj packs/<pack>/<group>/reference/body/mesh.glb \
     --source-rotate x:-90,y:180 \
     --color source_assets/imports/skyrim/femalebody_1.dds out/skin.png \
     --normal-model source_assets/imports/skyrim/femalebody_1_msn.dds out/skin.normal.png
   ```

   Skyrim is Z-up and faces +Y; `x:-90,y:180` turns that into glTF's Y-up, facing +Z. Check the printed bounding boxes after alignment: both meshes should span the same box. Vanilla-style body normals are model space (`--normal-model`); many body mods ship tangent-space normals instead (`--normal`). If the converted normals look inverted on one axis, the channel order needs `--model-axes`, for example `x,-z,y`. Both settings are unverified on real Skyrim files and get confirmed on the first import.
4. The bodies differ in shape, so check the result in the viewer, especially hands, feet and the neck. The tool prints how far the two surfaces are apart; a 95th-percentile distance above a centimetre or two means the fit is poor there.

**Eye textures**

Skyrim eye textures are a round iris on a square image:

```bash
./run eye_remap source_assets/imports/skyrim/eyebrown.dds out/eyes/brown.png --target-like <an eye texture of the target group>
```

The source iris is detected automatically; pass `--source CX,CY,R` if detection misses.

**Hair** with HDT-SMP or CBPC physics needs the Blender Docker image (NIF to glTF, fitting to the head, physics translated to spring bones). Planned, not built.

### MakeHuman (CC0)

Skins and eyes from [MakeHuman's asset packs](https://static.makehumancommunity.org/assets/assetpacks/index.html). For a MakeHuman group they fit as they are. For any other group: `uv_transfer` from the MakeHuman base mesh exported as OBJ or glTF, and `eye_remap` for its eyes.

### VRoid and VRM models

[VRoid Hub](https://hub.vroid.com/) models carry per-model terms; check each one. Their eyes are often an iris-only texture with transparency: `eye_remap --sclera R,G,B` places it on a sclera colour first.

### Other Sketchfab characters

Any character's skin, from any source with a usable licence: `uv_transfer` from that character's mesh onto the target.

## Room and object assets

| Source | Licence | Notes |
| --- | --- | --- |
| [Kenney](https://kenney.nl/assets) | CC0 | Stylised furniture and props |
| [Poly Haven](https://polyhaven.com/) | CC0 | Realistic models, textures, HDRIs |
| [ambientCG](https://ambientcg.com/) | CC0 | PBR textures |
