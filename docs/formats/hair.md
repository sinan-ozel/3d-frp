# Hair

**Built: hair from MakeHuman's community and rigged hair from Sketchfab, neutral pictures coloured from a palette, every hair classified by length and texture; long hair swings.**

Hair is its own kind of asset, apart from heads and garments. A head is the head alone, bald; the hair goes on it. One head with five hairstyles makes five people who look different, and the same hairstyle can go on every head of the group, in every colour.

## Files

```text
<group>/hair/ponytail/
├── mesh.glb                  the hair on the group's skeleton
├── textures/
│   ├── neutral.png           RGBA, grey: hair cards, see-through between the strands, fibre drawn in
│   ├── neutral.roughness.png the shine, broken up strand by strand (not on curly hair)
│   └── neutral.normal.png    the strands raised (not on curly hair)
├── hair.yaml                 label, length and hair_texture
└── provenance.yaml
```

```yaml
# hair.yaml
label: Ponytail
length: {number: 4, name: mid_back}
hair_texture: straight
```

The label has no colour in it: the colour comes from the NPC (below). `hair`, `neutral` and `provenance` cannot be names of looks. Each group's `hair/` folder has a README.md for modders with the same rules in short.

## Colour

A hair's picture is neutral: grey, with the middle of its strands at **#CCCCCC**, darker strands down to about #4D4D4D and highlights up to white. The NPC's `hair_colour` multiplies it, so one colour looks alike on every hair, and every hair can take every colour.

The colours are in `<pack>/hair_colours/<name>.yaml`, one file each; a pack or a mod adds a colour by adding a file. A name is in one pack only (the pack check says so).

```yaml
# packs/core/hair_colours/auburn.yaml
label: Auburn
colour: "6e2c1c"      # six hex digits, in quotes; the neutral grey is multiplied by it
```

The core pack has black, dark_brown, brown, light_brown, auburn, ginger, strawberry_blond, dark_blond, blond, platinum, grey and white. `./run viewer --interior=testbed/interiors/hair_colours` shows them all on one hairstyle. Where a strand is #CCCCCC, it shows a little darker than the colour (0.8 of it); highlights show the colour itself.

To make a picture neutral: `./run hair neutral PICTURE.png textures/neutral.png`. It keeps the see-through, turns the picture grey, and sets its brightness by rank: each pixel keeps its place between darker and lighter strands, and the hair gets the same middle and spread as every other. `./run hair` does this when it imports a hair.

Hair whose colours one tint cannot give, such as two-tone or dyed tips, can have a **look**: a picture worn as it is, without a colour, with a `.yaml` of its own as for garments:

```yaml
# two_tone_ponytail.yaml
label: Two-Tone Ponytail
texture: two_tone_ponytail.png
```

## Length and hair texture

Every hair is classified, so that a game can later tell which hairstyles one person can change between: hair of one texture changes from loose to a ponytail to a bun at the same length without a hairdresser, while a cut makes it shorter and growing makes it longer. None of that is built yet; the classification is.

`length` is how long the hair is **let down**, not how it is worn: a bun of hair that reaches the middle of the back is 4. It is a number and its name, both written, and they must agree:

| number | name | let down, it reaches |
|---|---|---|
| 0 | shaved | the scalp: stubble or none |
| 1 | military | a short back and sides, a buzz or a crop |
| 2 | short | the ears to the chin |
| 3 | shoulder | the shoulders |
| 4 | mid_back | the shoulder blades to the middle of the back |
| 5 | waist | the waist |

`hair_texture` is how the strands lie: `straight`, `wavy` or `curly`. Afros, coils, cornrows and locs are curly.

## In an NPC file

```yaml
group: female_medium_humanoid_m
body: young_human
head: young_human
hair: ponytail
hair_colour: auburn
```

`hair_colour` is needed with a hairstyle alone. To wear a look, name it after the hairstyle and leave out the colour: `hair: ponytail/two_tone_ponytail`.

An NPC has one hair or none. Hair has no slots: it is not worn with the garments, and nothing else goes on the head yet. Hats, when they come, will hide the hair under them.

## Which heads it fits

The hair is fitted to the head of the group's body that has `makehuman.glb` (docs/mpfb.md): the head made with MPFB from the same export. It fits every head made that way, in every size of the group. A scanned head is shaped differently, and most scans have their hair in the same surface as the skin, so they keep the hair they came with and take no other.

**It follows the face sliders.** The hair has the group's sliders as shape keys of its own, taken from the head it was fitted to (`--head`): each point of the hair moves as the skin nearest it does. A wider face or skull (`face_width`, `cheek_width`, `temple_width`) does not come through the hair, and a narrower one leaves no gap under it. The engine sets them with the head's, as it does a garment's. `./run hair keys HEAD <group>/hair/<name> ...` gives them to a hair imported before, keeping everything else; run it again after the head's sliders change (`./run sliders refresh`).

## Making one

Hair comes from MakeHuman's community collection, like garments:

```bash
./run makehuman find hair                       # titles, authors and licences
./run makehuman get 574                         # into downloaded/makehuman/community/
./run hair downloaded/makehuman/community/574_ponytail02/ponytail02.mhclo \
    packs/core/groups/female_medium_humanoid_? --name ponytail --length 3 --hair-texture straight --head young_human
```

`./run hair` takes the groups' folders; a shell pattern fits the hair to each size. It hangs the hair on the base mesh of the group's body (tools/importers/mhclo.py), puts it on the group's skeleton, and weights it to the head; hair that hangs lower gets chains of its own (below, Swinging). `--head` names the head the sliders' shape keys come from (young_human for women, young_man for men); without it the hair has none. It writes hair.yaml from `--length`, `--hair-texture` and `--label` (default: from the name). The author and licence come from `credits.yaml`, which `./run makehuman get` writes; only CC0 and CC-BY can go in a shared pack.

The picture is the one the `.mhmat` file names, made neutral. Some hairs made for Blender's Cycles name only a colour, with a grey map whose name has `alpha` in it; the tool makes the picture from those two. `--look two_tone_ponytail` also keeps the picture as it came, as a look.

### A rigged hair from Sketchfab

A hair that comes with bones of its own, such as long pigtails, is a `.glb` with a head bone and chains of bones under it:

```bash
./run hair downloaded/hair/white_long_pigtails_with_bones.glb packs/core/groups/female_medium_humanoid_? \
    --name pigtails --length 5 --hair-texture straight --head young_human
```

It was not made for our heads, so `--head` names the head whose skull it is fitted to (young_human for women, young_man for men). The head bone is the one named `Head`, or else the only bone under the root.

- **The cap**, the part weighted to the head alone, is scaled and moved onto that skull: a little more front to back than across, since skulls are longer than most caps. Hairs made on one head (the same bones) can be placed as one of them is, with `--fit-like OTHER.glb`: for a bun or a ponytail, whose cap is a poor guide.
- **Off the skin:** where the skin still pokes through, the hair is pushed straight out from the middle of the skull until it is 3 mm clear (`GAP`), smoothly over its neighbours, so its layers keep their order. How far out a point is, is measured from the skin under it, its nearest point and that point's normal, so an ear does not push out the hair above it. Till 2026-12-26 the gap was 8 mm, from the head's farthest point each way, and these hairs stood off the head like a helmet.
- **The chains** are runs of bones with one child each; where the artist named the bones that swing (`..._physics_...`), only runs with such bones count. They keep their own weights and are renamed `Hair_<where>_a`, `_b`, ... as below, with a number for a second chain in one place (`Hair_back2_a`). A chain over the face, above the head's joint, is put on the head, since nothing stops it swinging into the face; braids in front of the shoulders swing.
- **The pictures** are cropped to what the hair uses and put into one, made neutral; a part with a colour and no picture gets a patch of that colour.

The author and licence come from the file, where Sketchfab writes them.

### The hair of an unrigged person

Some people downloaded whole from Sketchfab have their hair as meshes of their own. `--parts` names them by node name (a regular expression), and `--head` the group's head to put them on:

```bash
./run hair downloaded/for-face-work/painted_oc/model.glb packs/core/groups/female_medium_humanoid_m \
    --parts 'hair_low.*|bangs_low.*' --head young_human --name painted_long --length 4 --hair-texture straight
```

- **Placed by the face.** The person's face is found and laid on the head's as tools/importers/dehair.py lays it, by the eyes, the nose and the mouth (`dehair.placement`), and the hair moves with it. A whole person is first made 1.7 m tall, a head or a bust 25 cm, and the eyes then set the size. `--facing` turns a person who does not face +Z.
- **Off the skin, and swinging,** as for a MakeHuman hair: kept clear of the skull, weighted to the head, chains of its own below it.
- **The pictures** are cropped and put into one, as for a rigged hair.

## Swinging

Hair that hangs more than 4 cm below the base of the skull gets chains of bones of its own, made by `./run hair` from the hair's shape (tools/importers/hair_swing.py). The hanging hair is split by where it hangs: behind, behind to the left or right, at the left or right side. Each part with enough hair gets a chain down its middle, `Hair_back_a`, `Hair_back_b`, ... from the head to the tip, one bone for about every 9 cm, at most four. Each vertex is weighted along its chain by height, and shared with the chain next to it, so the parts do not tear apart. A bob's tips get one bone, so they swing a little; shorter hair gets no chain and stays still with the head. `python hair_swing.py <group>/hair/<name>/mesh.glb` adds chains to a hair imported before.

The engine adds the chains' bones to the skeleton and swings them with Godot's `SpringBoneSimulator3D` (engine/adapter/HairSwing.cs). They collide with a sphere on the head, capsules on the neck, the upper back and the back down to the waist, and spheres on the breasts, so the hair lies on the body instead of going through it. A chain of more than four bones has each bone held stiffer, as many times as it has more: a braid of ten would otherwise fly out behind. In the viewer, J (or `--stiff`) stops the swinging of hair and soft bones together, to compare.

Limits: the chains collide with the body, not with garments, so long hair can pass into a thick collar or a hood. A ponytail tied high swings only below the base of the skull.

## Fibre

A hair card's picture is often smooth paint, and in the game it looks like a plastic shell. `./run hair` therefore draws fibre into the neutral picture, and `./run hair fibre <group>/hair/<name> ...` does it for a hair imported before (tools/importers/hair_fibre.py):

- **Strands and clumps,** noise smeared along the way the hair runs: fine strands 1 mm wide and clumps 3.5 mm wide, on the head. The way comes from the picture itself where it has strands, and otherwise from the mesh, away from the crown. Where the picture already has strands, the fibre adds little. A picture too coarse for the strands is enlarged first, up to 2048 pixels.
- **Ragged ends:** where a card's edge is cut sharp, the fibre eats into it, so cards end in strands.
- **A roughness map and a normal map** beside the picture, at half its size. Dark hair hardly shows its picture, but it still catches the light strand by strand.
- The picture is made neutral again, so its colour stays that of the palette. It is marked as done (a PNG text field), and a picture already done is left alone.
- **Curly hair** (`hair_texture: curly`) is left as it is: its picture draws its own curls, and straight fibre would blur them.

The engine also dulls all hair (engine/adapter/Npc.cs, `Dull`): roughness 0.8, where the GLBs say 0.6, and a weaker highlight. Many strands scatter the light that one smooth surface reflects.
