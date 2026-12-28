# Eyes

An eye is a picture of an eyeball seen from the front, and a few numbers about it. Any NPC with a head can wear any eye, in any group:

```yaml
# an NPC file
head: young_human
face: f04
eyes: brownlight
```

Without `eyes:`, the eyes are whatever the face texture paints on the eyeballs: about 100 pixels across the iris, and a pupil of one size. With it, the eyeballs get a surface and a picture of their own (about 1000 pixels across the iris), and the pupils open and close with the light.

## The folder

`<pack>/eyes/<name>/`, in any pack; no two packs may use one name.

```text
eyes/brown/
├── iris.png          the eye, seen from straight in front, square (2048 pixels)
├── eye.yaml
└── provenance.yaml   where the picture came from, its author and licence
```

```yaml
# eye.yaml
label: Brown
centre: [0.4998, 0.5]     # the pupil's middle in the picture, 0 to 1 from its top left
iris: 0.2358              # the iris's radius, as a share of the picture's width
pupil: 0.0736             # the painted pupil's radius, the same way
closes: circular          # how the pupil narrows (below)
pupil_range: [0.2, 0.7]   # the pupil's radius over the iris's, in the brightest light and the darkest
iris_size: 0.47           # optional: the iris's radius over the eyeball's, on the head (default 0.47)
```

The core pack has ten, from MakeHuman's eye textures (CC0): `blue`, `bluegreen`, `brown`, `brownlight`, `darkbrown`, `deepblue`, `green`, `grey`, `ice`, `lightblue`. MakeHuman's `brown` is nearly red (70, 9, 0 in the iris); `darkbrown` is `brownlight` with its iris darkened, the browns of most portraits (about 60, 38, 24).

## On the head

The head keeps its own eyeballs. As the NPC loads, the faces of the head's mesh that hang wholly on one eye bone (`LeftEye`, `RightEye`) become a surface of their own (engine/adapter/EyeSurface.cs). Its UVs are made from the points: the eyeball seen from straight in front, its middle at the eye bone, the iris `iris_size` of the eyeball's radius across. The right eye gets the left's picture mirrored. The eyeball's back half goes to the picture's rim, out of sight behind the lids. The eye turns with its bone, as before, and the picture with it.

The surface is wet: a little shine, and a small sharp highlight from a clear coat (the cornea). The head's eyeballs have the iris sunk in as a dish, 2.4 mm deep, with no cornea over it, and a lamp's highlight spread over the dish as a large ragged white patch. So the surface takes the normals of a smooth ball round the eye bone, as if a cornea covered the iris (its shape keys too), and a lamp shows as one small round point.

## The pupil

The eye's shader draws the pupil at any size from the one painted. For each point of the iris it reads the picture at a radius stretched so that the painted pupil's edge falls on the wanted edge, while the iris's outer edge stays where it is. The iris in between is squeezed as the pupil widens and drawn out as it narrows, as a real iris is; its pattern keeps its place. That is `closes: circular`, the only way so far.

How wide the pupil is comes from the light at the eyes (engine/adapter/NpcPupils.cs). A few times a second the engine adds up the light falling there from every light in the scene, in lux: a point or spot light's candela over the distance squared, inside its range and cone, and a directional light's strength. Shadows are not counted. Then:

| Light at the eyes | The pupil, of the iris |
| --- | --- |
| 20 lux or less (a candle or two) | `pupil_range`'s second number, 0.7: mostly pupil |
| about 60 lux (the tavern) | about 0.62 |
| about 150 lux (a room under six ceiling lamps) | about 0.55 |
| about 500 lux (an office) | about 0.47 |
| 20,000 lux or more (daylight) | `pupil_range`'s first number, 0.2 |

It goes evenly with the logarithm of the light in between. The pupil narrows in about 0.3 seconds and widens in about 1.5, as eyes do, and drifts a little all the time. Each NPC has its own.

In the viewer, `--pupil=0.3` holds every pupil at 0.3 of the iris, for comparing; `--focus=N --eyes` looks between NPC N's eyes.

Later ways to close (TODO.md): `vertical`, a slit up and down, as a cat's or a snake's; `horizontal`, a bar across, as a goat's. They change only how the shader stretches the picture; the light and the timing stay.

## Making one

```bash
# the picture, upscaled ×4 (a 1024 sheet becomes 4096)
docker run --rm --gpus all -u $(id -u):$(id -g) -v "$PWD/created/eyes:/data" sinanozel/upscaler:realesrgan-cuda upscale \
    --file /data/brown_eye.png --scale 4 --output /data/x4/brown_eye.png
# the eye: cropped round the lower-left eye, measured, written to packs/core/eyes/brown/
./run eyes created/eyes/x4/brown_eye.png packs/core --name brown --credits downloaded/eyes/makehuman/credits.yaml
```

`./run eyes` (tools/importers/eyes.py) takes a MakeHuman eye sheet: two eyeballs from the front, one lower left and one upper right. It crops a square round the lower-left eye's pupil, a quarter of the sheet across, to 2048 pixels; finds the pupil (the dark disc in the middle) and the iris's edge (where the brightness, going outward, crosses half way from the iris to the white); and writes the folder. The credits file gives the title, source, author and licence (CC0 or CC-BY).

The MakeHuman sheets: https://opengameart.org/content/makehuman-system-assets-eyes (CC0, 1024 × 1024, nine colours), downloaded into `downloaded/eyes/makehuman/`.
