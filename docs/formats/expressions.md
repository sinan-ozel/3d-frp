# Expressions: `<group>/expressions/mesh.glb`

The face shapes that facial clips drive: the ARKit names (ADR 0005), on every head of the group. A group defines them once, on its reference head. `./run sliders refresh` carries them onto every head, with the sliders (docs/formats/sliders.md).

## The expressions mesh

`<group>/expressions/mesh.glb` is the group's reference body, the same mesh as `sliders/mesh.glb`: untextured, head included, in the group's rest pose. It has one shape key per ARKit expression, 51 in all. `tongueOut` is missing because our heads have no tongue.

At 1.0 a key is the full expression: `jawOpen` is the mouth wide open, and `eyeBlinkLeft` closes the left eye. Facial clips mix them at values from 0 to 1. A shape key's name says which side of the face it moves, the subject's own left or right.

## Seeding from the ICT face model

```bash
./run expressions seed --group packs/core/groups/woman [--force]
./run sliders refresh --group packs/core/groups/woman
```

The shapes come from the ICT Face Model Light (`downloaded/ict_facekit/FaceXModel`, from [ICT-FaceKit](https://github.com/USC-ICT/ICT-FaceKit), MIT licence). It is a generic face with ARKit-style expressions. Get it with a sparse clone that leaves out the 70 identity meshes:

```bash
git clone --depth 1 --filter=blob:none --no-checkout https://github.com/USC-ICT/ICT-FaceKit.git downloaded/ict_facekit
cd downloaded/ict_facekit && git sparse-checkout set --no-cone '/LICENSE' '/README.md' '/FaceXModel/*' '!/FaceXModel/identity*' && git checkout
```

`seed`:

1. Places the ICT face on the reference head by its eyeball centres and nose tip (rotation, scale and position).
2. Wraps it onto the head's surface. Points around each ICT eye opening are pinned to the head's eye opening, so the lid edges meet.
3. Gives each head vertex the movement of the nearest point of the wrapped face that faces the same way. Lower-lip vertices take only from the ICT lower lip, and upper-lip vertices only from its upper lip, so the mouth opens. The lip of each vertex is known from its Jaw weight.
4. Moves the inside of the mouth (teeth, gums, tongue) rigidly with the chin, by each vertex's Jaw weight.
5. Scales each blink so the upper lid meets the lower lid at the middle of the eye. No point of the upper lid ends more than 1.2 mm below the lower lid's edge.
6. Keeps the skin at least 1 mm above the eyeballs in every shape, so a closing lid slides over the eye.

How ICT's shapes become ARKit's:

- ICT's `_L`/`_R` become `Left`/`Right`.
- ICT splits `browInnerUp` and `cheekPuff` into left and right halves. These are added together.
- ICT's `cheekRaiser` is not an ARKit shape and is left out.

The ICT licence travels with the shapes, as `expressions/ICT-FaceKit.LICENSE.txt`.

## Editing

Open `expressions/mesh.glb` in Blender, sculpt the keys, and export over the same file with Shape Keys on. This works the same way as for sliders. Then run `./run sliders refresh`. `seed --force` starts over and loses the edits.

## How the shapes reach a head

As for sliders, with these differences for heads:

- The group mesh is placed on the head by the eyes and nose tip, not by the Neck bone, so the faces' features meet.
- If both the head and the group mesh have Jaw weights, the lips are kept apart as in `seed`.
- The carried movement is averaged with its neighbours (3 rounds). This keeps a head whose lips are one surface from tearing along the lip line.
- Eyeballs never move. The 1 mm clearance holds on the head too.

## Limits

- **Photo scans** (`polished`, `scarlet`, `tripo`, `black_tee`, `bearded_black_tee`, `white_tee`, `trekker`) have closed lips, no Jaw weights and painted eyes. On them `jawOpen` stretches the lips instead of parting them, and a blink moves skin over a painted eye. The Renderpeople heads (`carla`, `claudia`, `eric`) have open lips, teeth and eyeballs, and look right.
- Blinks at full strength can leave a thin gap at the inner corner of the eye.
