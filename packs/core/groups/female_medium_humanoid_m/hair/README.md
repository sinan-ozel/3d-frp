# Hair of this group

Each folder here is one hairstyle (full rules: docs/formats/hair.md):

```text
<name>/
├── mesh.glb               the hair on the group's skeleton
├── textures/neutral.png   the picture, neutral grey (below)
├── hair.yaml              label, length and hair_texture
└── provenance.yaml        where it came from, its author and licence
```

## Make the picture neutral

The picture has no colour of its own. An NPC file gives one, `hair_colour: auburn`, from the palette in `<pack>/hair_colours/`, and the engine multiplies the picture by it. So the picture must be:

- **grey**: red, green and blue equal in every pixel;
- **#CCCCCC in the middle**: the middle brightness of the strands (the median of the pixels you can see) is #CCCCCC; darker strands go down to about #4D4D4D and highlights up to #FFFFFF;
- **see-through between strands**: the alpha channel kept, as hair cards need.

You do not have to do it by hand. This makes any picture neutral, keeping its alpha and its pattern of darker and lighter strands:

```bash
./run hair neutral my_hair.png packs/<pack>/groups/<group>/hair/<name>/textures/neutral.png
```

`./run hair` does the same when it imports a hair. A picture that is not neutral still works, but its own colour mixes with every hair colour: brown hair dyed blond would come out muddy.

## hair.yaml

```yaml
label: Ponytail                      # what players see, without a colour
length: {number: 4, name: mid_back}  # how long it is let down, not as worn
hair_texture: straight               # straight, wavy or curly
```

| length | name | let down, it reaches |
|---|---|---|
| 0 | shaved | the scalp |
| 1 | military | a short back and sides, a buzz or a crop |
| 2 | short | the ears to the chin |
| 3 | shoulder | the shoulders |
| 4 | mid_back | the shoulder blades to the middle of the back |
| 5 | waist | the waist |

## Colours a tint cannot give

For two-tone or dyed hair, add a look: a picture worn as it is, with no colour multiplied in.

```yaml
# <name>/two_tone.yaml
label: Two-Tone Ponytail
texture: two_tone.png                # in textures/
```

The NPC wears it as `hair: <name>/two_tone`, without `hair_colour`.

## A new colour

Add `<your pack>/hair_colours/<colour>.yaml`, with a name no other pack uses:

```yaml
label: Teal
colour: "2a8a8a"   # six hex digits, in quotes
```

Check with `./run packcheck`.
