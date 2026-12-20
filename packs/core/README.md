# core pack

The platform's base pack. It holds seven groups (docs/folder_structure.md, Groups): a woman and a man in three clothing sizes each, and the older group `man`.

| Group | What it is |
| --- | --- |
| `female_medium_humanoid_s`, `_m`, `_l` | a woman of D&D's medium size, in clothing sizes S, M and L |
| `male_medium_humanoid_s`, `_m`, `_l` | a man of the same height, in the same three sizes |
| `man` | the first group, kept for its scanned body (`ecorche`); its heads are also in `male_medium_humanoid_m` |

A group is one clothing size (docs/design.md, Groups). The `_m` groups are made by hand, below; `_s` and `_l` are made from them, garments included, by `./run sliders size` (docs/formats/sliders.md): every body and garment moves by its own weight key to MakeHuman's weight -0.75 or 0.75, and the weight slider covers the next stretch, so neighbouring sizes meet. Make them again after any change to the `_m` group:

```bash
for g in female male; do for s in s l; do
  ./run sliders size $s --group packs/core/groups/${g}_medium_humanoid_m --force
done; done
```

## How heads and bodies meet

Heads and bodies keep their own meshes, UVs and textures. They
meet at their group's neck contract, `reference/neck/mesh.glb` (docs/formats/neck_contract.md):
next to the seam, every head and body has its neck rebuilt as a band that passes through the
contract's rings and ends in its exact seam points, so any head of a group goes on any of its bodies.
The seam follows the jawline: just under the chin at the front, rising under the ears. A face texture
belongs to its own head, and a skin to its own body; the engine gives the body the
face's tone and continues its texture across the seam when it loads an NPC. Heads keep their own eyes. Heads and bodies do not cross between groups.

The bodies of `man` keep the clothes their source came with. Those of `female_medium_humanoid_m` and `male_medium_humanoid_m` have plain underwear painted on their skin, and wear garments (docs/formats/garments.md).

Rebuilding a contract changes the group's neck: every head and body must be fitted again.
Adding a head or body step by step: docs/agents/recover_head.md.

## male_medium_humanoid_m

One body, `young_man`, with the skins `young_man` and `darker_complexion` and a head for each, made with MPFB.
How it was made, command by command: docs/mpfb.md, "A man, in two complexions". See him with
`./run viewer --interior=testbed/interiors/people`, and his garments with `./run viewer --interior=testbed/interiors/wardrobe_male`.

| Name | Head | Body | Source |
| --- | --- | --- | --- |
| `young_man` | yes | yes | MPFB, all CC0 |
| `darker_complexion` | yes | | MPFB, all CC0 |
| `trekker`, `black_tee`, `bearded_black_tee`, `white_tee` | yes | | restore50's unrigged scans (the table of `man`, below) |

The last four are heads of `man`, recovered again onto this group's neck contract. `man`'s `eric` is not among them: this
group's seam sits lower on the neck, where his scan has a shirt collar.

```bash
G="--group packs/core/groups/male_medium_humanoid_m"
./run human_group head downloaded/casual_trekker/scene.gltf --name trekker $G
./run human_group head downloaded/casual_portrait_of_a_man_in_a_black_t-shirt/scene.gltf --name black_tee $G
./run human_group head downloaded/casual_portrait_in_black_t-shirt/scene.gltf --name bearded_black_tee $G
./run human_group head downloaded/casual_portrait_in_a_white_t-shirt/scene.gltf --name white_tee $G
```

His chest at rest is MakeHuman's lifted a little and smoothed into the ribs (`CHEST` in `tools/importers/sliders.py`); the
men's groups have no `breasts` slider. After importing his body again, and before his garments: `./run sliders bake $G`.
Then import the garments, and make `_s` and `_l` again.

His garments are nineteen of the woman's, hung on his own base mesh: `boho_tunic`, `hooded_jacket`, `knitted_sweater`, `loose_t_shirt`, `shirt`, `sweater`, `t_shirt`, `viking_tunic`, `cargo_pants`, `jeans`, `leather_pants`, `trousers`, `wool_pants`, `loose_shorts`, `shorts`, `cloth_shoes`, `medieval_boots`, `sneakers` and `viking_boots`. Sources, authors and licences are those of the woman's library, below. To import them, run the woman's `g` lines for these names with `--group male_medium_humanoid_m` in place of hers.

## female_medium_humanoid_m

Made with MPFB from MakeHuman's base mesh (docs/mpfb.md), with its own neck contract, skeleton, face
shapes and animations. See it with `./run viewer --interior=testbed/interiors/female_medium_humanoid_m`.

| Name | Head | Body | Source |
| --- | --- | --- | --- |
| `young_human` | yes | yes | MPFB, all CC0. The body has no clothes of its own; plain underwear is painted on its skins, and the mesh is smoothed under it (docs/mpfb.md). Also the source of the neck contract. |
| `carla` | yes | | Renderpeople, Carla Rigged 001 |
| `claudia` | yes | | Renderpeople, Claudia Rigged 002 |

`skins/darker_complexion` is a second skin for the body of `young_human`, from a second MPFB export that
differs only in its skin. An NPC wears it with `skin: darker_complexion`.

### The garment library

All made for the body of `young_human`, from MakeHuman's [asset packs](https://static.makehumancommunity.org/assets/assetpacks.html), without Blender (docs/formats/garments.md). Each garment's `provenance.yaml` has its source and licence. CC-BY asks that its author is named wherever the game is shared.

| Garment | Slots | Look | Author | Licence | MakeHuman pack |
| --- | --- | --- | --- | --- | --- |
| `bodice` | torso | `bodice` | MargaretToigo | CC0-1.0 | shirts01 |
| `boho_tunic` | torso, both arms and forearms | `black_boho_tunic` | Elvaerwyn | CC-BY-4.0 | shirts02 |
| `camisole` | torso | `camisole` | MargaretToigo | CC0-1.0 | shirts01 |
| `cardigan` | torso, both arms and forearms | `lusekofta` | Mindfront | CC-BY-4.0 | shirts02 |
| `crop_top` | torso | `star_crop_top` | wolgade | CC0-1.0 | underwear01 |
| `halter_top` | torso | `pink_halter_top` | MargaretToigo | CC0-1.0 | shirts01 |
| `hooded_jacket` | torso, both arms and forearms | `navy_hooded_jacket` | Elvaerwyn | CC-BY-4.0 | shirts02 |
| `knitted_sweater` | torso, both arms and forearms | `grey_knitted_sweater` | Mindfront | CC-BY-4.0 | shirts02 |
| `lace_up_blouse` | torso, both arms and forearms | `white_lace_up_blouse` | punkduck | CC-BY-4.0 | shirts02 |
| `loose_t_shirt` | torso, both arms | `camouflage_t_shirt` | DredNicolson | CC-BY-4.0 | shirts03 |
| `peasant_blouse` | torso, both arms | `peasant_blouse` | Elvaerwyn | CC-BY-4.0 | shirts03 |
| `puff_sleeve_top` | torso, both arms | `red_puff_sleeve_top` | punkduck | CC-BY-3.0 | shirts03 |
| `shirt` | torso, both arms and forearms | `black_shirt` | Elvaerwyn | CC-BY-4.0 | shirts02 |
| `sweater` | torso, both arms and forearms | `fisherman_sweater` | MargaretToigo | CC0-1.0 | shirts01 |
| `t_shirt` | torso, both arms | `basic_t_shirt` | MargaretToigo | CC0-1.0 | shirts01 |
| `tank_top` | torso | `giraffe_tank_top` | MargaretToigo | CC0-1.0 | shirts01 |
| `cargo_pants` | legs, thighs, waist | `black_cargo_pants` | Cortu | CC0-1.0 | pants01 |
| `harem_pants` | legs, thighs, waist | `flowered_harem_pants` | MargaretToigo | CC0-1.0 | pants01 |
| `jeans` | legs, thighs, waist | `grey_jeans` | Mindfront | CC-BY-4.0 | pants02 |
| `leather_pants` | legs, thighs, waist | `brown_leather_pants` | RehmanPolanski | CC0-1.0 | suits02 |
| `trousers` | legs, thighs, waist | `black_trousers` | Mindfront | CC-BY-4.0 | pants02 |
| `wool_pants` | legs, thighs, waist | `grey_wool_pants` | MargaretToigo | CC0-1.0 | pants01 |
| `loose_shorts` | thighs, waist | `blue_loose_shorts` | Mindfront | CC-BY-4.0 | pants03 |
| `shorts` | thighs, waist | `denim_shorts` | Cortu Johnstone | CC0-1.0 | pants01 |
| `ankle_boots` | feet | `white_ankle_boots` | MargaretToigo | CC0-1.0 | shoes01 |
| `ballet_flats` | feet | `black_ballet_flats` | MargaretToigo | CC0-1.0 | shoes01 |
| `cloth_shoes` | feet | `black_cloth_shoes` | MargaretToigo | CC0-1.0 | shoes01 |
| `medieval_boots` | feet | `brown_medieval_boots` | punkduck | CC-BY-4.0 | shoes03 |
| `oxford_shoes` | feet | `black_oxford_shoes` | Mindfront | CC-BY-4.0 | shoes02 |
| `sneakers` | feet | `red_sneakers` | culturalibre | CC-BY-4.0 | shoes02 |
| `biker_boots` | feet, legs | `black_biker_boots` | Mindfront | CC-BY-4.0 | shoes03 |
| `leather_boots` | feet, legs | `grey_leather_boots` | madmanny | CC-BY-4.0 | shoes03 |
| `viking_boots` | feet, legs | `viking_boots` | RehmanPolanski | CC0-1.0 | suits02 |
| `winter_boots` | feet, legs | `yellow_winter_boots` | punkduck | CC-BY-3.0 | shoes03 |
| `viking_tunic` | torso, both arms and forearms | `viking_tunic` | RehmanPolanski | CC0-1.0 | suits02 |

From MakeHuman's community collection (the number is for `./run makehuman get`). Several numbers make one garment:

| Garment | Slots | Look | Author | Licence | Number |
| --- | --- | --- | --- | --- | --- |
| `leather_armor` | torso | `brown_leather_armor` | MaciekG | CC-BY-4.0 | 1464 |
| `plain_leather_pants` | legs, thighs, waist | `leather` | MaciekG | CC-BY-4.0 | 1463 |
| `studded_boots` | feet | `brown_studded_boots` | MaciekG | CC-BY-4.0 | 1461 |
| `chainmail` | all nine | `steel_chainmail` | javherre | CC0-1.0 | 2015 |
| `sashed_tunic` | torso | `flowered_sashed_tunic` | DredNicolson | CC-BY-4.0 | 409 |
| `leather_vest` | torso | `black_leather_vest` | namuhekam | CC0-1.0 | 1849 |
| `goth_jacket` | torso, both arms | `black_goth_jacket` | o4saken | CC0-1.0 | 247 |
| `boho_pants` | legs, thighs, waist | `black_boho_pants` | Elvaerwyn | CC-BY-4.0 | 1809 |
| `pirate_boots` | feet, legs | `brown_pirate_boots` | grinsegold | CC0-1.0 | 211 |
| `hooded_cardigan` | torso, both arms and forearms | `purple_hooded_cardigan` | RadicalToast | CC0-1.0 | 674 |
| `tactical_vest` | torso, both arms | `green_tactical_vest` | MargaretToigo, Mindfront | CC-BY-4.0 | 1203, 847 |
| `motorcycle_jacket` | torso, both arms and forearms | `black_motorcycle_jacket` | punkduck | CC-BY-3.0 | 835 |
| `puffer_jacket` | torso, both arms and forearms | `purple_puffer_jacket` | Elvaerwyn | CC-BY-4.0 | 2091 |
| `duffle_coat` | torso, both arms and forearms, waist, thighs | `navy_duffle_coat` | Mindfront | CC-BY-4.0 | 861 |
| `uniform_jacket` | torso, both arms and forearms | `navy_uniform_jacket` | punkduck | CC-BY-3.0 | 629 |
| `cable_sweater` | torso, both arms and forearms | `red_cable_sweater` | Mindfront | CC-BY-4.0 | 661 |
| `turtleneck` | torso, both arms and forearms | `teal_turtleneck` | MargaretToigo | CC0-1.0 | 1104 |
| `shirt_and_tie` | torso, both arms and forearms | `black_shirt_and_tie` | Elvaerwyn | CC-BY-4.0 | 1799 |
| `polo_shirt` | torso, both arms | `grey_polo_shirt` | namuhekam | CC0-1.0 | 2909 |
| `jogging_shirt` | torso, both arms | `black_jogging_shirt` | joachip | CC0-1.0 | 3122 |
| `scrubs_top` | torso, both arms | `blue_scrubs_top` | WojackOWL | CC-BY-4.0 | 3646 |
| `scrubs_pants` | legs, thighs, waist | `blue_scrubs_pants` | WojackOWL | CC-BY-4.0 | 3647 |
| `uniform_pants` | legs, thighs, waist | `navy_uniform_pants` | punkduck | CC-BY-3.0 | 630 |
| `classic_jeans` | legs, thighs, waist | `dark_jeans` | punkduck | CC-BY-4.0 | 1655 |
| `casual_pants` | legs, thighs, waist | `flowered_casual_pants` | green_tomato | CC0-1.0 | 3244 |
| `work_pants` | legs, thighs, waist | `grey_work_pants` | Elvaerwyn | CC-BY-4.0 | 1959 |
| `puffer_pants` | legs, thighs, waist | `teal_puffer_pants` | Elvaerwyn | CC-BY-4.0 | 2092 |
| `coveralls` | all but feet | `navy_coveralls` | Elvaerwyn | CC-BY-4.0 | 2698 |
| `double_breasted_suit` | all but feet | `grey_double_breasted_suit` | MargaretToigo | CC0-1.0 | 1742 |
| `combat_boots` | feet, legs | `black_combat_boots` | learning | CC0-1.0 | 11 |
| `topboots` | feet, legs | `black_topboots` | learning | CC0-1.0 | 130 |
| `riding_boots` | feet, legs | `black_riding_boots` | punkduck | CC-BY-4.0 | 1566 |
| `fur_boots` | feet, legs | `brown_fur_boots` | Umongus | CC-BY-4.0 | 3633 |
| `loafers` | feet | `beige_loafers` | MargaretToigo | CC0-1.0 | 1741 |
| `monk_strap_shoes` | feet | `black_monk_strap_shoes` | Mindfront | CC-BY-4.0 | 621 |
| `running_shoes` | feet | `black_running_shoes` | punkduck | CC-BY-3.0 | 570 |
| `tennis_shoes` | feet | `white_tennis_shoes` | punkduck | CC-BY-3.0 | 748 |

They were picked to stand off the body and keep their shape. Skin-tight clothes are left for overlays, and robes, long skirts and wide flares for drapes (TODO.md). The sweater reached over the hips; it is cut to end at the waist. Anything worn at the waist goes with any top, but close-fitting pairs touch: the `bodice` clips a little with every pair of trousers, and `harem_pants` with ankle-high shoes. Belts push through tops: `uniform_pants` goes with `uniform_jacket`, and `trousers` with untucked tops. The painted underwear shows in the necklines of `boho_tunic` and `goth_jacket`.

### Rebuild

`created/female_base.glb` and `created/female_darker_complexion.glb` are the exports from Blender; they are not in the repository.
Download the other models' glTF from Sketchfab into `downloaded/<folder>/` (the folder names below are Sketchfab's), and unpack
the MakeHuman packs named in the table above into `downloaded/makehuman/<pack>/`, then:

```bash
./run mpfb created/female_base.glb --pack packs/core --group female_medium_humanoid_m --name young_human --overwrite
./run mpfb created/female_darker_complexion.glb --pack packs/core --group female_medium_humanoid_m --name darker_complexion --only skin
./run human_group head downloaded/carla_rigged_001_-_rigged_3d_business_women/scene.gltf --bonemap renderpeople --name carla
./run human_group head downloaded/claudia_rigged_002_-_3d_rigged_business_women/scene.gltf --bonemap renderpeople --name claudia
```

The garments:

```bash
M=downloaded/makehuman
g() { p=$1 n=$2 s=$3 k=$4 l=$5 a=$6 c=$7; shift 7
  ./run garment "$@" --pack packs/core --group female_medium_humanoid_m --name $n --slots $s --look $k --label "$l" --author "$a" --licence $c \
    --url https://static.makehumancommunity.org/assets/assetpacks/$p.html --overwrite; }
g shirts01 bodice torso bodice "Bodice" "MargaretToigo" CC0-1.0 $M/shirts01/clothes/toigo_bodice-style_top/*.mhclo
g shirts02 boho_tunic torso,left_arm,right_arm,left_forearm,right_forearm black_boho_tunic "Black Boho Tunic" "Elvaerwyn" CC-BY-4.0 $M/shirts02/clothes/elvs_male_boho_top1/*.mhclo
g shirts01 camisole torso camisole "Camisole" "MargaretToigo" CC0-1.0 $M/shirts01/clothes/toigo_camisole_top/*.mhclo
g shirts02 cardigan torso,left_arm,right_arm,left_forearm,right_forearm lusekofta "Lusekofta" "Mindfront" CC-BY-4.0 $M/shirts02/clothes/mindfront_lusekofta/*.mhclo
g underwear01 crop_top torso star_crop_top "Star Crop Top" "wolgade" CC0-1.0 $M/underwear01/clothes/wolgade_female_top_01/*.mhclo
g shirts01 halter_top torso pink_halter_top "Pink Halter Top" "MargaretToigo" CC0-1.0 $M/shirts01/clothes/toigo_turtleneck_halter_top/*.mhclo
g shirts02 hooded_jacket torso,left_arm,right_arm,left_forearm,right_forearm navy_hooded_jacket "Navy Hooded Jacket" "Elvaerwyn" CC-BY-4.0 $M/shirts02/clothes/elvs_hooded_sweat_jacket1/*.mhclo
g shirts02 knitted_sweater torso,left_arm,right_arm,left_forearm,right_forearm grey_knitted_sweater "Grey Knitted Sweater" "Mindfront" CC-BY-4.0 $M/shirts02/clothes/mindfront_knitted_sweater_01/*.mhclo
g shirts02 lace_up_blouse torso,left_arm,right_arm,left_forearm,right_forearm white_lace_up_blouse "White Lace-up Blouse" "punkduck" CC-BY-4.0 $M/shirts02/clothes/punkduck_lace_up_blouse/*.mhclo
g shirts03 loose_t_shirt torso,left_arm,right_arm camouflage_t_shirt "Camouflage T-Shirt" "DredNicolson" CC-BY-4.0 $M/shirts03/clothes/drednicolson_short-tail_camo_tee/*.mhclo
g shirts03 peasant_blouse torso,left_arm,right_arm peasant_blouse "Peasant Blouse" "Elvaerwyn" CC-BY-4.0 $M/shirts03/clothes/elvs_ruffle_sleeve_peasant_blouse_1/*.mhclo
g shirts03 puff_sleeve_top torso,left_arm,right_arm red_puff_sleeve_top "Red Puff Sleeve Top" "punkduck" CC-BY-3.0 $M/shirts03/clothes/punkduck_retro_top/*.mhclo
g shirts02 shirt torso,left_arm,right_arm,left_forearm,right_forearm black_shirt "Black Shirt" "Elvaerwyn" CC-BY-4.0 $M/shirts02/clothes/elvs_male_shirt_untucked_bd1/*.mhclo
g shirts01 sweater torso,left_arm,right_arm,left_forearm,right_forearm fisherman_sweater "Fisherman Sweater" "MargaretToigo" CC0-1.0 $M/shirts01/clothes/toigo_fisherman_sweater/*.mhclo --shorten 0.107
g shirts01 t_shirt torso,left_arm,right_arm basic_t_shirt "Basic T-Shirt" "MargaretToigo" CC0-1.0 $M/shirts01/clothes/toigo_basic_tucked_t-shirt/*.mhclo
g shirts01 tank_top torso giraffe_tank_top "Giraffe Tank Top" "MargaretToigo" CC0-1.0 $M/shirts01/clothes/toigo_keyhole_tank_top/*.mhclo
g pants01 cargo_pants legs,thighs,waist black_cargo_pants "Black Cargo Pants" "Cortu" CC0-1.0 $M/pants01/clothes/cortu_cargo_pants/*.mhclo
g pants01 harem_pants legs,thighs,waist flowered_harem_pants "Flowered Harem Pants" "MargaretToigo" CC0-1.0 $M/pants01/clothes/toigo_harem_pants/*.mhclo
g pants02 jeans legs,thighs,waist grey_jeans "Grey Jeans" "Mindfront" CC-BY-4.0 $M/pants02/clothes/mindfront_male_trousers_1/*.mhclo
g suits02 leather_pants legs,thighs,waist brown_leather_pants "Brown Leather Pants" "RehmanPolanski" CC0-1.0 $M/suits02/clothes/rehmanpolanski_viking_pants/*.mhclo
g pants02 trousers legs,thighs,waist black_trousers "Black Trousers" "Mindfront" CC-BY-4.0 $M/pants02/clothes/mindfront_male_trousers_2/*.mhclo
g pants01 wool_pants legs,thighs,waist grey_wool_pants "Grey Wool Pants" "MargaretToigo" CC0-1.0 $M/pants01/clothes/toigo_wool_pants/*.mhclo
g pants03 loose_shorts thighs,waist blue_loose_shorts "Blue Loose Shorts" "Mindfront" CC-BY-4.0 $M/pants03/clothes/mindfront_male_swimming_trunks_01/*.mhclo
g pants01 shorts thighs,waist denim_shorts "Denim Shorts" "Cortu Johnstone" CC0-1.0 $M/pants01/clothes/cortu_jeans_shorts/*.mhclo
g shoes01 ankle_boots feet white_ankle_boots "White Ankle Boots" "MargaretToigo" CC0-1.0 $M/shoes01/clothes/toigo_ankle_boots_female/*.mhclo
g shoes01 ballet_flats feet black_ballet_flats "Black Ballet Flats" "MargaretToigo" CC0-1.0 $M/shoes01/clothes/toigo_ballet_flats/*.mhclo
g shoes01 cloth_shoes feet black_cloth_shoes "Black Cloth Shoes" "MargaretToigo" CC0-1.0 $M/shoes01/clothes/toigo_mj_cloth_shoes/*.mhclo
g shoes03 medieval_boots feet brown_medieval_boots "Brown Medieval Boots" "punkduck" CC-BY-4.0 $M/shoes03/clothes/punkduck_medieval_boots/*.mhclo
g shoes02 oxford_shoes feet black_oxford_shoes "Black Oxford Shoes" "Mindfront" CC-BY-4.0 $M/shoes02/clothes/mindfront_shoes_oxford_female/*.mhclo
g shoes02 sneakers feet red_sneakers "Red Sneakers" "culturalibre" CC-BY-4.0 $M/shoes02/clothes/culturalibre_sneakers/*.mhclo
g shoes03 biker_boots feet,legs black_biker_boots "Black Biker Boots" "Mindfront" CC-BY-4.0 $M/shoes03/clothes/mindfront_shoes_biker_boots_female/*.mhclo
g shoes03 leather_boots feet,legs grey_leather_boots "Grey Leather Boots" "madmanny" CC-BY-4.0 $M/shoes03/clothes/madmanny_tight_leather_boots/*.mhclo
g suits02 viking_boots feet,legs viking_boots "Viking Boots" "RehmanPolanski" CC0-1.0 $M/suits02/clothes/rehmanpolanski_viking_boots/*.mhclo
g shoes03 winter_boots feet,legs yellow_winter_boots "Yellow Winter Boots" "punkduck" CC-BY-3.0 $M/shoes03/clothes/punkduck_winter_boots/*.mhclo
g suits02 viking_tunic torso,left_arm,right_arm,left_forearm,right_forearm viking_tunic "Viking Tunic" "RehmanPolanski" CC0-1.0 $M/suits02/clothes/rehmanpolanski_viking_tunic/*.mhclo
```

The garments with numbers, and the painted underwear:

```bash
./run makehuman get 1464 1463 1461 248 251 144 145 2015 2017 409 1849 247 1809 211 1203 674 847 835 2091 861 629 661 1104 1799 2909 3122 3646 3647 630 1655 3244 1959 2092 2698 1739 1742 11 130 1566 3633 1741 621 570 748 3006
T=torso,left_arm,right_arm,left_forearm,right_forearm S=torso,left_arm,right_arm L=waist,thighs,legs
c() { n=$1 s=$2 k=$3 l=$4; shift 4; f=(); o=()
  for i; do case $i in --texture=*) o=(--texture $M/community/${last}_*/${i#*=});; *) f+=($M/community/${i}_*/*.mhclo); last=$i;; esac; done
  ./run garment "${f[@]}" --pack packs/core --group female_medium_humanoid_m --name $n --slots $s --look $k --label "$l" "${o[@]}" --overwrite; }
c leather_armor torso brown_leather_armor "Leather Armour" 1464
c plain_leather_pants $L leather "Plain Leather Pants" 1463
c studded_boots feet brown_studded_boots "Studded Boots" 1461
c chainmail $T,$L,feet steel_chainmail "Chainmail" 2015
c sashed_tunic torso flowered_sashed_tunic "Sashed Tunic" 409
c leather_vest torso black_leather_vest "Leather Vest" 1849 --texture=Vest_Base_Color.png
c goth_jacket $S black_goth_jacket "Goth Jacket" 247
c boho_pants $L black_boho_pants "Boho Pants" 1809
c pirate_boots feet,legs brown_pirate_boots "Pirate Boots" 211
c hooded_cardigan $T purple_hooded_cardigan "Hooded Cardigan" 674
c tactical_vest $S green_tactical_vest "Tactical Vest with T-Shirt" 1203 847
c motorcycle_jacket $T black_motorcycle_jacket "Motorcycle Jacket" 835
c puffer_jacket $T purple_puffer_jacket "Puffer Jacket" 2091
c duffle_coat $T,waist,thighs navy_duffle_coat "Duffle Coat" 861
c uniform_jacket $T navy_uniform_jacket "Uniform Jacket" 629
c cable_sweater $T red_cable_sweater "Cable Sweater" 661
c turtleneck $T teal_turtleneck "Turtleneck" 1104
c shirt_and_tie $T black_shirt_and_tie "Shirt and Tie" 1799
c polo_shirt $S grey_polo_shirt "Polo Shirt" 2909
c jogging_shirt $S black_jogging_shirt "Jogging Shirt" 3122
c scrubs_top $S blue_scrubs_top "Scrubs Top" 3646
c scrubs_pants $L blue_scrubs_pants "Scrubs Pants" 3647
c uniform_pants $L navy_uniform_pants "Uniform Pants" 630
c classic_jeans $L dark_jeans "Dark Jeans" 1655
c casual_pants $L flowered_casual_pants "Flowered Pants" 3244
c work_pants $L grey_work_pants "Work Pants" 1959
c puffer_pants $L teal_puffer_pants "Puffer Pants" 2092
c coveralls $T,$L navy_coveralls "Coveralls" 2698
c double_breasted_suit $T,$L grey_double_breasted_suit "Double-breasted Suit" 1742
c combat_boots feet,legs black_combat_boots "Combat Boots" 11
c topboots feet,legs black_topboots "Topboots" 130
c riding_boots feet,legs black_riding_boots "Riding Boots" 1566
c fur_boots feet,legs brown_fur_boots "Fur Boots" 3633
c loafers feet beige_loafers "Loafers" 1741
c monk_strap_shoes feet black_monk_strap_shoes "Monk Strap Shoes" 621
c running_shoes feet black_running_shoes "Running Shoes" 570
c tennis_shoes feet white_tennis_shoes "Tennis Shoes" 748
K=packs/core/groups/female_medium_humanoid_m
./run paint_skin $K/skins/darker_complexion.png $M/community/3006_sports_bra/*.mhclo $M/pants01/clothes/cortu_jeans_shorts/*.mhclo --body $K/bodies/young_human
./run paint_skin $K/skins/young_human.png $M/community/3006_sports_bra/*.mhclo $M/pants01/clothes/cortu_jeans_shorts/*.mhclo --body $K/bodies/young_human --smooth-chest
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
and weighted body: `young_human`'s for `female_medium_humanoid_m`, Eric's for `man`. `contract` writes it, and `body` and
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

`./run mpfb` makes both for a new group, with MakeHuman's own face shapes and body sliders. `man` keeps its starter sliders, `weight` and `nose_width`, made before the body sliders came from MakeHuman's targets: `seed` now needs a body with a `makehuman.glb`. Its face shapes:

```bash
G="--group packs/core/groups/man"
./run expressions seed $G         # once: the face shapes, from ICT-FaceKit
./run sliders refresh $G
```

`animations/face/` holds the facial clips, which play on any head (docs/formats/face_clips.md).
`talk_test` is a line spoken by espeak-ng and lip-synced by Rhubarb (`./run lipsync`).

## Credits

`young_human` is CC0; all other character assets are CC-BY 4.0. The face shapes of `man` are MIT (the ICT Face Model Light,
Copyright (c) 2020 USC Institute for Creative Technologies; the licence is in its
`expressions/ICT-FaceKit.LICENSE.txt`), those of `female_medium_humanoid_m` CC0; the animations are CC0 (Universal Animation Library 1 and 2 by Quaternius, credited with thanks though not required). Each folder's `provenance.yaml` records the source and the
changes made.

- This work is based on "Carla Rigged 001 - Rigged 3D Business Women" (https://sketchfab.com/3d-models/carla-rigged-001-rigged-3d-business-women-acf520f450d14dd799f98a6fede3edf5) by Renderpeople (https://sketchfab.com/renderpeople) licensed under CC-BY-4.0 (http://creativecommons.org/licenses/by/4.0/)
- This work is based on "Claudia Rigged 002 - 3D Rigged Business Women" (https://sketchfab.com/3d-models/claudia-rigged-002-3d-rigged-business-women-c659bd0accab47c6bbe390cf822a2b92) by Renderpeople (https://sketchfab.com/renderpeople) licensed under CC-BY-4.0 (http://creativecommons.org/licenses/by/4.0/)
- This work is based on "Ecorche - Body" (https://sketchfab.com/3d-models/ecorche-body-c1e6dec953b64c66bde06d90f7664428) by VeryCrunchyTaco (https://sketchfab.com/VeryCrunchyTaco) licensed under CC-BY-4.0 (http://creativecommons.org/licenses/by/4.0/)
- This work is based on "Eric Rigged 001 - Rigged 3D Business Man" (https://sketchfab.com/3d-models/eric-rigged-001-rigged-3d-business-man-a46bc9f67aaa415bb4f3241eef900e7f) by Renderpeople (https://sketchfab.com/renderpeople) licensed under CC-BY-4.0 (http://creativecommons.org/licenses/by/4.0/)
- This work is based on "Casual Trekker" (https://sketchfab.com/3d-models/casual-trekker-dc0371679e0b4d2c92662a0e1ec6600a) by restore50 (https://sketchfab.com/restore50) licensed under CC-BY-4.0 (http://creativecommons.org/licenses/by/4.0/)
- This work is based on "Casual Portrait Of A Man In A Black T-Shirt" (https://sketchfab.com/3d-models/casual-portrait-of-a-man-in-a-black-t-shirt-dd550cb5a06a4c4d8c5655a288914030) by restore50 (https://sketchfab.com/restore50) licensed under CC-BY-4.0 (http://creativecommons.org/licenses/by/4.0/)
- This work is based on "Casual Portrait In Black T-Shirt" (https://sketchfab.com/3d-models/casual-portrait-in-black-t-shirt-d5ca4924d52f43a4b013a9a8a32bcca4) by restore50 (https://sketchfab.com/restore50) licensed under CC-BY-4.0 (http://creativecommons.org/licenses/by/4.0/)
- This work is based on "Casual Portrait In A White T-Shirt" (https://sketchfab.com/3d-models/casual-portrait-in-a-white-t-shirt-1892c624b9c84cca83e306e60d44b3c6) by restore50 (https://sketchfab.com/restore50) licensed under CC-BY-4.0 (http://creativecommons.org/licenses/by/4.0/)
