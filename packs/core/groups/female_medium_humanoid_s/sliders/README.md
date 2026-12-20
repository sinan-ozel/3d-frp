# Sliders of female_medium_humanoid_s

What each slider does: [docs/formats/sliders.md](../../../../../docs/formats/sliders.md).

## Height

| `height` | The woman's height, barefoot and standing straight |
| --- | --- |
| -1 | 143 cm |
| -0.5 | 151 cm |
| 0 | 159 cm |
| 0.5 | 167 cm |
| 1 | 176 cm |

- The range is the same in all three clothing sizes, `_s`, `_m` and `_l`.
- It overlaps with that of the men (`male_medium_humanoid_*`), 155 to 191 cm, from 155 to 176 cm.
- `height` has no shape key in `mesh.glb`: the engine makes the bones longer or shorter (`engine/adapter/NpcBones.cs`). The head keeps its size. Clothes, collision shapes and mass follow.
- Mass goes with the square of height. In size `_m`, `young_human` with her own head weighs 38.9 kg at -1, 49.7 kg at 0 and 61.9 kg at 1, with every other slider at 0.

![Men and women at height -1, 0 and 1](../../../../../docs/formats/heights.png)

Left to right: a man and a woman at `height` -1, at 0 and at 1.
