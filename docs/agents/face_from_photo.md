# A face from a photo

**Built for two heads, young_human (female M) and young_man (male M); a first version.** A generated passport photo becomes a face texture and values for a group's face sliders. There are four steps, each in a container. Everything is written under `created/`, which git ignores, except the face texture.

## 1. The portrait

```bash
docker run --rm --gpus all -v "$PWD/created:/data" model-servers/txt2img:zimage-cuda generate \
    --prompt "Passport photo of a young woman in her twenties, head and shoulders, looking straight into the camera, neutral expression, mouth closed, eyes open, hair pulled back behind the ears, forehead visible, no glasses, no jewellery, no makeup, soft even studio lighting from the front, no shadows, plain light grey background, sharp focus, natural skin texture, photograph" \
    --negative-prompt="computer graphics, cgi, low quality, blurry, illustration, cartoon, old, wrinkled" \
    --steps 16 --output=/data/test-face.png
```

What the later steps need:

- **Front-on and neutral.** The warp is from the front only, and an expression would be baked into the skin.
- **Even light.** Shadows stay in the texture.
- **Hair off the face and ears.** Hair on the forehead becomes forehead.

The generator runs on the GPU, and takes about two minutes.

## 2. Upscale

```bash
docker run --rm --gpus all -v "$PWD/created:/data" sinanozel/upscaler:realesrgan-cuda upscale \
    --file /data/test-face.png --scale 4 --output /data/test-face.x4.png
```

## 3. Landmarks: `./run face_landmarks`

```bash
./run face_landmarks created/test-face.x4.png        # writes created/test-face.x4.landmarks/
```

[MediaPipe Face Landmarker](https://ai.google.dev/edge/mediapipe/solutions/vision/face_landmarker) (Apache 2.0, the model is built into the image `3d-frp-face_photo`) finds 478 points on the face. Points 0 to 467 are a mesh over the face; 468 to 477 are the irises. It also gives 52 expression scores, with the same ARKit names as our heads' shape keys, and the head's turn. The folder holds:

| File | What it shows |
| --- | --- |
| `landmarks.json` | the points in pixels (and a depth), the measures, the scores, the turn and its matrix |
| `mesh.png` | the points joined into MediaPipe's triangles, with the outlines of the face, eyes, brows, irises and lips in colour |
| `points.png` | the face enlarged, each point with its number: to find the point for a measure |
| `scores.png` | the 52 expression scores as bars. A neutral portrait scores low on all of them |
| `measures.png` | the measures the sliders are fitted to |

The measures are taken in the face's own frame, so the size of the photo and a small turn do not matter:

- The points are first turned face-on by the inverse of the head's pose as the landmarker sees it. A face turned by a degree moves the nose against the jaw by more than the sliders' smallest steps; the portraits from the generator are turned by about 1 degree and tipped by 3 to 7.
- x runs along the irises' line (468 to 473). The unit of every length is the height from the mouth (13, the upper lip's inner edge in the middle) up to the irises' line. x = 0 is the top of the nose (168), and y = 0 is the mouth. No slider moves the irises or that edge, so every width, the face's own included, is a measure in its own right. (The unit was the cheeks' width: then a broad face read as one whose every other measure was small.)
- Each measure is read in the picture and in its mirror image, sides swapped back, and the two are averaged. What the landmarker makes of a side only because it is on the picture's left or right cancels. The face's own differences between its sides stay. `face_landmarks` prints how far the two readings differ.

Most sliders have a measure of the same name; `_left` is the subject's own left. The face's shape from the cheeks down to the chin is measured by its outline instead, and `face_width` by every width at once:

| Measure | Between |
| --- | --- |
| `nose_width` | the outer sides of the nostrils, 129 and 358 |
| `nose_length` | the line through the eyes' four corners, down to where the nose meets the lip (2). The eyes' corners are sharp in a drawing and in a photo alike; the top of the nose (168) is only shading, and put every head's nose too short |
| `mouth_width_left`, `_right` | the mouth's middle out to that corner (61 on the right, 291 on the left) |
| `mouth_corner_left`, `_right` | that corner's height above the mouth's middle |
| `upper_lip_left`, `_right` | that half of the upper lip, its outer edge to its inner (37 to 82, 267 to 312) |
| `lower_lip` | the lower lip in the middle, its inner edge to its outer (14 to 17) |
| `eye_width_left`, `_right` | that eye's corners (33 and 133, 263 and 362) |
| `eye_height_left`, `_right` | the lids apart, in the middle of the eye, from the curves below |
| `eye_distance_left`, `_right` | the eye's middle out from the top of the nose |
| `eye_tilt_left`, `_right` | in degrees, the outer corner above the inner |
| `upper_lid_tilt_left`, `_right`, `lower_lid_tilt_left`, `_right`, `lower_lid_curve_left`, `_right` | each lid's seven points, the corners left out, fitted with a curve along the eye from its inner corner (u = -1) to its outer (u = 1), in eye widths: h(u) = bowl (1 - u²) + skew u (1 - u²) 3√3/2. The tilt is the skew: the outer half up, the inner down. `lower_lid_curve` is the lower lid's bowl, deeper the more it dips. `measures.png` draws the curves |
| `brow_inner_left`, `_right`, `brow_middle_left`, `_right`, `brow_outer_left`, `_right` | that part of the brow, the middle of its upper and lower edges (107 and 55, 105 and 52, 63 and 53; on the left 336 and 285, 334 and 282, 293 and 283), above the eye's corners |
| `brow_distance` | the brows' inner ends apart |
| `outline_right_0` to `_8`, `outline_left_0` to `_8`, `outline_chin` | the face's outline, each side from the cheekbone down to the chin (234, 93, 132, 58, 172, 150, 149, 176, 148; on the left 454, 323, 361, 288, 397, 379, 378, 400, 377) and the chin (152): how far out each point is along its own outward direction (`OUTWARD`). Fitted by `chin_length`, `chin_width`, `chin_point`, `jaw_width`, `jaw_height`, `cheek_width` and `face_width` together. Not the jaw's angle (136, 365): on the head it runs into the neck, and no edge is found there |
| `chin_length`, `chin_width`, `jaw_width_left`, `_right`, `cheeks`, `face_height`, `pupils`, `iris_size` | measured only, for a look in `measures.png`. `iris_size` is not a guide: the landmarker gives every iris about the same size |

## 4. The fit: `./run face_fit`

```bash
./run face_fit created/test-face.x4.landmarks --name photo_test [--head young_human] [--group ...]
```

1. **Our head's points.** The head is drawn from straight in front, lit from the front, with its eyebrow and eyelash cards see-through by the texture's alpha, as the engine draws them (drawn opaque, the landmarker took their edges for the lids'). The landmarker finds the 478 points on the drawing and on its mirror image, and each point is tied to the triangle it lies on: the face's points (0 to 467) to the skin, never an eyeball, so that a lid's points move with the lid. The head's measures are the two readings' mean, as the portrait's are, and taken as a portrait's are: the points in the drawing's pixels, with the depths the landmarker gave them (plus how far the sliders move them), turned face-on by the pose it saw. Turned by the head's true depths, which are deeper than the landmarker's flattened ones, a pitch of a few degrees lengthened the chin by a tenth. Each reading's face frame is the head's at rest, which no slider is to move: a key that touched the mouth's edge a little could otherwise grow the unit and shrink every measure, and the fit used it so. The head is symmetric, so a lopsided reading of the drawing cancels, and only the sliders make its sides differ.
2. **Sliders.** All the sliders at once. In a photo the landmarker puts the lids on the lash lines, outside the lids' margins; on the drawing, at the edge of the white. So a portrait's `eye_height` is taken as 0.013 less (`LID_MARGIN`, set by eye: without it every fitted head stared). How each measure changes with each slider's two keys (its 1 and its -1) is measured around the current values. The keys' amounts that come nearest the portrait's measures are found together, by bounded least squares, each measure weighted by how far the slider that moves it most can move it, with a little pull towards 0 so a slider uses one of its keys, not both. `face_width` is pulled a tenth as hard (`PULL_SHARE`): the pull is on the squares, so a face wider all over would otherwise be each width's own slider a little. The step is taken as far as the measures keep getting nearer, eight rounds, since the measures are not quite straight in the keys. One slider's key moves other measures too (a fuller lower lip lengthens the chin's measure; the jaw moves the mouth's corners a little); solving them together takes care of that.
   The outline's points at the jaw's corner (172, 397) are not fitted (`UNFITTED`): the skin they are tied to is next to the neck's seam, where every key fades out, so no slider moves them by a millimetre; fitted, they pushed the jaw's sliders to their ends and the points above them past the portrait's.
   Before the fit, each measure of the portrait has the **correction** added (`tools/face_photo/correction.yaml`, `--bias FILE` for another, `--bias none` for none). It was learnt from the game's own photos: a fitted face photographed in the game as a passport photo (a T-pose, `animation: none`; lit from in front by a ring of small lights; from 8 m with a 3° view, as flat as the fit's own drawing), run through the landmarker, and compared with its portrait. The mean difference over four faces, by measure, the two sides averaged, was taken off the correction, round by round, until it stopped improving. On faces it was not learnt from, the game photo's mean error went from 0.97 of the portraits' spread to 0.73. It is one table for every face: what the landmarker reads differently in a game's drawing than in a photo, not a face's own.
   The outline's points are on the head's outline at rest: the landmarker puts them there. A key that narrows the jaw moves the skin they are tied to, but the outline is then made by skin further back. So the points at the sides (from the cheekbone to 172 and 397) move by how much further out the outline is from them now than at rest (`slide`, `edges`): the furthest skin near the point's line and depth that faces out along it and nearly across the view. The chin's points are not slid: from the front the chin runs into the neck, with no edge to find.
3. **Points again.** The head, with those sliders, is drawn again and its points found again.

The keys that move the eyes (`face_width`, `eye_distance`) move the eye bones in the game (`bone_moves`), and the eyeballs with them; no key moves an eyeball's vertices. The fit adds the bones' moves to those keys for the eyeballs' vertices, so its drawings, and the irises the measures use, are the game's. Without it the skin slid over eyeballs that stayed, and their whites showed through at the outer corners.
4. **Texture.** First the portrait's two sides are lit alike (`even_sides`): many portraits are lit more from one side, the subject's left mostly, up to twice as bright, despite the prompt. The face's brightness, blurred over a tenth of its width, is mirrored about the line between the irises, and each pixel is taken to the two sides' geometric mean, by at most 0.7 to 1.6 times: the large scale only, so pores, freckles and a mole on one side stay. Each texel of the head's skin that is seen from the front is taken to its place in the drawing. From there it goes to the portrait, triangle by triangle between the points: the points of both are joined into the same triangles. Not the brows' points: the head's brows are thinner than many a portrait's, and the portrait's were squeezed into them; the lids' and the forehead's points carry the brows whole. The forehead's middle points (10, 338, 109, 297, 67) are taken a little further up in both (`FOREHEAD`), so the portrait covers more of the forehead. The portrait's colour fades out over the last 8% of the face's width towards its outline, where the skin turns away from the front, and where it faces down (under the chin: the portrait has a shadow there). The rest of the head's skin keeps its own texture, tinted to the portrait's skin; the eyes' whites and the lashes keep their own colour. The skin is then grown 16 texels out round its islands, over the texels no triangle uses (`padded`): the head's own colour there, lighter or darker than the portrait's, bled into the seams as the texture was mip-mapped and showed as thin lines on the neck. A face written before this is padded with `./run face_fit --pad --name NAME --group G --head HEAD`. The portrait's plain skin joined to its outline is left to the head's tinted skin too (`edge_fill`): from eight points round the outline (`EDGE_SEEDS`), each moved 12% of the way in towards the nose tip, a flood fill takes every pixel joined to it whose colour is within `FILL_TOL` of the seed's, inside the outline and no further in from it than 12% of the face's width (`FILL_BAND`); softened, it is written as `fill.png`. The two skins then meet where the portrait's colour changes, not across its plain skin.
   Towards the outline the portrait's colour is taken to the head's tinted skin's (`Painter.match`): both are blurred over the face's skin (5% of its width, `MATCH_BLUR`), and the portrait is multiplied by their ratio, fully at the outline and not at all 30% of the width in (`MATCH_BAND`). Only the large scale changes: the portrait's pores and freckles stay, and fade out over skin of their own colour, not as a patch of another colour. Before this the face looked pasted on: at the outline the two differed by up to half again.
5. **Eyebrows.** The head's eyebrow cards are made clear in the texture (the engine draws the face's alpha), so that the portrait's own brows show.
6. **The face's own picture.** A head with `front.yaml` (below) has a surface for the face, with a picture of its own: `<name>.front.png`, about 6 pixels per millimetre where the head's texture has 2.5 (720 × 1152 for young_human). It is painted as the head's texture is, texel by texel through the same steps, over the head's tinted texture where the portrait is not; so where the two surfaces meet, they show the same colour.

`./run face_fit --front --group G --head HEAD` makes a head's surface: the skin facing the front (normal z above 0.4: past it, a picture from the front has fewer pixels per millimetre than the head's texture) and not down, from 14 cm below the eyes to 9 cm above and 8 cm to each side, its largest connected part. It writes `heads/HEAD/front.png`, a mask in the head's texture's UVs (a triangle is on the surface if its middle is on white), and `front.yaml`, the matrix that makes the surface's UVs from the mesh's points (straight from the front) and the picture's size. With `--like` another size's group, a size's copy of the head takes that one's mask and a matrix that gives the same UVs; the sizes' heads have the same points at rest, so the same pictures serve all three. The engine splits the head as it loads it (engine/adapter/FaceFront.cs); without `front.yaml` or the face's `.front.png`, the head is drawn as before.

`--keep-sliders` takes the sliders from the last fit's `sliders.yaml` instead of solving them again: for the texture alone, 50 s a face.

The log gives, for each measure, the portrait's value, the head's at 0, and the head's at the slider's value. A slider at 1.00 or -1.00 has reached its end: the portrait wants more than the key gives.

It writes:
- `<group>/faces/<name>.png`, with an entry in `faces/provenance.yaml`;
- `<group>/faces/<name>.front.png`, the face's own picture, if the head has `front.yaml`, with an entry too;
- `created/<name>.fit/sliders.yaml`, to copy into an NPC file, with `eyes:` the pack's eyes (docs/formats/eyes.md) nearest the portrait's irises (`pick_eyes`): by hue, and a little by brightness, from a ring of each iris between 45% and 85% of its radius, the darkest tenth and the brightest sixth left out;
- `front.png`: the head's points, before and after the sliders;
- `compare.png`: the portrait, the head before, and the head after;
- `mask.png`: where the portrait was laid.

An NPC with the face:

```yaml
head: young_human
face: photo_test
sliders: {"nose_width": -0.21, "nose_length": 0.32, "mouth_width_left": 0.17, ...}
```

`testbed/interiors/photo_faces` and `photo_faces_2` have an NPC for each fitted portrait (photo_test and f01 to f36), with hair, talking. `testbed/interiors/overnight` has photo_test with hair and without (keys 19 and 20).

## The face sliders

`./run sliders face --group G` draws the face sliders on the group's slider mesh and keeps its other keys. They are drawn by code (tools/importers/sliders.py: `face_keys`, `mouth_keys`, `eye_keys`, `chin_keys`, `jaw_keys`, `cheek_keys`, `face_width_keys`, `brow_keys`), each with a `_minus` key for -1. docs/formats/sliders.md lists them with how far they move. `./run sliders refresh --group G` then carries them onto every head. So far `young_human` (female M) and `young_man` (male M) have them: `--only heads/young_human`. For a man: `./run face_fit ... --group packs/core/groups/male_medium_humanoid_m --head young_man`; his portraits ask for "clean-shaven" and say `beard, moustache, stubble` in the negative prompt, since a beard will be a mesh of its own.

To add a slider: a key in `sliders.py` (its name in `FACE_SLIDERS`), a measure of the same name in `tools/face_photo/landmarks.py` (`measures`) or a place in the outline (`BY_OUTLINE` in fit.py), the name in `SLIDERS` in `tools/face_photo/fit.py`; then draw, refresh, and run the landmarks again, since the measures are stored in `landmarks.json`.

## Limits

- **Only one head and one group.** The other heads of the group need `./run sliders refresh` before their sliders can be fitted.
- **The front only.** Nothing measures depth: how far the nose, the chin or the brow stand out (`nose_jut`, `mouth_depth`, `brow_jut` are set by hand). The sides, ears and scalp keep the head's own skin, tinted.
- **Outlines.** The landmarker follows the outline of a drawn head poorly: run again on a fitted head, its jaw points hardly move, though the jaw has. The fit measures the head itself, so this only spoils a check made with the landmarker.
- **young_human was broad, long-chinned and low-browed** against every generated portrait: `face_width`, `chin_length`, `chin_width`, `chin_point`, `jaw_height` and `brow_inner` ended at their limits on nearly all of them. It now rests slimmer (`./run sliders shape`, docs/formats/sliders.md, A head's own shape).
- **The eyes' colour** is picked from the pack's eyes, not copied: `darkbrown` was made for the portraits' browns (MakeHuman's own brown is nearly red). The landmarker cannot measure an iris's size (it gives every iris about the same), but the head's are close to a portrait's.
- **The lids' fold** is often lost in the texture; an NPC's `lid_shade` and `lid_hue` put a shadow back (docs/formats/sliders.md, The lids).
- **Copies for the other sizes.** A face is fitted on the M head; S and L take copies of `<name>.png` and `<name>.front.png` (the same UVs).
- **Real people's photos only with their consent.** A generated face can still look like someone real by chance.
