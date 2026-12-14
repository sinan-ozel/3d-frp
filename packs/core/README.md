# core pack

The platform's base pack. For now it holds two groups, `female_humanoid` and `man` (docs/folder_structure.md, Groups).

## How heads and bodies meet

Heads and bodies keep their own meshes, UVs and textures. They
meet at their group's neck contract, `reference/neck/mesh.glb` (docs/formats/neck_contract.md):
next to the seam, every head and body has its neck rebuilt as a band that passes through the
contract's rings and ends in its exact seam points, so any head of a group goes on any of its bodies.
The seam follows the jawline: just under the chin at the front, rising under the ears. A face texture
belongs to its own head, and a skin to its own body; the engine gives the body the
face's tone and continues its texture across the seam when it loads an NPC. Heads keep their own eyes. Heads and bodies do not cross between groups.

The bodies of `man` keep the clothes their source came with. Those of `female_humanoid` are undressed, and wear garments (docs/formats/garments.md).

Rebuilding a contract changes the group's neck: every head and body must be fitted again.
Adding a head or body step by step: docs/agents/recover_head.md.

## female_humanoid

Made with MPFB from MakeHuman's base mesh (docs/mpfb.md), with its own neck contract, skeleton, face
shapes and animations. See it with `./run viewer --interior=testbed/interiors/female_humanoid`.

| Name | Head | Body | Source |
| --- | --- | --- | --- |
| `young_human` | yes | yes | MPFB, all CC0. The body is undressed. Also the source of the neck contract. |
| `carla` | yes | | Renderpeople, Carla Rigged 001 |
| `claudia` | yes | | Renderpeople, Claudia Rigged 002 |

`skins/darker_complexion` is a second skin for the body of `young_human`, from a second MPFB export that
differs only in its skin. An NPC wears it with `skin: darker_complexion`.

| Garment | Slots | Looks | Source |
| --- | --- | --- | --- |
| `shorts` | thighs, waist | `denim_shorts` | Cortu Johnstone, MakeHuman clothes, CC0 |
| `crop_top` | torso | `star_crop_top` | wolgade, MakeHuman clothes, CC0 |
| `camisole` | torso | `camisole` | MargaretToigo, MakeHuman clothes, CC0 |
| `tank_top` | torso | `giraffe_tank_top` | MargaretToigo, MakeHuman clothes, CC0 |
| `halter_top` | torso | `pink_halter_top` | MargaretToigo, MakeHuman clothes, CC0 |
| `tube_top` | torso | `funky_tube_top` | skalldyrssuppe, MakeHuman clothes, CC0 |
| `bodice` | torso | `bodice` | MargaretToigo, MakeHuman clothes, CC0 |
| `t_shirt` | torso, left_arm, right_arm | `basic_t_shirt` | MargaretToigo, MakeHuman clothes, CC0 |
| `sweater` | torso, both arms and forearms | `fisherman_sweater` | MargaretToigo, MakeHuman clothes, CC0 |

The last seven are from MakeHuman's asset pack [shirts01](https://static.makehumancommunity.org/assets/assetpacks/shirts01.html). The sweater reached over the hips; it is cut to end at the waist.

### Rebuild

`created/female_base.glb`, `created/female_darker_complexion.glb`, `created/young_human_shorts_and_top.glb` and
`created/young_human_tops.glb` (the same person in all seven tops of shirts01) are the exports from Blender; they are not in the repository. Download the other
models' glTF from Sketchfab into `downloaded/<folder>/` (the folder names below are Sketchfab's), then:

```bash
./run mpfb created/female_base.glb --pack packs/core --group female_humanoid --name young_human --overwrite
./run mpfb created/female_darker_complexion.glb --pack packs/core --group female_humanoid --name darker_complexion --only skin
D="created/young_human_shorts_and_top.glb --pack packs/core --group female_humanoid --licence CC0-1.0"
./run garment $D --name shorts --slots thighs,waist --part shorts --look denim_shorts --label "Denim Shorts" --author "Cortu Johnstone"
./run garment $D --name crop_top --slots torso --part top --look star_crop_top --label "Star Crop Top" --author wolgade
T="created/young_human_tops.glb --pack packs/core --group female_humanoid --licence CC0-1.0"
./run garment $T --name camisole --slots torso --part camisole --look camisole --label "Camisole" --author MargaretToigo
./run garment $T --name tank_top --slots torso --part keyhole --look giraffe_tank_top --label "Giraffe Tank Top" --author MargaretToigo
./run garment $T --name halter_top --slots torso --part halter --look pink_halter_top --label "Pink Halter Top" --author MargaretToigo
./run garment $T --name tube_top --slots torso --part tube_top --look funky_tube_top --label "Funky Tube Top" --author skalldyrssuppe
./run garment $T --name bodice --slots torso --part bodice --look bodice --label "Bodice" --author MargaretToigo
./run garment $T --name t_shirt --slots torso,left_arm,right_arm --part basic_tucked --look basic_t_shirt --label "Basic T-Shirt" --author MargaretToigo
./run garment $T --name sweater --slots torso,left_arm,right_arm,left_forearm,right_forearm --part sweater --look fisherman_sweater --shorten 0.107 --label "Fisherman Sweater" --author MargaretToigo
./run human_group head downloaded/carla_rigged_001_-_rigged_3d_business_women/scene.gltf --bonemap renderpeople --name carla
./run human_group head downloaded/claudia_rigged_002_-_3d_rigged_business_women/scene.gltf --bonemap renderpeople --name claudia
```

## man

Recovered from downloaded scans, with a neck contract measured from Eric's neck, 13 cm below the eyes
(at 12 cm the contract's upper rings touched the chin).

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

## Skeleton and animations

Each group has one skeleton, one set of skin weights and one set of animations, shared by every
NPC in it (docs/formats/group_skeleton.md). `skeleton/mesh.glb` is the contract source's skeleton
and weighted body: `young_human`'s for `female_humanoid`, Eric's for `man`. `contract` writes it, and `body` and
`head` fit every piece onto it, so rebuild the contract first.

`animations/` holds 84 clips per group, converted from Quaternius's Universal Animation Library 1
and 2 (CC0). `./run mpfb` converts a new group's clips from those of `man`. Rebuild the clips of `man` after the heads and bodies (downloaded from
[quaternius.com](https://quaternius.com/packs/universalanimationlibrary.html), Standard version):

```bash
for f in "downloaded/Universal Animation Library[Standard]/Unreal-Godot/UAL1_Standard.glb" \
         "downloaded/Universal Animation Library 2[Standard]/Unreal-Godot/UAL2_Standard.glb"; do
  ./run animations "$f" --bonemap quaternius --group packs/core/groups/man
done
```

An NPC plays `idle_talkingphone_loop` unless its file names another clip with `animation:`.

## Sliders and face shapes

Each group's `sliders/mesh.glb` and `expressions/mesh.glb` hold its sliders and its ARKit face
shapes, as shape keys on the reference body (docs/formats/sliders.md, docs/formats/expressions.md).
`refresh` carries both onto every head and body; `head` and `body` do it for the piece they write.

`./run mpfb` makes both for a new group, with MakeHuman's own face shapes. For `man`:

```bash
G="--group packs/core/groups/man"
./run sliders seed $G             # once: the starter sliders
./run expressions seed $G         # once: the face shapes, from ICT-FaceKit
./run sliders refresh $G
```

`animations/face/` holds the facial clips, which play on any head (docs/formats/face_clips.md).
`talk_test` is a line spoken by espeak-ng and lip-synced by Rhubarb (`./run lipsync`).

## Credits

`young_human` is CC0; all other character assets are CC-BY 4.0. The face shapes of `man` are MIT (the ICT Face Model Light,
Copyright (c) 2020 USC Institute for Creative Technologies; the licence is in its
`expressions/ICT-FaceKit.LICENSE.txt`), those of `female_humanoid` CC0; the animations are CC0 (Universal Animation Library 1 and 2 by Quaternius, credited with thanks though not required). Each folder's `provenance.yaml` records the source and the
changes made.

- This work is based on "Carla Rigged 001 - Rigged 3D Business Women" (https://sketchfab.com/3d-models/carla-rigged-001-rigged-3d-business-women-acf520f450d14dd799f98a6fede3edf5) by Renderpeople (https://sketchfab.com/renderpeople) licensed under CC-BY-4.0 (http://creativecommons.org/licenses/by/4.0/)
- This work is based on "Claudia Rigged 002 - 3D Rigged Business Women" (https://sketchfab.com/3d-models/claudia-rigged-002-3d-rigged-business-women-c659bd0accab47c6bbe390cf822a2b92) by Renderpeople (https://sketchfab.com/renderpeople) licensed under CC-BY-4.0 (http://creativecommons.org/licenses/by/4.0/)
- This work is based on "Ecorche - Body" (https://sketchfab.com/3d-models/ecorche-body-c1e6dec953b64c66bde06d90f7664428) by VeryCrunchyTaco (https://sketchfab.com/VeryCrunchyTaco) licensed under CC-BY-4.0 (http://creativecommons.org/licenses/by/4.0/)
- This work is based on "Eric Rigged 001 - Rigged 3D Business Man" (https://sketchfab.com/3d-models/eric-rigged-001-rigged-3d-business-man-a46bc9f67aaa415bb4f3241eef900e7f) by Renderpeople (https://sketchfab.com/renderpeople) licensed under CC-BY-4.0 (http://creativecommons.org/licenses/by/4.0/)
- This work is based on "Casual Trekker" (https://sketchfab.com/3d-models/casual-trekker-dc0371679e0b4d2c92662a0e1ec6600a) by restore50 (https://sketchfab.com/restore50) licensed under CC-BY-4.0 (http://creativecommons.org/licenses/by/4.0/)
- This work is based on "Casual Portrait Of A Man In A Black T-Shirt" (https://sketchfab.com/3d-models/casual-portrait-of-a-man-in-a-black-t-shirt-dd550cb5a06a4c4d8c5655a288914030) by restore50 (https://sketchfab.com/restore50) licensed under CC-BY-4.0 (http://creativecommons.org/licenses/by/4.0/)
- This work is based on "Casual Portrait In Black T-Shirt" (https://sketchfab.com/3d-models/casual-portrait-in-black-t-shirt-d5ca4924d52f43a4b013a9a8a32bcca4) by restore50 (https://sketchfab.com/restore50) licensed under CC-BY-4.0 (http://creativecommons.org/licenses/by/4.0/)
- This work is based on "Casual Portrait In A White T-Shirt" (https://sketchfab.com/3d-models/casual-portrait-in-a-white-t-shirt-1892c624b9c84cca83e306e60d44b3c6) by restore50 (https://sketchfab.com/restore50) licensed under CC-BY-4.0 (http://creativecommons.org/licenses/by/4.0/)
