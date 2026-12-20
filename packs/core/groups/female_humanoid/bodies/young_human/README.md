# young_human: mass

The mass the game gives this body, worked out from the volume inside the skin and a density per body
part (docs/formats/sliders.md, Physics). These numbers are stored in mesh.glb, and they change if the
body or the sliders are imported again.

## Body alone

| Slider | at -1 | at 0 | at 1 |
| --- | --- | --- | --- |
| weight | 40.2 kg | 46.9 kg | 53.1 kg |
| upper_body_tone | 48.4 kg | 46.9 kg | 47.1 kg |
| lower_body_tone | 49.7 kg | 46.9 kg | 45.6 kg |
| breasts | 46.6 kg | 46.9 kg | 49.2 kg |
| waist | 44.8 kg | 46.9 kg | 49.2 kg |
| belly | 46.7 kg | 46.9 kg | 48.2 kg |
| hips | 44.9 kg | 46.9 kg | 52.0 kg |
| thighs | 45.5 kg | 46.9 kg | 49.6 kg |

Each row moves one slider and leaves the others at 0. Moving several adds up their changes.

## With a head

| Head | Head's mass | Whole NPC at weight -1 | at 0 | at 1 |
| --- | --- | --- | --- | --- |
| young_human | 2.8 kg | 43.0 kg | 49.7 kg | 55.8 kg |
| carla | 4.3 kg | 44.5 kg | 51.2 kg | 57.4 kg |
| claudia | 4.2 kg | 44.4 kg | 51.1 kg | 57.3 kg |

Garments add no mass.
