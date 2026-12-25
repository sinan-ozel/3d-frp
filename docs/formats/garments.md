# What characters wear: overlays and garments

**Both are built.** There is no third kind: a cloak, a cape or a long skirt is a garment whose cloth hangs (Hanging cloth, below).

## Two kinds

| Path | Name | How | For | Status |
| --- | --- | --- | --- | --- |
| **A** | **overlay** | Painted onto the skin. No mesh of its own. | Skin-tight things: leggings, tights, body paint, tattoos | built |
| **B** | **garment** | A mesh on the group's skeleton. The engine leaves out the body's triangles under it. | Most clothes and armour | built |

These are kinds, not layers: neither goes over or under the other by rule. A character can wear a garment skirt with an overlay top, or overlays alone.

The problem garments solve is **clipping**: skin poking through cloth, because the two move by slightly different amounts when the body bends or a slider changes.

## Slots

A slot is a place on the body. There are ten:

| Slot | What it covers |
| --- | --- |
| `feet` | the feet |
| `legs` | the lower legs, from knee to ankle |
| `thighs` | the upper legs |
| `waist` | the hips |
| `torso` | the chest and belly, without the arms |
| `left_arm`, `right_arm` | the upper arms, from shoulder to elbow |
| `left_forearm`, `right_forearm` | the forearms, from elbow to wrist |
| `coat` | over everything else: a long coat (below) |

Left and right are the character's own. They are separate on purpose, so that a single sleeve or bracer can be worn on one arm.

A garment occupies one or more. Pants take `legs`, `thighs` and `waist`; shorts take `thighs` and `waist`; a sleeveless top takes `torso`, a T-shirt `torso`, `left_arm` and `right_arm`, and a sweater the forearms as well.

**One slot, one garment.** While a slot is occupied, nothing else can be equipped in it. The garment there has to be taken off first. An NPC file that puts two garments in one slot is an error that names both. This is how clipping between clothes is prevented: two meshes never share a place.

**There are no layers, on purpose.** Tall boots and pants cannot be combined from two garments. Whoever wants that look makes one garment, "tall boots with pants", that occupies all four slots. The same goes for a jacket over a shirt. That is why the word is garment: it is everything worn in its slots, made to fit together.

**The one layer: `coat`.** A coat takes the slot `coat` alone, so it goes over whatever is worn in the others. It is fitted loose, 4 cm off the skin (2.5 on the arms), to leave room for a top, and its skirt hangs on chains (below, Hanging cloth), which the legs push but other clothes do not: what is under it must be tight, such as leggings, a tank top or slim trousers. A skirt on chains, a thick sweater or armour will come through it. An open front has no chain, and the engine joins the cloth only between chains that are next to each other (engine/adapter/DrapeCloth.cs), so the two edges part as the legs push them.

Slots do not say which skin is hidden. That is worked out from the garment's shape, so a top that shows the belly and one that covers it both take `torso`.

### Who defines the slots

Slot names are reserved words, and each group has one list of them. The ten above are the default. A group with another body lists its own in `<group>/slots.yaml`, which replaces the default:

```yaml
# a group of snake people
- torso
- waist
- tail
```

A garment that names a slot its group does not have is an error, so a typing mistake such as `thigh` does not quietly become a new slot. Packs that add garments to another pack's group use that group's list. `./run packcheck` and the viewer both check this.

### Slots and the other kinds

- Garments have the slots to themselves, since meshes could clip. A cloak worn over a top will need a slot of its own, such as `back`.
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

With `swing: true` the cloth follows the soft bones with the weights it already has. Without it, the garment holds still every soft bone it lies on, skin and all, as otherwise the skin would swing through the cloth. So under trousers the buttocks do not swing, and with a top that swings above them, the breasts do. If two garments lie on the same bone, both must swing. `crop_top`, `halter_top`, `camisole` and `corset_top` do today. It needs no new fitting: change the line and the viewer reloads.

### Garments that shape the body

A garment can change the body's shape while it is worn, and how its soft bones swing: a push-up, a corset that cinches the waist, a breastplate that flattens.

```yaml
shape: {breast_lift: 1.0, breast_closeness: 0.8, breasts: 0.25}   # added to the NPC's own sliders
soft:                                                # replaces the group's soft_bones.yaml values given
  LeftBreast: {frequency: 5.0, damping: 0.4, limit: 0.03}
  RightBreast: {frequency: 5.0, damping: 0.4, limit: 0.03}
```

- **`shape`** adds to the NPC's own slider values, within -1 to 1, on the body and on every garment that has the slider's keys, which every garment fitted since the slider was added does. The soft bones move with the skin as for any slider, so the swing pivots from where the breasts now sit. Two garments' values add up. Any slider can be named (`belly: -0.5` for a waist cinch). An NPC is built with its outfit, so a new outfit gives back her own shape.
- **The skin it hides** is worked out at the garment's own `shape` too, as well as at each slider's ends (`garment.shaped`, used by the fit): the skin must stay covered as the garment is always worn.
- **`soft`** changes the swing of the soft bones it names, for as long as the garment is worn; a value it leaves out stays the group's. A later garment's change to the same bone wins. A bone that a garment without `swing: true` holds still stays still.

`corset_top` (female S, M and L) is the first: a push-up, the breasts higher, closer and a little fuller, swinging less and faster. At `breast_lift` 0.6 alone the change hardly showed.

### Not for running

A long or narrow skirt says that it cannot be run in:

```yaml
slots: [waist, thighs, legs]
running: false    # default: true
```

Whoever wears it is meant to walk where they would run. The engine does not read it yet. `long_full_skirt` and `tiered_skirt` say so.

## Overlays

An overlay is a texture laid out like the group's skin, drawn over the body. It has no mesh, so it bends, stretches and follows every slider exactly as the skin does, and nothing can poke through it. Parts of it can be see-through: where its texture is clear, the skin shows; where it is half clear, as in tights, the skin shows dimmed.

```text
<group>/overlays/leggings/
├── overlay.yaml               its slots and opacity
├── textures/
│   ├── neutral.png            RGBA, light grey: worn in any colour of the palette
│   ├── black_leggings.png     RGBA, the size and layout of the group's skins
│   ├── black_leggings.normal.png   optional: knit, seams
│   └── navy_leggings.png
├── black_leggings.yaml        a look, as for garments
├── navy_leggings.yaml
└── provenance.yaml
```

```yaml
# overlay.yaml
slots: [feet, legs, thighs, waist]
opacity: 0.55          # default 1: how much of the skin the neutral picture hides
```

Looks are as for garments: a `.yaml` file with `label` and `texture`, worn as they are. In an NPC file an overlay is listed with the garments (below). Overlays are drawn in the order listed, a later one over an earlier one.

**Colour.** An overlay with `textures/neutral.png` can be worn in any colour of the palette, as hair is (docs/formats/hair.md, Colour): `leggings (navy)`. The engine multiplies the picture by the colour. The picture is light grey, **#F0F0F0** with the weave around it, so a colour shows at 0.94 of itself. Where it covers, it is not see-through; how much it hides is `opacity` in overlay.yaml, which an NPC file can change: `tights (tan, 40%)` lets more skin show than the tights' own 55%, `tights (black, 100%)` is opaque. The opacity is for colours only; a look keeps the see-through it was painted with.

The colours are in `<pack>/cloth_colours/<name>.yaml`, as hair colours are, one file each; a pack or a mod adds one by adding a file, and a name is in one pack only (the pack check says so):

```yaml
# packs/core/cloth_colours/navy.yaml
label: Navy
colour: "1c2442"
```

The core pack has 19: black, charcoal, grey, white, cream, navy, blue, teal, forest_green, olive, mustard, burgundy, red, pink, purple, brown, tan, nude_light and nude_dark; the last three are for tights. `./run viewer --interior=testbed/interiors/overlay_colours` shows them all on leggings, and tights at several opacities. Only overlays take colours so far; garments come in their looks.

**Making one.** Any picture painted over a copy of the group's skin (`skins/<name>.png`) works: paint, keep the layout, make the rest transparent. For a band of the body in one colour, a tool does it for every group at once, each from its own body:

```bash
./run overlay band packs/core/groups/*_medium_humanoid_? leggings black_leggings --color 1d1d22 --slots legs thighs waist
./run overlay band packs/core/groups/*_medium_humanoid_? tights black_tights --to sole --color 141416 --opacity 0.55 --slots feet legs thighs waist
```

The look `neutral` paints the neutral picture, without `--color`; its `--opacity` goes into overlay.yaml:

```bash
./run overlay band packs/core/groups/*_medium_humanoid_? tights neutral --to sole --opacity 0.55
```

**From a model of trousers.** `overlay project` takes the picture off a downloaded pair of tight trousers and lays it on each group's skin: leg by leg, by height (waist, crotch and hem matched) and by angle round the leg. The trousers' mesh itself is not used. `--turn 180` is for a model that faces away from the bodies; `--contrast` brings out seams and zips in a dark picture.

```bash
./run overlay project packs/core/groups/*_medium_humanoid_? zip_leggings black_leather_zip_leggings \
    --glb downloaded/clothes/leather_pants_with_zippers.glb --turn 180 --contrast 3 --to ankle \
    --label "Black Leather Leggings with Zips" --slots legs thighs waist --title "Leather Pants With Zippers" \
    --author DaaGHrii --licence CC-BY-4.0 --url https://sketchfab.com/3d-models/leather-pants-with-zippers-00fe265ebb7d4a808f493862cf8cf363
```

`--from` and `--to` name heights from the bones: `waist` (just below the navel), `hips`, `knee`, `ankle`, and `sole` (feet included). Arms are never painted, though the hands hang below the waist. `--slots` is needed the first time, when `overlay.yaml` is written. The slots belong to the overlay, not the look, so leggings (to the ankle) and tights (feet too, so the `feet` slot as well) are two overlays.

The texture belongs to the group's body: men and women have different layouts, so each group has its own. `./run sliders size` copies them into `_s` and `_l`, whose layout is the same.

**Limits.**
- It is paint: no thickness, no folds, and the outline of the body shows as it is. For tight clothes this is right.
- It covers the body only, not the head.
- It shades like cloth (duller than skin), but a pass is drawn per overlay: a few per NPC.


## In an NPC file

```yaml
initial_outfit:
  - jeans/blue_jeans
  - crop_top/star_crop_top
```

Overlays go in the same list, in a look or in a colour of the palette (with an opacity if wanted):

```yaml
initial_outfit:
  - tights/black_tights        # or: tights (black), tights (tan, 40%)
  - loose_shorts/blue_loose_shorts
```

A name such as `jeans` can be used only once among a group's overlays and garments.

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

- **Which garments.** Only those that stand off the body and keep their shape: shirts, trousers, boots, armour. Leave skin-tight clothes to overlays; robes, capes and long skirts hang (Hanging cloth, below). A garment can be shaped for men: it is fitted to the body.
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

### From an unrigged person

A person from Sketchfab whose clothes are meshes of their own (not a scan with the clothes fused to the skin) has a body under them. `--person` names the meshes of that skin (a regular expression), `--part` the clothes, as above:

```bash
./run garment downloaded/clothes/female_vampire_vivian.glb --pack packs/core --group female_medium_humanoid_m \
    --name corset_top --slots torso,left_arm,right_arm,left_forearm,right_forearm --look black_corset_top \
    --person Vivian_Vivian --part dress --shorten 0.155 \
    --author "Pseudonym (aromatic_gas)" --licence CC-BY-4.0 --url https://sketchfab.com/3d-models/female-vampire-vivian-886f9c79f62a42d480a7ad1c677c549e
```

How the cloth moves across (tools/importers/takeoff.py):

- Both bodies, theirs and the group's, are measured alike, slice by slice from the floor: how far the skin is from the middle, all the way round. The arms are left out: they are followed up from the fingertips until they meet the trunk at the armpits. Where the hands rest on the hips, the arms are where the trunk splits going up.
- Heights are matched at the feet, the waist (the shallowest front to back), the bust (the deepest) and the neck. Depth is used, not width, since arms hanging against the sides do not change it.
- Each point of the cloth keeps its height, its direction from the middle and its distance outside the skin, so it lies as far outside the group's body as it lay outside theirs.
- A sleeve (cloth nearest their arm's skin) keeps its share of the way from the shoulder joint to the fingertip, its direction round the arm and its distance outside it, and is laid on our arm, through the elbow and wrist. Their shoulder joint is on the middle line of their arm, as far out as ours for the chests' widths. The cloth goes over from the trunk's move to the arm's over 6 cm from the joint.
- It is then kept 3 mm out of the skin and weighted as the skin nearest it (a sleeve as its arm's only), and fitted as any garment.

Arms straight and out from the body (A pose) work best; a bent arm is taken as straight.

`--shorten` cuts the trunk's cloth only: a sleeve that hangs below the hem stays whole. `corset_top` (above) is the top of a dress, cut where its skirt begins.

### A garment alone

A garment downloaded with no body in it, such as a coat from Sketchfab, standing as worn (arms down and out):

```bash
./run garment downloaded/clothes/long_leather_coat.glb --loose --pack packs/core --group female_medium_humanoid_m \
    --name long_leather_coat --slots coat --look black_long_leather_coat --label "Black Long Leather Coat" --hang \
    --author sui --licence CC-BY-4.0 --url https://sketchfab.com/3d-models/long-leather-coat-764454f39058428aa156b12020df27d1
```

How it is put on (tools/importers/loose.py):

- It is scaled so the tops of its shoulders are at the body's, and centred on the body's chest.
- Its sleeves are found below the armpits, out beyond the trunk, and each is bent onto the arm: a point keeps its distance along the sleeve's middle line (from the shoulder joint, at the body's height) and its offset from it, and the line is laid from the body's shoulder joint through the elbow to the wrist. The shoulder eases from the coat's shape into the arm's over 6 cm.
- Every point is kept 4 cm off the skin (2.5 on the arms) as clothes under it lie: stretched over the hollows and hanging from the bust, as garment.py fits them.
- A sleeve is weighted as the skin of its arm, the rest as the skin of the trunk and legs.

`--facing` turns a model that does not face +Z. It suits coats and long jackets; a garment that has to lie on the skin is better from MakeHuman.

### Either way

- A loose top can hang over trousers. A close-fitting one that reaches over the hips clips with whatever is worn at the `waist`: `--shorten 0.1` cuts 10 cm off its bottom (not off the sleeves).
- The reverse: a top that ends above the trousers' waistband leaves a strip of skin. `--lengthen 0.03` draws its cloth down, the hem by 3 cm, less and less over the 15 cm above it (`LENGTHEN_REACH`), each point as far off the skin as before, so a turned-up hem keeps its fold (not the sleeves). Where the trousers stand further off the skin than the hem, the two meet in a slightly jagged line; a hem carried well below the waistband shows more of it. Done to two garments that were made already (`garment.lengthen` on their mesh.glb, then `garment.fit` again): male M's `t_shirt` (3 cm, over `jeans`) and `shirt_and_tie` (5 cm, over `trousers`).
- The pack can be your own mod, adding to a group another pack defines.
- A garment that exists is replaced only with `--overwrite`. Its other looks are kept.

## How it works

- **Same skeleton.** The garment is put on the group's skeleton with its own weights, so every animation moves it.
- **Cloth that hangs.** Cloth does not dip into the body's hollows. Where the skin dips (under the bust, the small of the back), the cloth is stretched across, up to 6 cm on the chest and belly and 1.5 to 2 cm where the limbs meet, so trousers do not bridge the crotch. Below a bulge of the torso, such as the bust, the cloth falls nearly straight down: per metre it falls, it comes back in by 15 cm at most. A garment hangs only from bulges it covers, so trousers do not hang from the bust. Cloth is never moved closer to the skin.
- **Same sliders.** Each point of the garment takes the movement of the skin under it, smoothed so the cloth keeps its shape rather than copying every bump of the skin. Then it is hung over the body at that slider again, so a fuller belly or bust lifts the cloth in front of it as a whole.
- **The same place as in MakeHuman.** Each point of a MakeHuman garment hangs on three points of MakeHuman's base mesh. A body made with MPFB keeps that mesh, in its own shape, in `bodies/<name>/makehuman.glb`, so the garment lands where Blender would put it.
- **Covered skin.** A point of skin is covered if the cloth is just over it, with each slider at 0, at 1 and at -1, and with all of them at 1 together and at -1 together. Covered triangles are left out when the NPC is built, except 1.2 cm along the garment's edges, and more where the cloth is loose, so no gap shows at a hem or in a neckline. Skin that the author of a MakeHuman garment hides, such as toes in a shoe, counts as covered too. That strip is moved inwards, at least 4 mm and as far as it takes to stay under the cloth.
- **Soles.** A shoe's sole reaches below the bare foot. Its depth is in the extras (`sole`, metres), and the engine raises the person by it, so they stand on the floor.
- The list of covered skin is in the extras of `mesh.glb`: `body`, `body_triangles`, `body_vertices`, `hidden` (one bit per triangle), `tuck` (one byte per vertex, in 0.1 mm) and, from a MakeHuman download, `given` (the author's hidden skin, one bit per vertex), all in base64. That list serves the body the garment was fitted to. On any other body of the group, or on that body once its mesh has changed, the engine works the same out when the NPC is loaded (`engine/adapter/CoverFit.cs`). It casts a ray along the skin's normal to the cloth at the same slider settings, and carries the author's hidden skin over from the fitted body by nearest point. That takes 0.5 to 1 s for each body and garment, once a session. It finds a little less than the import does (shorts 164 triangles against 240, a sweater 4221 against 4495), which is the safe side. `NPC_COVER_AT_LOAD=1` works it out on the fitted body too, to compare.

The body files never change. `./run sliders refresh` and importing the body again with `./run mpfb --overwrite` fit its garments again.

## Hanging cloth (an experiment)

**How a garment swings.** A long or full skirt fitted as a garment follows the thighs, so a stride splits it like trousers. `--hang` hangs it instead:

```bash
./run garment downloaded/makehuman/community/1727_long_full_skirt/skirt_full_long.mhclo --pack packs/core \
    --group female_medium_humanoid_m --name long_full_skirt --slots waist,thighs,legs \
    --look floral_long_full_skirt --label "Floral Long Full Skirt" --hang
```

- **Chains.** From 6 cm above the hip joints, the cloth is split by its angle round the body into 16 parts, and each gets a chain of bones from Hips down its middle to the hem, `Drape_<n>_a`, `_b`, ... about 10 cm each, six at most (tools/importers/drape.py). The cloth eases into them over 4 cm, so the waistband stays on the body; below, each vertex is on one bone of a chain, going over to the next only near the joint between them (and between two chains by its angle). No part of the garment is on the legs' bones: they push it, they do not carry it.
- **Cloth.** The engine adds the chains to the skeleton, as it does hair's, and moves their joints as one piece of cloth (engine/adapter/DrapeCloth.cs): a grid, rows down a chain and columns round the body. The top row stays on the hips; below, the points fall and swing, and are pulled back to where the cloth hangs at rest, turned as the hips turn about the upright (not as they lean). Each point keeps its distance to the one above and gets no further than its rest distance from its neighbours round the body, so pushing one chain pulls the next. Each frame is worked in steps of the same length, at least one, so the cloth moves with the body every frame. Capsules on the thighs (from 10% of the way down) and shins push out the points, the edges between them and the middles of the cells, straight out from the hips, level, to no nearer than they are at rest: cloth in front of a thigh goes forward, cloth beside it out to the side, and cloth that lies on a leg at rest is not pushed off it every step and pulled back. J (or `--stiff`) stops it, with the hair.
- **Heavier at the hips.** A point weighs 6 times the hem's on the row below the hips, less on each row down, so where two points are pulled together or a leg pushes them, the one lower down moves more. The points are also pulled back to where they hang 2 times as hard below the hips as the base rate, and 0.5 times at the hem, so the hem swings most.
- **Flare.** `flare: 0.015` in `garment.yaml` stands the cloth that far off the hips, in metres: its rest shape is widened straight out from the hips over the first two rows below the waistband, and the rows below hang as much further out. It is a fixed widening of the shape, as a frilly skirt stands off the body, not a push by the legs. `lace_ruffle_skirt` and `long_full_skirt` have 1.5 cm.
- **Narrow skirts.** On chains of 10 cm bones a pencil skirt opens at the front and the thigh comes through. `--hang knee` gives each chain joints only at the hips and, if the cloth goes more than 5 cm below them, the knees: the cloth over a thigh is one stiff panel, which the thigh swings out whole. `--bulge 0.015` first stands the cloth below the hips that much further out from the legs, growing over 12 cm from the hips down, so a small swing does not reach it. `pencil_skirt` and `asymmetrical_skirt` hang this way, and say `running: false`. A panel that long, pushed by a thigh, takes the hem round to one side; `hold: 4` in `pencil_skirt`'s garment.yaml pulls its cloth back to where it hangs four times as hard. The asymmetrical skirt, with a joint at the knee, swings off to one side with it, so it has none.
- **Skirts in layers.** A tiered skirt's frills stand up to 9 cm outside the middle of its cloth. `--hang outer` runs the chains down the skirt's outline instead, the outside of its tiers, never narrowing down a chain, so the tiers are carried as one skirt. `tiered_skirt` hangs this way, with `--bulge 0.03` and `hold: 4`: narrower than the long full skirt and with tiers that show every swing, it swung out to the side with a dancer's hips; held four times as hard, its hem stays under her.
- **Skin.** The cloth below the hips moves away from the legs, so no skin below the hip joints is hidden under it (`hangs_below` in the extras, also when the engine works the covered skin out).
- `./run viewer --interior=testbed/interiors/skirts` shows it standing, walking and jogging, next to the jeans skirt, a plain garment; behind, the skirts01 skirts walking: all five hang, the three minis on short chains.

What is wrong: where a thigh meets the hips, a stride still comes through the front of the cloth a little: the top row is held on the hips, and the cell below it can only move so far. A thigh raised high (jogging) comes through more. A skirt this long is not for running, so the plan is that an NPC cannot run in it, rather than making the cloth keep up. The nearest way out of a leg was tried, and opened the skirt over the leg: it took cloth just inside the leg's line round to its inner side. A way that depended on which side the cloth was on before flipped, and shook the cloth even standing still.

### Wide sleeves

A bell sleeve, fitted as a garment, is held stiff on the forearm, and the part that hangs below it reaches past the hips: with the arms at the sides it goes into them. With `--hang` it was worse: that cloth, below the hips, went onto the skirt's chains. `--sleeves` gives each wide sleeve chains of its own (tools/importers/sleeve.py):

- The cloth on an arm's bones (most of its weight) is the sleeve's, and the skirt's chains leave it alone.
- Its wide part, more than 6 cm from the forearm's middle line, is split by its angle round the forearm into eight parts; each with enough cloth gets a chain under the forearm, `Sleeve_<L|R><n>_a`, ..., from where the cloth leaves the arm out to its hem. The cloth eases from the arm's weights into the chains over 3 cm, so what lies on the arm stays on it.
- The engine swings them as it does hair, and they lie on capsules on the hips, the thighs and the trunk (engine/adapter/SleeveSwing.cs). J (or `--stiff`) stops them.

`medieval_dress` has them: two chains a sleeve, for the part that hangs below the forearm; the rest of the bell is too few vertices to get a chain.

## Limits

- **One body.** A garment is fitted to one body of the group. Another body wears it as it is, with its covered skin worked out when the NPC is loaded (above), but skin that lies outside the cloth still shows through it. By design every body in a group has its clothing size (docs/design.md, Groups), so one fit is meant to serve them all; another size is another group. A body that passes the body contract (docs/formats/body_contract.md) stays inside every garment of its group.
- Sliders at once are tested together only all at 1 and all at -1, besides each at its ends.
- **High heels** stand on the floor, but the foot inside stays flat, so they look wrong. Use flat shoes.
- Looser garments, with cloth more than 3 cm from the skin, hide less skin.
