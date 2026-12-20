# testbed pack

The smallest pack that exercises the platform's contracts, built from generated assets with known geometry.

- `interiors/test_room/`: one room, one table, one ceiling lamp.
- `interiors/female_humanoid/`: only the front row, which loads faster: `./run viewer --interior=testbed/interiors/female_humanoid`.
- `interiors/wardrobe/`: the garments of `female_humanoid` in fourteen outfits (`npc/wardrobe/`): `./run viewer --interior=testbed/interiors/wardrobe`.
- `interiors/people/`: the bodies of `female_humanoid` and `male_humanoid` in both complexions, in their painted underwear: `./run viewer --interior=testbed/interiors/people`.
- `interiors/wardrobe_fantasy/` and `interiors/wardrobe_modern/`: more of them, in ten and fourteen outfits.
- `static/tables/test_table/`, `static/lamps/ceiling_lamp/`, `static/toys/bouncy_ball/`
- `npc/`: three NPCs on the body of `young_human` from `core/groups/female_humanoid`, each with a different head (her own, Carla's and Claudia's), in a row at the front of the room under two lamps. They test the neck contract: shape, shading and skin colour across the seam. In the viewer, keys 1 to 3 look at each one. Behind the table, five more on the ecorche body from `core/groups/man`, each with a man's head (Eric's and four unrigged scans), under two more lamps; keys 4 to 8 look at them.

Regenerate with `./run testbed_assets`. View with `./run viewer`.
