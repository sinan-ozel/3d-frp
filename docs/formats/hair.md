# Hair

**Built: hair from MakeHuman's community; long hair swings.**

Hair is its own kind of asset, apart from heads and garments. A head is the head alone, bald; the hair goes on it. One head with five hairstyles makes five people who look different, and the same hairstyle can go on every head of the group.

## Files

```text
<group>/hair/ponytail/
├── mesh.glb                  the hair on the group's skeleton, shared by every look
├── textures/
│   ├── blond_ponytail.png    RGBA: hair cards, see-through between the strands
│   └── black_ponytail.png
├── blond_ponytail.yaml       a look: label and texture, as for garments
├── black_ponytail.yaml
└── provenance.yaml
```

```yaml
# blond_ponytail.yaml
label: Blond Ponytail
texture: blond_ponytail.png
```

To add a look, add a texture and a `.yaml` file; no command is needed. A hair colour is a look: the same mesh with another picture. `hair` and `provenance` cannot be names of looks.

## In an NPC file

```yaml
group: female_medium_humanoid_m
body: young_human
head: young_human
hair: ponytail/blond_ponytail
```

An NPC has one hair or none. Hair has no slots: it is not worn with the garments, and nothing else goes on the head yet. Hats, when they come, will hide the hair under them.

## Which heads it fits

The hair is fitted to the head of the group's body that has `makehuman.glb` (docs/mpfb.md): the head made with MPFB from the same export. It fits every head made that way, in every size of the group. A scanned head is shaped differently, and most scans have their hair in the same surface as the skin, so they keep the hair they came with and take no other.

## Making one

Hair comes from MakeHuman's community collection, like garments:

```bash
./run makehuman find hair                       # titles, authors and licences
./run makehuman get 574                         # into downloaded/makehuman/community/
./run hair downloaded/makehuman/community/574_ponytail02/ponytail02.mhclo \
    packs/core/groups/female_medium_humanoid_? --name ponytail --look blond_ponytail
```

`./run hair` takes the groups' folders; a shell pattern fits the hair to each size. It hangs the hair on the base mesh of the group's body (tools/importers/mhclo.py), puts it on the group's skeleton, and weights it to the head; hair that hangs lower gets chains of its own (below, Swinging). The author and licence come from `credits.yaml`, which `./run makehuman get` writes; only CC0 and CC-BY can go in a shared pack.

The texture is the one the `.mhmat` file names. Some hairs made for Blender's Cycles name only a colour, with a grey map whose name has `alpha` in it; the tool makes the picture from those two. Hair drawn in white or grey strands, to be coloured, takes `--tint`, such as `--tint 4a3020` for brown; the same option makes more colours of any hair, each a look of its own (`--look black_ponytail --tint 1a1410 --overwrite`).

## Swinging

Hair that hangs more than 6 cm below the base of the skull gets chains of bones of its own, made by `./run hair` from the hair's shape (tools/importers/hair_swing.py). The hanging hair is split by where it hangs: behind, behind to the left or right, at the left or right side. Each part with enough hair gets a chain down its middle, `Hair_back_a`, `Hair_back_b`, ... from the head to the tip, one bone for about every 9 cm, at most four. Each vertex is weighted along its chain by height, and shared with the chain next to it, so the parts do not tear apart. Short hair gets no chain and stays still with the head.

The engine adds the chains' bones to the skeleton and swings them with Godot's `SpringBoneSimulator3D` (engine/adapter/HairSwing.cs). They collide with a sphere on the head and capsules on the neck and the upper back, so the hair lies on the body instead of going through it. In the viewer, J (or `--stiff`) stops the swinging of hair and soft bones together, to compare.

Limits: the chains collide with the body, not with garments, so long hair can pass into a thick collar or a hood. A ponytail tied high swings only below the base of the skull.
