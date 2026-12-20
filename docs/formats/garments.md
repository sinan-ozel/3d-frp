# What characters wear: overlays, garments and drapes

**Garments and overlays are built. Drapes are planned.**

## Three kinds

| Path | Name | How | For | Status |
| --- | --- | --- | --- | --- |
| **A** | **overlay** | Painted onto the skin. No mesh of its own. | Skin-tight things: leggings, tights, body paint, tattoos | built |
| **B** | **garment** | A mesh on the group's skeleton. The engine leaves out the body's triangles under it. | Most clothes and armour | built |
| **C** | **drape** | Moves by simulation and collides with the body. | Cloaks, capes, long skirts | later |

These are kinds, not layers: no kind goes over or under another by rule. A character can wear a drape skirt with an overlay top and shoes, or a drape top and skirt with no garment at all.

The problem garments solve is **clipping**: skin poking through cloth, because the two move by slightly different amounts when the body bends or a slider changes.

## Slots

A slot is a place on the body. There are nine:

| Slot | What it covers |
| --- | --- |
| `feet` | the feet |
| `legs` | the lower legs, from knee to ankle |
| `thighs` | the upper legs |
| `waist` | the hips |
| `torso` | the chest and belly, without the arms |
| `left_arm`, `right_arm` | the upper arms, from shoulder to elbow |
| `left_forearm`, `right_forearm` | the forearms, from elbow to wrist |

Left and right are the character's own. They are separate on purpose, so that a single sleeve or bracer can be worn on one arm.

A garment occupies one or more. Pants take `legs`, `thighs` and `waist`; shorts take `thighs` and `waist`; a sleeveless top takes `torso`, a T-shirt `torso`, `left_arm` and `right_arm`, and a sweater the forearms as well.

**One slot, one garment.** While a slot is occupied, nothing else can be equipped in it. The garment there has to be taken off first. An NPC file that puts two garments in one slot is an error that names both. This is how clipping between clothes is prevented: two meshes never share a place.

**There are no layers, on purpose.** Tall boots and pants cannot be combined from two garments. Whoever wants that look makes one garment, "tall boots with pants", that occupies all four slots. The same goes for a jacket over a shirt. That is why the word is garment: it is everything worn in its slots, made to fit together.

Slots do not say which skin is hidden. That is worked out from the garment's shape, so a top that shows the belly and one that covers it both take `torso`.

### Who defines the slots

Slot names are reserved words, and each group has one list of them. The nine above are the default. A group with another body lists its own in `<group>/slots.yaml`, which replaces the default:

```yaml
# a group of snake people
- torso
- waist
- tail
```

A garment that names a slot its group does not have is an error, so a typing mistake such as `thigh` does not quietly become a new slot. Packs that add garments to another pack's group use that group's list. `./run packcheck` and the viewer both check this.

### Slots and the other kinds

- Garments and drapes (planned) share the slots, since both are meshes and could clip. A cloak worn over a top will need a slot of its own, such as `back`.
- Overlays have the same slots, counted separately: an overlay has no mesh, so it cannot clip, and leggings can be worn under shorts or a tunic. Two overlays cannot share a slot.

## Files

```text
<group>/garments/jeans/
├── mesh.glb                  one mesh, shared by every look
├── garment.yaml              its slots
├── textures/
│   ├── blue_jeans.png
│   ├── blue_jeans.normal.png      optional, found by its name
│   └── black_jeans.png
├── blue_jeans.yaml           a look: one way to wear this mesh
├── black_jeans.yaml
└── provenance.yaml           who made it, and the licence
```

```yaml
# garment.yaml
slots: [legs, thighs, waist]
```

```yaml
# blue_jeans.yaml
label: Blue Jeans
texture: blue_jeans.png
```

To add a look, add a texture and a `.yaml` file. No command is needed. `garment` and `provenance` cannot be names of looks.

`garment.yaml` can also say that the garment widens more, or less, than the skin under it as a slider moves. It is a last resort, for a garment that still looks too tight or too loose at a slider's ends:

```yaml
# garment.yaml
slots: [torso, waist]
slider_multiplier:
  weight: { x: 1.1 }      # sideways, 10% more than the skin; both ends of the slider
  breasts: { x: 1.1 }
```

Only `x`, across the body, can be given. The cloth is hung over the body again afterwards, so a number below 1 never pushes it into the skin. It takes effect when the garment is fitted again (`./run sliders refresh`).

### Swinging with the body

Breasts and buttocks swing as the body moves ([sliders.md](sliders.md), Swing). A garment does not, unless its `garment.yaml` says so:

```yaml
slots: [torso]
swing: true       # default: false
```

With `swing: true` the cloth follows the soft bones with the weights it already has. Without it, the garment holds still every soft bone it lies on, skin and all, as otherwise the skin would swing through the cloth. So under trousers the buttocks do not swing, and with a top that swings above them, the breasts do. If two garments lie on the same bone, both must swing. Only `crop_top` does today. It needs no new fitting: change the line and the viewer reloads.

## Overlays

An overlay is a texture laid out like the group's skin, drawn over the body. It has no mesh, so it bends, stretches and follows every slider exactly as the skin does, and nothing can poke through it. Parts of it can be see-through: where its texture is clear, the skin shows; where it is half clear, as in tights, the skin shows dimmed.

```text
<group>/overlays/leggings/
├── overlay.yaml               its slots
├── textures/
│   ├── black_leggings.png     RGBA, the size and layout of the group's skins
│   ├── black_leggings.normal.png   optional: knit, seams
│   └── navy_leggings.png
├── black_leggings.yaml        a look, as for garments
├── navy_leggings.yaml
└── provenance.yaml
```

```yaml
# overlay.yaml
slots: [legs, thighs, waist]
```

Looks are as for garments: a `.yaml` file with `label` and `texture`. In an NPC file an overlay is listed with the garments (below). Overlays are drawn in the order listed, a later one over an earlier one.

**Making one.** Any picture painted over a copy of the group's skin (`skins/<name>.png`) works: paint, keep the layout, make the rest transparent. For a band of the body in one colour, a tool does it for every group at once, each from its own body:

```bash
./run overlay band packs/core/groups/*_medium_humanoid_? leggings black_leggings --color 1d1d22 --slots legs thighs waist
./run overlay band packs/core/groups/*_medium_humanoid_? tights black_tights --to sole --color 141416 --opacity 0.55 --slots feet legs thighs waist
```

`--from` and `--to` name heights from the bones: `waist` (just below the navel), `hips`, `knee`, `ankle`, and `sole` (feet included). Arms are never painted, though the hands hang below the waist. `--slots` is needed the first time, when `overlay.yaml` is written. The slots belong to the overlay, not the look, so leggings (to the ankle) and tights (feet too, so the `feet` slot as well) are two overlays.

The texture belongs to the group's body: men and women have different layouts, so each group has its own. `./run sliders size` copies them into `_s` and `_l`, whose layout is the same.

**Limits.**
- It is paint: no thickness, no folds, and the outline of the body shows as it is. For tight clothes this is right.
- It covers the body only, not the head.
- It shades like cloth (duller than skin), but a pass is drawn per overlay: a few per NPC.

Drapes will go in `<group>/drapes/`.

## In an NPC file

```yaml
initial_outfit:
  - jeans/blue_jeans
  - crop_top/star_crop_top
```

Overlays go in the same list:

```yaml
initial_outfit:
  - tights/black_tights
  - loose_shorts/blue_loose_shorts
```

A name such as `jeans` can be used only once among a group's overlays and garments (and, later, drapes).

## Making a garment

### From a MakeHuman download

No Blender is needed. MakeHuman's community collection has about 1,360 pieces of clothing. Find one by words in its title, and download it by its number:

```bash
./run makehuman find leather
./run makehuman get 1464
./run garment downloaded/makehuman/community/1464_leather_armor/*.mhclo \
    --pack packs/core --group female_medium_humanoid_m --name leather_armor --slots torso \
    --look brown_leather_armor --label "Leather Armour"
```

The author, the licence and the source come with the download. About 300 of these are also in the [asset packs](https://static.makehumancommunity.org/assets/assetpacks.html), with pictures. Unpack one into `downloaded/`: each garment is a folder with an `.mhclo` file. Keep its files together, and give the credits yourself:

```bash
./run garment downloaded/makehuman/pants01/clothes/toigo_wool_pants/toigo_wool_pants.mhclo \
    --pack packs/core --group female_medium_humanoid_m --name wool_pants --slots legs,thighs,waist \
    --look grey_wool_pants --label "Grey Wool Pants" --author MargaretToigo --licence CC0-1.0 \
    --url https://static.makehumancommunity.org/assets/assetpacks/pants01.html
```

It takes a few seconds, and says at the end how to wear it.

- **Which garments.** Only those that stand off the body and keep their shape: shirts, trousers, boots, armour. Leave skin-tight clothes to overlays, and robes, capes and long skirts to drapes. A garment can be shaped for men: it is fitted to the body.
- **Which slots.** Every slot the cloth covers. Ankle boots take `feet`; boots up the calf take `feet,legs`, so they go with shorts and not with trousers.
- **Several files make one garment.** That is how to make an outfit whose parts are only worn together: `./run garment tunic.mhclo pants.mhclo boots.mhclo --name forest_outfit ...`
- **Which body.** If the group has more than one, say which with `--body`.
- **It goes over another top.** An open jacket and the shirt under it are one garment: give both files. Check that the shirt does not show through.
- **No texture, or the wrong one.** Some downloads name a file they do not have. Pick one with `--texture FILE`.
- **Licence.** `./run makehuman` gives the one its author chose on the site. Otherwise, take it from the page you downloaded from, with the version the file gives, such as CC-BY-3.0. The command prints what the file says; old files often say AGPL3 because the tool that made them wrote that by itself. If they disagree in another way and you want to share your mod, ask the author or pick another garment.
- **`has no makehuman.glb`.** The body was exported without the points clothes hang on. Export it again with `Apply Modifiers` off (docs/mpfb.md), and import it again.

### From Blender

For clothes you made or changed yourself.

1. In Blender, open the person whose body the group has (docs/mpfb.md) and load the garment with `Clothes library`. Change nothing else: the shape has to be the same. `Apply Modifiers` can be on or off.
2. Export as in docs/mpfb.md.
3. Run:

```bash
./run garment created/person_in_jeans.glb --pack packs/core --group female_medium_humanoid_m --name jeans \
    --slots legs,thighs,waist --look blue_jeans --label "Blue Jeans" --author "Who made it" --licence CC0-1.0
```

- If the person wears several things, pick one with `--part` and a piece of its name in Blender. Given several times, it makes one garment of several meshes, such as boots with pants.

### Either way

- A loose top can hang over trousers. A close-fitting one that reaches over the hips clips with whatever is worn at the `waist`: `--shorten 0.1` cuts 10 cm off its bottom.
- The pack can be your own mod, adding to a group another pack defines.
- A garment that exists is replaced only with `--overwrite`. Its other looks are kept.

## How it works

- **Same skeleton.** The garment is put on the group's skeleton with its own weights, so every animation moves it.
- **Cloth that hangs.** Cloth does not dip into the body's hollows. Where the skin dips (under the bust, the small of the back), the cloth is stretched across, up to 6 cm on the chest and belly and 1.5 to 2 cm where the limbs meet, so trousers do not bridge the crotch. Below a bulge of the torso, such as the bust, the cloth falls nearly straight down: per metre it falls, it comes back in by 15 cm at most. A garment hangs only from bulges it covers, so trousers do not hang from the bust. Cloth is never moved closer to the skin.
- **Same sliders.** Each point of the garment takes the movement of the skin under it, smoothed so the cloth keeps its shape rather than copying every bump of the skin. Then it is hung over the body at that slider again, so a fuller belly or bust lifts the cloth in front of it as a whole.
- **The same place as in MakeHuman.** Each point of a MakeHuman garment hangs on three points of MakeHuman's base mesh. A body made with MPFB keeps that mesh, in its own shape, in `bodies/<name>/makehuman.glb`, so the garment lands where Blender would put it.
- **Covered skin.** A point of skin is covered if the cloth is just over it, with each slider at 0, at 1 and at -1, and with all of them at 1 together and at -1 together. Covered triangles are left out when the NPC is built, except 1.2 cm along the garment's edges, and more where the cloth is loose, so no gap shows at a hem or in a neckline. Skin that the author of a MakeHuman garment hides, such as toes in a shoe, counts as covered too. That strip is moved inwards, at least 4 mm and as far as it takes to stay under the cloth.
- **Soles.** A shoe's sole reaches below the bare foot. Its depth is in the extras (`sole`, metres), and the engine raises the person by it, so they stand on the floor.
- The list of covered skin is in the extras of `mesh.glb`: `body`, `body_triangles`, `body_vertices`, `hidden` (one bit per triangle), `tuck` (one byte per vertex, in 0.1 mm) and, from a MakeHuman download, `given` (the author's hidden skin, one bit per vertex), all in base64.

The body files never change. `./run sliders refresh` and importing the body again with `./run mpfb --overwrite` fit its garments again.

## Limits

- **One body.** A garment is fitted to one body of the group. On another, it can be worn, with a warning, but skin may show through. By design every body in a group has its clothing size (docs/design.md, Groups), so one fit is meant to serve them all; another size is another group.
- Sliders at once are tested together only all at 1 and all at -1, besides each at its ends.
- **High heels** stand on the floor, but the foot inside stays flat, so they look wrong. Use flat shoes.
- Looser garments, with cloth more than 3 cm from the skin, hide less skin.
