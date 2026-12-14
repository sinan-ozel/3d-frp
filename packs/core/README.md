# core pack

The platform's base pack. For now it holds three groups, `woman`, `man` and `female_humanoid` (docs/folder_structure.md, Groups).

## woman

Heads and bodies are recovered from their sources with their own meshes, UVs and textures. They
meet at the group's neck contract, `reference/neck/mesh.glb` (docs/formats/neck_contract.md):
next to the seam, every head and body has its neck rebuilt as a band that passes through the
contract's rings and ends in its exact seam points, so any head goes on any body. The seam follows the jawline: just under
the chin at the front, rising under the ears. A face texture belongs to its own head, and a skin to its own body;
the engine blends their colours across the seam when it loads an NPC. Heads keep their own eyes.

| Name | Head | Body | Source |
| --- | --- | --- | --- |
| `carla` | yes | yes | Renderpeople, Carla Rigged 001. Also the source of the neck contract. |
| `claudia` | yes | | Renderpeople, Claudia Rigged 002 |
| `scarlet` | yes | | Grauwolf, Scarlet Stride (unrigged scan) |
| `polished` | yes | | Grauwolf, Polished City Stroll (unrigged scan) |
| `tripo` | yes | | iRahulRajput, Character head 3d model free (unrigged, made with Tripo) |

Bodies keep the clothes their source was scanned in; the group has no separate outfits yet.

### Rebuild

Download each model's glTF from Sketchfab into `downloaded/<folder>/` (the folder names below are
Sketchfab's), then:

```bash
C=downloaded/carla_rigged_001_-_rigged_3d_business_women/scene.gltf
L=downloaded/claudia_rigged_002_-_3d_rigged_business_women/scene.gltf
./run human_group contract $C --bonemap renderpeople
./run human_group body $C --bonemap renderpeople --name carla
./run human_group head $C --bonemap renderpeople --name carla
./run human_group head $L --bonemap renderpeople --name claudia
./run human_group head downloaded/scarlet_stride/scene.gltf --name scarlet
./run human_group head downloaded/polished_city_stroll/scene.gltf --name polished
./run human_group head downloaded/character_head_3d_model_free/scene.gltf --name tripo --head-only --facing 90
./run human_group check carla
./run human_group check claudia
```

Rebuilding the contract changes the group's neck: every head and body must be fitted again.
Adding a head or body step by step: docs/agents/recover_head.md.

## man

Built the same way as `woman`, with its own neck contract measured from Eric's neck, 13 cm
below the eyes (a man's face is longer: at 12 cm the contract's upper rings touched the chin).
Heads and bodies do not cross between `woman` and `man`.

| Name | Head | Body | Source |
| --- | --- | --- | --- |
| `ecorche` | | yes | VeryCrunchyTaco, Ecorche - Body (unrigged, painted). The tool fits Eric's weighted body onto it for the group's skeleton and weights, so it animates. Its shorts are a flat colour, kept as a tile in the skin texture. |
| `eric` | yes | | Renderpeople, Eric Rigged 001. Also the source of the neck contract. |
| `trekker` | yes | | restore50, Casual Trekker (unrigged scan) |
| `black_tee` | yes | | restore50, Casual Portrait Of A Man In A Black T-Shirt (unrigged scan) |
| `bearded_black_tee` | yes | | restore50, Casual Portrait In Black T-Shirt (unrigged scan) |
| `white_tee` | yes | | restore50, Casual Portrait In A White T-Shirt (unrigged scan) |

### Rebuild

```bash
G="--group packs/core/groups/man"
./run human_group contract downloaded/eric_rigged_001_-_rigged_3d_business_man/scene.gltf --bonemap renderpeople --eyes-to-seam 0.13 $G
./run human_group body downloaded/ecorche_-_body/scene.gltf --name ecorche $G
./run human_group head downloaded/eric_rigged_001_-_rigged_3d_business_man/scene.gltf --bonemap renderpeople --name eric $G
./run human_group head downloaded/casual_trekker/scene.gltf --name trekker $G
./run human_group head downloaded/casual_portrait_of_a_man_in_a_black_t-shirt/scene.gltf --name black_tee $G
./run human_group head downloaded/casual_portrait_in_black_t-shirt/scene.gltf --name bearded_black_tee $G
./run human_group head downloaded/casual_portrait_in_a_white_t-shirt/scene.gltf --name white_tee $G
```

## female_humanoid

Made with MPFB from MakeHuman's base mesh (docs/mpfb.md), with its own neck contract, skeleton, face
shapes and animations. Heads from the `woman` sources are fitted to it again, since each group has its
own neck. See it with `./run viewer --interior=testbed/interiors/female_humanoid`.

| Name | Head | Body | Source |
| --- | --- | --- | --- |
| `young_human` | yes | yes | MPFB, all CC0. The shorts (cortu) and top (wolgade) are part of the body for now. |
| `carla` | yes | | Renderpeople, Carla Rigged 001 |
| `claudia` | yes | | Renderpeople, Claudia Rigged 002 |

### Rebuild

```bash
./run mpfb created/female_base.glb --pack packs/core --group female_humanoid --name young_human --overwrite
G="--group packs/core/groups/female_humanoid"
./run human_group head $C --bonemap renderpeople --name carla $G         # C and L: see woman, above
./run human_group head $L --bonemap renderpeople --name claudia $G
```

## Skeleton and animations

Each group has one skeleton, one set of skin weights and one set of animations, shared by every
NPC in it (docs/formats/group_skeleton.md). `skeleton/mesh.glb` is the contract source's skeleton
and weighted body: Carla's for `woman`, Eric's for `man`. `contract` writes it, and `body` and
`head` fit every piece onto it, so rebuild the contract first.

`animations/` holds 84 clips per group, converted from Quaternius's Universal Animation Library 1
and 2 (CC0). Rebuild them after the heads and bodies (downloaded from
[quaternius.com](https://quaternius.com/packs/universalanimationlibrary.html), Standard version):

```bash
for g in woman man; do
  for f in "downloaded/Universal Animation Library[Standard]/Unreal-Godot/UAL1_Standard.glb" \
           "downloaded/Universal Animation Library 2[Standard]/Unreal-Godot/UAL2_Standard.glb"; do
    ./run animations "$f" --bonemap quaternius --group packs/core/groups/$g
  done
done
```

An NPC plays `idle_talkingphone_loop` unless its file names another clip with `animation:`.

## Sliders and face shapes

Each group's `sliders/mesh.glb` and `expressions/mesh.glb` hold its sliders and its ARKit face
shapes, as shape keys on the reference body (docs/formats/sliders.md, docs/formats/expressions.md).
`refresh` carries both onto every head and body; `head` and `body` do it for the piece they write.

```bash
for g in woman man; do
  ./run sliders seed --group packs/core/groups/$g             # once: the starter sliders
  ./run expressions seed --group packs/core/groups/$g         # once: the face shapes, from ICT-FaceKit
  ./run sliders refresh --group packs/core/groups/$g
done
```

`animations/face/` holds the facial clips, which play on any head (docs/formats/face_clips.md).
`talk_test` is a line spoken by espeak-ng and lip-synced by Rhubarb (`./run lipsync`).

## Credits

All character assets are CC-BY 4.0; the face shapes are MIT (the ICT Face Model Light,
Copyright (c) 2020 USC Institute for Creative Technologies; the licence is in each
`expressions/ICT-FaceKit.LICENSE.txt`); the animations are CC0 (Universal Animation Library 1 and 2 by Quaternius, credited with thanks though not required). Each folder's `provenance.yaml` records the source and the
changes made.

- This work is based on "Carla Rigged 001 - Rigged 3D Business Women" (https://sketchfab.com/3d-models/carla-rigged-001-rigged-3d-business-women-acf520f450d14dd799f98a6fede3edf5) by Renderpeople (https://sketchfab.com/renderpeople) licensed under CC-BY-4.0 (http://creativecommons.org/licenses/by/4.0/)
- This work is based on "Claudia Rigged 002 - 3D Rigged Business Women" (https://sketchfab.com/3d-models/claudia-rigged-002-3d-rigged-business-women-c659bd0accab47c6bbe390cf822a2b92) by Renderpeople (https://sketchfab.com/renderpeople) licensed under CC-BY-4.0 (http://creativecommons.org/licenses/by/4.0/)
- This work is based on "Scarlet Stride" (https://sketchfab.com/3d-models/scarlet-stride-12bec63086774c23943d85905f95c60a) by Grauwolf (https://sketchfab.com/Grauwolf) licensed under CC-BY-4.0 (http://creativecommons.org/licenses/by/4.0/)
- This work is based on "Polished City Stroll" (https://sketchfab.com/3d-models/polished-city-stroll-36a8adae1bff49aeb3c25a7aa1af5f49) by Grauwolf (https://sketchfab.com/Grauwolf) licensed under CC-BY-4.0 (http://creativecommons.org/licenses/by/4.0/)
- This work is based on "Character head 3d model free" (https://sketchfab.com/3d-models/character-head-3d-model-free-1d0ea8f5c0fe49fd85ed61855afee552) by iRahulRajput (https://sketchfab.com/rt699448) licensed under CC-BY-4.0 (http://creativecommons.org/licenses/by/4.0/)
- This work is based on "Ecorche - Body" (https://sketchfab.com/3d-models/ecorche-body-c1e6dec953b64c66bde06d90f7664428) by VeryCrunchyTaco (https://sketchfab.com/VeryCrunchyTaco) licensed under CC-BY-4.0 (http://creativecommons.org/licenses/by/4.0/)
- This work is based on "Eric Rigged 001 - Rigged 3D Business Man" (https://sketchfab.com/3d-models/eric-rigged-001-rigged-3d-business-man-a46bc9f67aaa415bb4f3241eef900e7f) by Renderpeople (https://sketchfab.com/renderpeople) licensed under CC-BY-4.0 (http://creativecommons.org/licenses/by/4.0/)
- This work is based on "Casual Trekker" (https://sketchfab.com/3d-models/casual-trekker-dc0371679e0b4d2c92662a0e1ec6600a) by restore50 (https://sketchfab.com/restore50) licensed under CC-BY-4.0 (http://creativecommons.org/licenses/by/4.0/)
- This work is based on "Casual Portrait Of A Man In A Black T-Shirt" (https://sketchfab.com/3d-models/casual-portrait-of-a-man-in-a-black-t-shirt-dd550cb5a06a4c4d8c5655a288914030) by restore50 (https://sketchfab.com/restore50) licensed under CC-BY-4.0 (http://creativecommons.org/licenses/by/4.0/)
- This work is based on "Casual Portrait In Black T-Shirt" (https://sketchfab.com/3d-models/casual-portrait-in-black-t-shirt-d5ca4924d52f43a4b013a9a8a32bcca4) by restore50 (https://sketchfab.com/restore50) licensed under CC-BY-4.0 (http://creativecommons.org/licenses/by/4.0/)
- This work is based on "Casual Portrait In A White T-Shirt" (https://sketchfab.com/3d-models/casual-portrait-in-a-white-t-shirt-1892c624b9c84cca83e306e60d44b3c6) by restore50 (https://sketchfab.com/restore50) licensed under CC-BY-4.0 (http://creativecommons.org/licenses/by/4.0/)
