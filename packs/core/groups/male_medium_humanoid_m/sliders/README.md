# Sliders of male_medium_humanoid_m

What each slider does: [docs/formats/sliders.md](../../../../../docs/formats/sliders.md).

## Height

| `height` | The man's height, barefoot and standing straight |
| --- | --- |
| -1 | 155 cm |
| -0.5 | 164 cm |
| 0 | 173 cm |
| 0.5 | 182 cm |
| 1 | 191 cm |

- The range is the same in all three clothing sizes, `_s`, `_m` and `_l`.
- It overlaps with that of the women (`female_medium_humanoid_*`), 143 to 176 cm, from 155 to 176 cm.
- `height` has no shape key in `mesh.glb`: the engine makes the bones longer or shorter (`engine/adapter/NpcBones.cs`). The head keeps its size. Clothes, collision shapes and mass follow.
- Mass goes with the square of height. In size `_m`, `young_man` with his own head weighs 48.0 kg at -1, 61.4 kg at 0 and 76.5 kg at 1, with every other slider at 0.

![Men and women at height -1, 0 and 1](../../../../../docs/formats/heights.png)

Left to right: a man and a woman at `height` -1, at 0 and at 1.
