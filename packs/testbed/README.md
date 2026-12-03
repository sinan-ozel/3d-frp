# testbed pack

The smallest pack that exercises the platform's contracts, built from generated assets with known geometry.

- `interiors/test_room/`: one room, one table, one ceiling lamp.
- `static/tables/test_table/`, `static/lamps/ceiling_lamp/`, `static/toys/bouncy_ball/`
- `npc/`: five NPCs on Carla's body from `core/groups/woman`, each with a different head (her own, Claudia's, and three unrigged scans), in a row at the front of the room under two lamps. They test the neck contract: shape, shading and skin colour across the seam. In the viewer, keys 1 to 5 look at each one. Behind the table, five more on the ecorche body from `core/groups/man`, each with a man's head (Eric's and four unrigged scans), under two more lamps; keys 6 to 9 and 0 look at them.

Regenerate with `./run testbed_assets`. View with `./run viewer`.
