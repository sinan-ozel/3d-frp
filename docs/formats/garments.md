# What characters wear: overlays, garments and drapes

**Garments are built. Overlays and drapes are planned.**

## Three kinds

| Path | Name | How | For | Status |
| --- | --- | --- | --- | --- |
| **A** | **overlay** | Painted onto the skin. No mesh of its own. | Skin-tight things: body paint, tattoos, stockings | later |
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

### Slots and the other kinds (planned)

- Garments and drapes share the slots, since both are meshes and could clip. A cloak worn over a top will need a slot of its own, such as `back`.
- Overlays have the same slots, counted separately: an overlay has no mesh, so it cannot clip, and stockings can be worn under a skirt.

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

Overlays and drapes will go in `<group>/overlays/` and `<group>/drapes/`.

## In an NPC file

```yaml
initial_outfit:
  - jeans/blue_jeans
  - crop_top/star_crop_top
```

When the other kinds exist, they go in the same list, and a name such as `jeans` can be used only once among a group's overlays, garments and drapes.

## Making a garment

1. In Blender, open the person whose body the group has (docs/mpfb.md) and load the garment with `Clothes library`. Change nothing else: the shape has to be the same. `Apply Modifiers` can be on or off.
2. Export as in docs/mpfb.md.
3. Run:

```bash
./run garment created/person_in_jeans.glb --pack packs/core --group female_humanoid --name jeans \
    --slots legs,thighs,waist --look blue_jeans --label "Blue Jeans" --author "Who made it" --licence CC0-1.0
```

- If the person wears several things, pick one with `--part` and a piece of its name in Blender. Given several times, it makes one garment of several meshes, such as boots with pants.
- A top that reaches over the hips clips with whatever is worn at the `waist`. `--shorten 0.1` cuts 10 cm off its bottom.
- The pack can be your own mod, adding to a group another pack defines.
- A garment that exists is replaced only with `--overwrite`. Its other looks are kept.

## How it works

- **Same skeleton.** The garment is put on the group's skeleton with its own weights, so every animation moves it.
- **Same sliders.** Each point of the garment takes the movement of the skin under it, so cloth and skin grow together.
- **Covered skin.** A point of skin is covered if the cloth is just over it, with each slider at 0 and at 1. Covered triangles are left out when the NPC is built, except 1.2 cm along the garment's edges, and more where the cloth is loose, so no gap shows at a hem or in a neckline. That strip is moved inwards, at least 4 mm and as far as it takes to stay under the cloth.
- The list of covered skin is in the extras of `mesh.glb`: `body`, `body_triangles`, `body_vertices`, `hidden` (one bit per triangle) and `tuck` (one byte per vertex, in 0.1 mm), both in base64.

The body files never change. `./run sliders refresh` and importing the body again with `./run mpfb --overwrite` fit its garments again.

## Limits

- **One body.** A garment is fitted to one body of the group. On another, it can be worn, with a warning, but skin may show through.
- Several sliders at once are not tested together, only each at its ends.
- Looser garments, with cloth more than 3 cm from the skin, hide less skin.
