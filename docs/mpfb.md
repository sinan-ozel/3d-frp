# Make your own people with MPFB

How to make a person in Blender with MPFB, and turn them into a **group** that the engine can load: a kind of people (elves, villagers, orcs) who share one skeleton, one set of animations and one neck seam, so that any head of the group fits any body of it. No Blender experience is needed.

MPFB ("MakeHuman Plugin For Blender") is free. You set the body with sliders, pick skin, eyes and hair from a library, export one file, and run one command.

## 1. Set up, once

You need [Blender](https://www.blender.org/download/) 4.2 or newer, Docker for step 4, and Godot and .NET for step 5 (versions: [versions.yaml](../versions.yaml)).

**Install MPFB.** In Blender: `Edit > Preferences > Get Extensions`, search for `MPFB`, click `Install`. If Blender asks to allow online access, allow it.

**Find its panel.** Put the mouse over the 3D view and press `N`. A panel opens on the right, with a column of tabs on its edge. Click the tab `MPFB`. Everything below named in `this style` is in that tab, unless it says `File` or `Edit`. The tab is a long list of folded sections, such as `New human`, `Model`, `Rigging` and `Apply assets`: scroll down to find one, and click its name to unfold it. `New human > From scratch` means: unfold `New human`, then `From scratch` inside it.

**Download the assets.** MPFB comes without skins, eyes or clothes. Get these packs from the [MakeHuman asset pack page](https://static.makehumancommunity.org/assets/assetpacks.html), as zip files. Do not unpack them.

| Pack | Has |
| --- | --- |
| MakeHuman system assets | needed: skins, eyes, eyebrows, eyelashes, teeth, tongue, some hair and clothes |
| Underwear 01 | underwear, mostly women's |
| Skins 01, Skins 02 | more skins, optional |

**Load each pack.** `Apply assets > Library Settings > Load pack from zip file`, and pick the zip. If the new assets do not show up, restart Blender.

## 2. Make a person

Start from an empty scene: press `A` in the 3D view, then `Delete`.

Keep to this order. The rig has to come before the eyes and clothes, because MPFB attaches things to the rig only as they are loaded.

1. **Body.** Two ways, with the same result in the end:
   - **Quick:** in the box `Start here`, at the top of the tab, click `Create default human`. You get an average person, neither man nor woman, and set gender, age and the rest in the next step.
   - **From scratch:** unfold `New human`, then `From scratch`. Choose the options there first, above all `Gender`, which starts as neutral: under `Phenotype` the gender, age, muscle, weight, height, proportions and race, and under `Breast` the size and firmness. Leave the height at average. Then click `Create human`, at the bottom. The options only count when you click: changing them afterwards does nothing to a person already made, but the next step can still change everything.
2. **Shape.** With the body selected, scroll down past `Start here` and open `Model`: click its name to unfold it. Its part `phenotype` has gender (0 is a woman, 1 a man), age, muscle and weight; the parts below it shape the face and body in detail. Keep the height near the middle: the top of the slider gives people of 2.3 m. Finish this before the next steps.
3. **Rig.** `Rigging > Standard rig`. Set `Rig` to **`Mixamo (unity extensions)`** and click `Add standard rig`. `Default` works too: the importer changes it to this one. The others will not do: they lack the eye and jaw bones.
4. **Skin.** Click the body to select it. `Apply assets > Skins library`, and click `Load` at one of them.
   **Still grey, like clay?** Blender starts in a view that hides textures. With the mouse over the 3D view, press `Z` and choose `Material Preview`, or click the third of the four small ball icons at the top right of the 3D view.
5. **Face.** In the same way, one each from `Eyes library`, `Eyebrows library`, `Eyelashes library`, `Teeth library` and `Tongue library`. Do not skip the teeth and tongue, or the open mouth is empty.
6. **Hair.** `Hair library`, or none.
7. **No clothes.** What the person wears in this export becomes part of the body for good. Leave it undressed, and add clothes afterwards with one command each, straight from a download ([docs/formats/garments.md](formats/garments.md)).

If you picked the wrong thing, click `Unequip` at it.

**Clothes from elsewhere**, only if you want to change them in Blender before making garments of them. An item downloaded on its own from the MakeHuman community collection (`./run makehuman find`) is a few files in a folder, one of them ending in `.mhclo`. Load it with `Apply assets > Load MHCLO > Load clothes from file`.

**Do not** edit the body mesh by hand, subdivide it, or use anything from `Topologies library`. The face shapes are matched to MPFB's own mesh, and the command stops if it has changed.

Save the scene as a `.blend` file, so you can come back to it.

## 3. Export

1. Put the mouse over the 3D view and press `A`, so that everything is selected: body, rig, eyes, hair.
2. `File > Export > glTF 2.0 (.glb/.gltf)`.
3. In the settings on the right:
   - `Format`: `glTF Binary (.glb)`
   - `Include > Limit to`: `Selected Objects` on
   - `Data > Mesh`: **`Apply Modifiers` off**, as it is by default. The file then holds the invisible shapes that MakeHuman clothes hang on, so downloaded clothes can be put on this body without Blender.
4. Save the file into the repository's `downloaded/` folder, for example `downloaded/lyra.glb`.

## 4. Turn it into a group

From the repository's folder, in a terminal:

```bash
./run mpfb downloaded/lyra.glb --pack mods/my_people --group elf --name lyra --sex female
```

- `--pack`: your mod's folder. It is created if it is new. Use `packs/local` for something you only want to try: git ignores it.
- `--group`: the group's name. It has to be new: the core pack's six groups, `female_medium_humanoid_s` to `male_medium_humanoid_l`, are taken.
- `--name`: this person's name. Lowercase letters, digits and underscores.
- `--sex`: `female` or `male`, for a new group only: the group's body sliders (weight, muscle tone, breasts, belly, hips, thighs) are MakeHuman's own, for women or for men. A group named with `female` or `male` needs none.

It takes a few minutes, and ends with `passed`. It wrote:

```text
mods/my_people/
├── pack.yaml
├── groups/elf/
│   ├── reference/neck/     where heads and bodies meet
│   ├── skeleton/           the bones every elf shares
│   ├── animations/         84 clips, converted from the core group
│   ├── expressions/        51 face shapes: blinks, smiles, mouth shapes for talking
│   ├── sliders/            the sliders: weight, tones, breasts, belly, hips, thighs, nose width
│   ├── heads/lyra/         her head, with eyes, teeth and hair
│   ├── faces/lyra.png      its texture
│   ├── bodies/lyra/        her body, and what clothes hang on (makehuman.glb)
│   └── skins/lyra.png      its texture
└── npc/lyra.yaml           lyra herself: which head, body and textures
```

If it stops instead, the message says what to click in Blender. The common ones:

| The message says | Do this |
| --- | --- |
| `already has heads/lyra, …` | The group has someone of that name. Give a new `--name`, or add `--overwrite` to replace her |
| `no rig` | Add the rig, or select everything before exporting |
| `the rig is neither 'Mixamo (unity extensions)' nor 'Default'` | Delete the rig, select the body, add the right one |
| `not attached to the rig` | Those items were loaded before the rig. `Unequip` them and load them again |
| `has no texture` | In `Library Settings`, set the skin, clothes and eyes types to `MakeSkin (PBR)`, and load the item again |

## 5. Look at her

A person has to stand in a room. Make a room in your mod by borrowing the test room:

```bash
mkdir -p mods/my_people/interiors/look
cp packs/testbed/interiors/test_room/mesh.glb mods/my_people/interiors/look/
```

and write `mods/my_people/interiors/look/placements.yaml`:

```yaml
lamp1: {object: core/static/lamps/ceiling_lamp, at: [-0.9, 3.0, 2.0]}
lamp2: {object: core/static/lamps/ceiling_lamp, at: [0.9, 3.0, 2.0]}
lyra:  {npc: my_people/npc/lyra, at: [0.0, 0.0, 0.8]}
```

Then:

```bash
./run viewer --interior=my_people/interiors/look
```

Key `1` looks at her face, `R` goes back. To see her move and talk, add lines to `npc/lyra.yaml`, such as `animation: walk_loop` (a file in `groups/elf/animations/`) or `face_animation: talk_test`. The viewer reloads when you save.

## 6. Add more people to the group

Make another person in the same way, export, and run the command with the same `--pack` and `--group` and a new `--name`:

```bash
./run mpfb downloaded/mei.glb --pack mods/my_people --group elf --name mei
```

Only a head, a body and an NPC file are added. Now any head goes with any body: in an NPC file, write `head: mei` and `face: mei` next to `body: lyra` and `skin: lyra`.

- **Nothing is replaced by accident.** If the group already has a head or body of that `--name`, the command stops before it writes anything. To redo a person after changing them in Blender, run the same command with `--overwrite`. An NPC file that exists is always left as it is.
- `--only head` or `--only body` adds just that one.
- `--only skin` adds another skin for a body the group has. In Blender, open the person again, change only the skin, and export under another file name. Keep the shape, the clothes and the export settings as they were:

  ```bash
  ./run mpfb downloaded/lyra_dark.glb --pack mods/my_people --group elf --name lyra_dark --only skin
  ```

  Then write `skin: lyra_dark` in the NPC file of anyone with lyra's body. If the skin fits no body in the group, the command says so and writes nothing. The clothes are in the same picture, so they come with it.
- **The first person sets the group's proportions.** Later ones are fitted to the same skeleton, so they come out equally tall, with the same length of arms and legs. Build, muscle and face are kept. For dwarves next to elves, make a second group.
- Keep men and women in separate groups if their skeletons should differ, as the core pack does.

## Underwear, painted on

MakeHuman has no skin with plain underwear, only the "special suits". So the underwear is painted into any skin, in the outline of clothes you pick. It needs no Blender, and works for every complexion:

```bash
./run makehuman get 3006
M=downloaded/makehuman K=packs/core/groups/female_medium_humanoid_m
for s in young_human darker_complexion; do
  ./run paint_skin $K/skins/$s.png $M/community/3006_sports_bra/*.mhclo $M/pants01/clothes/cortu_jeans_shorts/*.mhclo --body $K/bodies/young_human
done
```

- It replaces the skin's picture. Run it again after every `./run mpfb` that writes the skin.
- `--smooth-chest`, once per woman's body, rounds off the nipples in the mesh. Garments still fit.
- `--colour "#5d6470"` changes the colour.
- For a man, give only briefs, such as `./run makehuman get 3461` (Boxer Briefs by WojackOWL, CC-BY: the credit goes into the skin's `provenance.yaml`).

## A man, in two complexions

How the core pack's group `male_medium_humanoid_m` was made, as an example of the whole path. An MPFB man did not fit the older core group `man` (since removed), so he started a group of his own.

1. Make him as in step 2: `Gender` at 1, `Height` near the middle (about 1.7 to 1.8 m). Load a male skin, such as `young caucasian male`, and eyes, eyebrows, eyelashes, teeth and tongue. No clothes.
2. Save the `.blend` file: the second complexion needs the same person.
3. Export as in step 3 (`Apply Modifiers` off), as `created/male_base.glb`.
4. In the same scene load another skin, such as `young african male`, and change nothing else. Export as `created/male_darker_complexion.glb`.
5. Run:

```bash
./run mpfb created/male_base.glb --pack packs/core --group male_medium_humanoid_m --name young_man
./run mpfb created/male_darker_complexion.glb --pack packs/core --group male_medium_humanoid_m --name darker_complexion --only skin
./run mpfb created/male_darker_complexion.glb --pack packs/core --group male_medium_humanoid_m --name darker_complexion --only head
```

   The last line adds the face that goes with the darker skin. Leave it out if only the body's skin is wanted.

6. Paint his underwear, right after every import, so that the bare skin is never committed:

```bash
./run makehuman get 3461
K=packs/core/groups/male_medium_humanoid_m
for s in young_man darker_complexion; do
  ./run paint_skin $K/skins/$s.png downloaded/makehuman/community/3461_boxer_briefs/*.mhclo --body $K/bodies/young_man
done
```

   Delete `packs/core/npc/`, which the import writes: the core pack has no people of its own.

7. Dress him: [docs/formats/garments.md](formats/garments.md), with `--group male_medium_humanoid_m`.

## Licences

What you make is yours to share. MakeHuman's base mesh, sliders, rigs and system assets are [CC0](https://creativecommons.org/publicdomain/zero/1.0/), which asks for nothing, and MPFB's authors make no claim on what you create with it. MPFB's own program code is GPLv3, but that covers the add-on, not your characters, and none of it is in this repository.

**Other people's clothes, hair and skins have their own licences.** Each asset's page or pack lists one. CC0 is free to use. CC-BY needs a credit, which you pass to the command once per asset, and which is kept in the `provenance.yaml` files:

```bash
./run mpfb ... --credit "Boxer Briefs by WojackOWL, CC-BY-4.0, <address of the asset's page>"
```

Leave out anything marked non-commercial (NC) or with no licence, if you want to share your mod.

## Known limits

- Straps that MPFB lays very close to the skin can sink into it in places.
- A group has 51 of the 52 ARKit face shapes: `tongueOut` is left out, as in the core groups.
