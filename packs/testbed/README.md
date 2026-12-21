# testbed pack

The smallest pack that exercises the platform's contracts, built from generated assets with known geometry.

- `interiors/test_room/`: one room, one table, one ceiling lamp.
- `interiors/female_medium_humanoid_m/`: only the front row, which loads faster: `./run viewer --interior=testbed/interiors/female_medium_humanoid_m`.
- `interiors/wardrobe/`: the garments of `female_medium_humanoid_m` in fourteen outfits (`npc/wardrobe/`): `./run viewer --interior=testbed/interiors/wardrobe`.
- `interiors/people/`: the bodies of `female_medium_humanoid_m` and `male_medium_humanoid_m` in both complexions, in their painted underwear: `./run viewer --interior=testbed/interiors/people`.
- `interiors/running/`: a man and a woman in their painted underwear, jogging on the spot, to watch how bodies move: `./run viewer --interior=testbed/interiors/running`. J turns the swinging of their soft parts off and on, L is slow motion. Add `--collisions` for the collision shapes.
- `interiors/running_sizes/`: the same in every clothing size, the women S, M and L, then the men.
- `interiors/running_tops/`: the crop top, which swings with the body, in S, M and L, next to a halter top, which does not.
- `interiors/overlays/`: leggings and tights painted onto the skin (overlays). Front row, size M: black and navy leggings, black tights under shorts, tan tights at 30% and 40% under a tunic and barefoot, to show the feet. Back row: sizes S and L, then two men: `./run viewer --interior=testbed/interiors/overlays`.
- `interiors/hair_women/`, `interiors/hair_men/`: the MakeHuman hairs of the group on the MPFB head, size M (the women's room has the pigtails too), half of them dancing so long hair swings. J stops the swinging: `./run viewer --interior=testbed/interiors/hair_women`.
- `interiors/hair_women_2/`, `interiors/hair_men_2/`: the 14 rigged hairs from Sketchfab, on women and on men, likewise.
- `interiors/hair_colours/`: the palette's 12 hair colours on one hairstyle, black to ginger in front, strawberry blond to white behind.
- `interiors/wardrobe_fantasy/` and `interiors/wardrobe_modern/`: more of them, in ten and fourteen outfits.
- `interiors/wardrobe_tops/`: the tops no other wardrobe wears, in eight outfits. With the three wardrobes, every garment of `female_medium_humanoid_m` is worn.
- `interiors/sizes_female/`: the same three outfits on `young_human` in each clothing size, `female_medium_humanoid_s`, `_m` and `_l`, left to right.
- `interiors/wardrobe_male/`: every garment of `male_medium_humanoid_m` in eight outfits, on its six heads.
- `interiors/sizes_male/`: the same three outfits on `young_man` in each clothing size, `male_medium_humanoid_s`, `_m` and `_l`, left to right.
- Every outfit at the sliders' ends, alone, front and back: `./run viewer --interior=testbed/interiors/wardrobe --sweep=build/sweep/wardrobe`, then `./run sweep_sheets build/sweep/wardrobe` for one picture per outfit, `build/sweep/wardrobe/<outfit>.png`.
- `static/tables/test_table/`, `static/lamps/ceiling_lamp/`, `static/toys/bouncy_ball/`
- `npc/`: three NPCs on the body of `young_human` from `core/groups/female_medium_humanoid_m`, each with a different head (her own, Carla's and Claudia's), in a row at the front of the room under two lamps. They test the neck contract: shape, shading and skin colour across the seam. In the viewer, keys 1 to 3 look at each one. Behind the table, four more on the body of `young_man` from `core/groups/male_medium_humanoid_m`, each with a man's head (four unrigged scans, recovered into that group), under two more lamps; keys 4 to 7 look at them.

Regenerate with `./run testbed_assets`. View with `./run viewer`.
