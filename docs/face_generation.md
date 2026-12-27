# Making faces

How a new face is made for `young_human` (female M group). For the details of each step, see [agents/face_from_photo.md](agents/face_from_photo.md).

## The steps

1. **Generate a portrait.** A text-to-image model on the GPU makes a passport photo. It takes about two minutes.
2. **Upscale it.** Real-ESRGAN, ×4.
3. **Find the landmarks.** MediaPipe finds 478 points on the face.
4. **Fit.** The head's face sliders are set to match the portrait's measures. The portrait is then painted onto the head's skin.
5. **Use it.** Put the face and its sliders in an NPC file.

## Commands

```bash
# 1. portrait
docker run --rm --gpus all -v "$PWD/created/faces:/data" model-servers/txt2img:zimage-cuda generate \
    --prompt "passport photo of <who>, looking straight into the camera, neutral expression, mouth closed, \
            head straight and level, hair pulled back behind the ears, forehead and ears visible, \
            even soft frontal studio lighting, plain light grey background, sharp focus, high detail skin, photorealistic" \
    --negative-prompt="computer graphics, cgi, low quality, blurry, illustration, cartoon, old, wrinkled, \
            smiling, teeth, tilted head, looking away, glasses, hat, hair over face" \
    --steps 16 --output=/data/NAME.png

# 2. upscale
docker run --rm --gpus all -v "$PWD/created/faces:/data" sinanozel/upscaler:realesrgan-cuda upscale \
    --file /data/NAME.png --scale 4 --output /data/NAME.x4.png

# 3. landmarks   (writes created/faces/NAME.x4.landmarks/)
./run face_landmarks created/faces/NAME.x4.png

# 4. fit         (writes the face texture and created/faces/NAME.fit/)
./run face_fit created/faces/NAME.x4.landmarks --name NAME
```

Replace `<who>` with a plain description, such as "a young woman in her twenties, freckles, green eyes". Don't name real people or franchises.

## What you get

- `packs/core/groups/female_medium_humanoid_m/faces/NAME.png`: the face texture, and `NAME.front.png`, the face's own picture (sharper; docs/agents/face_from_photo.md, step 6).
- `created/faces/NAME.fit/sliders.yaml`: the slider values.
- `created/faces/NAME.fit/compare.png`: the portrait, the bare head and the fitted head, side by side.
- `fill.png`: the portrait's plain skin near the outline that was left to the head's skin.
- `mask.png`: where the portrait was painted.

## Using a face

```yaml
group: female_medium_humanoid_m
body: young_human
skin: young_human
head: young_human
face: NAME
sliders: {...}        # copied from created/faces/NAME.fit/sliders.yaml
```

To see it: `./run viewer --interior=testbed/interiors/photo_faces` (also `photo_faces_2` and `elves`).

## Things to know

- Run the GPU steps (1–2) one at a time, and never while the game is running.
- The portrait must be front-on, with a neutral face, even light, and hair off the forehead and ears. Shadows and expressions get baked into the skin.
- Only the front of the face is fitted. The ears, scalp and sides keep the head's own skin, tinted to the portrait's colour.
- A slider at ±1.00 in the fit's log has hit its limit: the portrait wants more than the slider gives.

For putting face generation into the game itself, see [face_generation_in_game.md](face_generation_in_game.md).
