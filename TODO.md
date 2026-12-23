# TODO

## MPFB import (`./run mpfb`)

Today it accepts one of MPFB's rigs, `Mixamo (unity extensions)`. See [docs/mpfb.md](docs/mpfb.md).

- [ ] **Support the `Default` and `Default (no toes)` rigs.** First, because `Default (no toes)` is what MPFB selects by itself, so it is the one people will have by accident. Both have eye and jaw bones.
  - a bone map for its names
  - it has far more bones than our skeleton (several per limb and in the face): merge their weights into the standard bones
  - without toes: place the toe bones from the foot, and give them weights
- [ ] **Support the `Game engine` rig.** For people who already have characters on it.
  - a bone map for its Unreal-style names
  - it has no eye or jaw bones: place them from the mesh, which is always MPFB's base mesh

Not planned: `OpenPose` as a rig to import. It has no finger bones, and it is a set of points for describing poses, not a skeleton for animating. It could be useful one day for something else: turning poses found in photos or video into animation clips.

## Characters

- [x] **A man's body** (Sinan). Made with MakeHuman (MPFB), undressed, as a new group `male_medium_humanoid_m`: an MPFB body does not fit the group `man`, whose proportions come from a scan. Steps: [docs/mpfb.md](docs/mpfb.md), "A man, in two complexions".
- [x] **The man's darker complexion** (Sinan). The same person exported again with another skin, and imported with `--only skin`.
- [x] **Retire the group `man`.** Removed: no NPC used it, and its four scanned heads are in the `male_medium_humanoid_*` groups. Its head `eric` and body `ecorche` went with it.
- [ ] **Heads without hair.** A head is the head alone: `human_group head` keeps the source's hair today, and should cut it off and leave the scalp. The heads made with MPFB are bald already and take hair from the hair folders; this is for heads from other sources. A source whose hair is part of the same surface as the head (most scans and generated models) cannot give a head.
- [ ] **More heads and bodies for fantasy races**: elves, half-orcs, tieflings, satyrs, dwarves; and perhaps cartoonish ones. Bodies on the same skeleton join an existing group; others need groups of their own.
- [ ] **A face from a photo**, for `young_human` only (female M): [docs/face_generation.md](docs/face_generation.md) in short, [docs/agents/face_from_photo.md](docs/agents/face_from_photo.md) in full. A generated passport photo gives a face texture and values for 42 face sliders (nose, mouth, lips, eyes and lids, chin, jaw, cheeks, temples, brows, face width). 36 generated faces (`testbed/interiors/photo_faces`, `photo_faces_2`) and six elves (`testbed/interiors/elves`).
  - [x] young_human rests slimmer (`./run sliders shape`): it was broad, long-chinned and low-browed against every portrait
  - [x] the eyeballs move with `face_width` and `eye_distance` in the fit, as in the game: their whites no longer show at the outer corners
  - [x] the portrait's shaded edge: a magic wand from eight points round the outline selects it, and it is brightened to the lit skin's colour (`edge_fill`, `deshade`)
  - [x] temple width, left and right
  - [x] refit every face after the changes above (the elves, f01 to f36, photo_test) and copy the sliders into their NPC files
  - [x] the chin cut off: not the neck seam (the same head on a contract with the seam 2.5 cm lower at the sides looked the same) but young_human's shape, which had taken the chin 20 mm up and the jaw's angle 13 mm up; shaped again, milder (docs/formats/sliders.md)
  - [x] the elves' eyes turned up: `eye_tilt` +0.5 (6 degrees) and `upper_lid_tilt` +0.3 over the fitted values, as the generated portraits are not (a refit takes them off again)
  - [ ] **the texture blend**: where the portrait's face meets the rest of the head's texture, the join still shows; blend the two (colour and detail) so the face does not look pasted on
  - [ ] **more texture for the face**, for close-ups: the face takes about 350 pixels across of the head's 2252 × 3080 texture, and a portrait has about 1000. Lay out the head's UVs again so the face fills most of it (with the neck seam: both change the head, and every face texture and derived head is baked again); a shared skin-detail normal map for pores; full size only for close and close-up NPCs (Video memory); larger portraits (2048) after that
  - [ ] skin hue: the head's and the body's skin matched to the portrait's colour; a grey or blue elf has a face unlike its body
  - [ ] the other heads (`sliders refresh`); the eye colour; pointed ears (elves); teeth show at the mouth's sides
  - texture only for depth: nothing measures how far the nose, chin or brow stand out
  - photos of real people only with their consent; a generated face can still look like someone real by chance
- [ ] **Groups that are not human.** The engine plays any skeleton; the import tools ask for a humanoid one. Add an importer for one-piece creatures (deer, dragon), whose file brings its own skeleton and clips.

## What characters wear

- [x] **Garments (Path B)** ([docs/formats/garments.md](docs/formats/garments.md)): clothes and armour as separate meshes, with the skin under them left out.
- [x] **A library of garments**, with pants, shoes, boots and armour: 72 for the woman and 19 of them for the man, in each clothing size, listed in [packs/core/README.md](packs/core/README.md).
- [x] **Garments on a second body.** A group is one clothing size, so every body in it should wear the group's garments as fitted (a satyr next to a human: same skeleton, same size, another mesh). The body contract ([docs/formats/body_contract.md](docs/formats/body_contract.md), a draft) checks a new body against the group's reference body: skeleton, sliders, weights, shape by zone, and girths within the size. On a body a garment was not fitted to, the engine works out the skin it covers when the NPC is loaded (`CoverFit.cs`).
  - [ ] even out the men's sizes: `_s` and `_m` have nearly the same chest (96.6 and 97.3 cm) and `_l` jumps to 111.6; or set the bands from a size table instead of from the reference bodies
- [ ] **Groups by size.** Name groups by sex, D&D 5e size and clothing size.
  - [x] rename `female_humanoid` to `female_medium_humanoid_m`
  - [x] make `female_medium_humanoid_s` and `female_medium_humanoid_l`, with their garments. Neighbouring sizes meet at their borders: the lightest `_m` is the heaviest `_s`, and the heaviest `_m` the lightest `_l`, so an NPC can be moved to the next size, perhaps even in the game. Made by `./run sliders size` from the `_m` group (docs/formats/sliders.md).
  - [x] the same three for men, `male_medium_humanoid_s`, `_m` and `_l`, with their garments
  - [ ] later: `(male|female)_small_humanoid_(s|m|l)`, for hobbits, halflings, gnomes, dwarves, perhaps goblins. They do not meet the medium groups at the borders; keep their ranges reasonable. Needs bodies and garments that fit them; not every conversion may work.
- [ ] **Bone weights of their own for each group**, if the look asks for it: men and women have the same peak weights on every bone today, and the three sizes the same weights throughout. The breast bones stay on the man. `_s` and `_l` are copied from `_m`, so a size's own weights need a step in `./run sliders size`, or they are lost when it runs again; garments take the body's weights, so they are fitted again after.
  - [x] breasts and buttocks swing on `_m`, as `skeleton/soft_bones.yaml` says (docs/formats/sliders.md, Swing)
  - [x] the same for `_s` and `_l`, each with numbers of its own, its soft bones moved along with the skin
  - [x] garments hold the swing still unless `garment.yaml` says `swing: true` (docs/formats/garments.md); only `crop_top` does
  - [ ] let the sliders change the swing: more with `breasts` and `weight`, less with the tones
- [x] **A height slider** for real-life heights: 155 to 191 cm for men, 143 to 176 cm for women, the same for every clothing size. It scales the bones and what is on them in the engine (`NpcBones`), collision shapes and mass too.
  - [ ] still to scale with it: walking speed and step height
- [ ] **Weight to the end of the healthy range for women too**, as for men (75 kg at 173 cm is a body mass index of 25; for her 159 cm that is 63 kg, and `_m` at 1 is about 53). Changes the shape of `_l`, so her 72 garments are fitted again in all three sizes.
- [ ] **Tucked in or left out.** A top and trousers both reach the waist, so one shows through the other. The NPC file could say which is tucked in; that one would lose its triangles under the other. Not designed yet.
- [ ] **Keys that add up.** Each garment key is fitted at its own slider alone; when several move the same place (weight and breasts under the bust), the cloth stands further off than any one key, up to 60–80 mm on a loose T-shirt at every slider at 1. Under a short top the hole left by the skin it hides then shows from below. Fit the sums too, or limit a key where others already move the cloth.
- [x] **Slider multiplier** for a garment that widens too much or too little: `slider_multiplier.weight.x` in `garment.yaml` (docs/formats/garments.md).
- [x] **Garments straight from a MakeHuman download**, with one command and without Blender.
- [x] **Family-friendly skins**, before anything is pushed. Plain underwear is painted into the skin itself ([docs/mpfb.md](docs/mpfb.md), "Underwear, painted on"); no garment or layer is added.
  - [x] both skins of `female_medium_humanoid_m`, and the body's mesh smoothed under it
  - [x] the same for the man: both skins of `male_medium_humanoid_m`, with briefs
  - [x] remove the undressed skins from the local commits
  - [x] replace the history on GitHub (force-pushed; GitHub keeps the old Git LFS files, which no commit points to)
- [ ] **Overlays (Path A):** skin-tight clothes, painted onto the skin: a texture, no mesh ([docs/formats/garments.md](docs/formats/garments.md), Overlays).
  - [x] the overlay kind: `<group>/overlays/`, slots of their own, drawn over the body in the engine, see-through where the texture is; `./run overlay band` paints a band of the body for every group
  - [x] `leggings` (to the ankle: black, navy) and `tights` (sheer, feet too: black, tan at 30% and 40%), in every group (`testbed/interiors/overlays`)
  - [ ] sheer tights look denser at the body's outline, where the eye sees through more cloth: a shader that adds opacity at grazing angles
  - [ ] tattoos: an easy way to place a picture on the body (a decal from the viewer, baked into the overlay's layout)
  - [ ] put on and take off at runtime, with garments
  - Candidates already found in MakeHuman's packs:
  - skinny jeans and disco pants, striped shirt, tube top, crop tops (pants02, shirts02, shirts03)
  - hero, heroine, body and skin suits, wetsuit, triathlon suit (suits02, suits03)
  - over-knee boots that fit like stockings (shoes01)
  - motorcycle pants, riding breeches, sports tights, leotards (community 836, 1565, 3551, 3575)
  - in the library already, but tight enough to become overlays: `halter_top`, `bodice`
- [ ] **Drapes (Path C):** clothes that swing, with physics and collision. It should need no work per garment: import, choose slots, done.
  - [ ] first experiment, hanging cloth (`--hang`, docs/formats/garments.md): the long full skirt in female M hangs on chains that the engine moves as one cloth (`DrapeCloth.cs`), and the legs push it straight out from the hips; standing and walking good; then the other sizes
  - [x] stiff along the thighs, loose at the hips, softer from the knees down (`BendThigh`): the upper skirt swings out as one panel, and the thigh no longer comes through at its top
  - [x] short skirts looked like shorts in a stride and tore open at the front: the four minis now hang on short chains (2-3 bones, drape.py LONG 0.05), all above the knee, so all stiff (BendThigh); the thigh pushes the front out as one panel. Weights spread round the body were tried first and undone
  - [ ] cannot run in it: `running: false` in `garment.yaml` (`long_full_skirt`, `tiered_skirt`) is written but not read; the engine should keep an NPC wearing it to walking. Jogging in a long skirt is not worth making work
  - [ ] skirts in layers (`tiered_skirt`): the layers come apart where they stand out from the chains; hard, later
  - [ ] skirts, by length (mini: `waist,thighs`; knee and longer: also `legs`) and fullness (pencil and straight: garments; A-line, full, tiered: drapes). In female M: the jeans skirt (445, punkduck, CC-BY) and skirts01 (CC0): `tartan_mini_skirt`, `pleated_mini_skirt`, `tiered_mini_skirt` and `lace_ruffle_skirt` and `tiered_skirt` all hanging. Knee-length, hung with `--hang knee --bulge 0.015` (stiff panels from the hips to the knees): `pencil_skirt` (2581) and `asymmetrical_skirt` (1252), both Elvaerwyn, CC-BY. `polka_dot_skirt` (780, punkduck) hangs.
  - [ ] the denim skirt from Sketchfab (downloaded/clothes/jeans_skirt.glb, CC-BY): the first garment not made for MakeHuman's base mesh, so it needs placing on the body; also the black mini dress and sweater dress there
  Candidates:
  - monk robe, wizard robe, long open cardigan (suits02, suits03, shirts02)
  - ruffled flares and elephant pants (pants02)
  - skirts and dresses (skirts01, skirts02, dress01 to dress03)
  - medieval: viking dress, celtic skirt and bodice, chitons, medieval dress, ponchos, capes (community 143, 12, 1962, 1379, 64, 2048)
  - trench coat (community 1815)
  - leather jacket and denim jacket over a T-shirt (community 1203 with 1955, and with 954): two layers in one mesh, so the shirt shows through the jacket when the sliders move. Removed from the library until then-
- [x] **Hair**, as a kind of its own ([docs/formats/hair.md](docs/formats/hair.md)): `<group>/hair/<name>/`, `hair: name` and `hair_colour: auburn` in an NPC file. 38 hairs, in every size: 23 from MakeHuman's community (CC0, CC-BY), 11 for men, 11 for women and the afro for both; 15 rigged hairs from Sketchfab (CC-BY) with chains of their own, the pigtails for women and 14 for women and men alike (`testbed/interiors/hair_men`, `hair_women`, `hair_men_2`, `hair_women_2`). Long hair swings on chains of its own and collides with the body.
  - [x] neutral grey pictures and a palette of 12 colours, `<pack>/hair_colours/` (`testbed/interiors/hair_colours`)
  - [x] every hair classified: `length` 0 shaved to 5 waist, let down, and `hair_texture` straight, wavy or curly
- [x] **Overlays in colours**: a neutral picture per overlay and a palette of 19 cloth colours, `<pack>/cloth_colours/`; `tights (navy)`, `tights (tan, 40%)` in an NPC file (`testbed/interiors/overlay_colours`)
  - [ ] changing hair by those: within one texture and length, loose, ponytail and bun without a hairdresser; a cut makes it shorter, and it grows back over time
  - [ ] eyebrows coloured like the hair, from the same palette
  - [ ] chains that collide with garments too (collars, hoods), and a high ponytail that swings from where it is tied
  - [ ] hair on the scanned heads: they keep the hair in their surface, so they take none
- [ ] **Beards and moustaches**, as a kind of their own, `<group>/facial_hair/<name>/`, with `facial_hair: name` in an NPC file, in the hair's colour by default (neutral pictures, the same palette). 18 in MakeHuman's community (Facialhair), for the men's groups in every size.
  - [ ] they move with the mouth: the face clips move it with shape keys (`jawOpen`, `mouthPucker`, ...; docs/formats/face_clips.md), so a beard needs the same keys. Make each key from the head's: every beard vertex moves as the skin under it does, as garments follow the body's sliders
  - [ ] fitted per head: the MakeHuman ones hang on the base mesh, so they fit the MPFB heads (`young_man`, `darker_complexion`); the two scanned heads (`black_tee`, `trekker`) are shaped differently
  - [ ] a length, as for hair: 0 stubble to 3 full, for trimming and growth later; stubble may be better painted on the face as an overlay than as a mesh
- [ ] **Faces, hair, clothes and skins from whole downloaded people** (downloaded/for-face; `testbed/interiors/overnight`). Hairless heads by `./run dehair` (the group's head laid on the scan's face and wrapped onto it); hair by `./run hair --parts`; a top and a skirt by `./run garment --person` (tools/importers/takeoff.py); skins by `./run scan_skin`. Still to do:
  - eight large scans run out of memory (6 GB) in dehair and scan_skin: midnight, zelinne, kavrina, serenyth, vexa, midnight_b, stand_pose, isolvera, and firefighter's skin; casual_confidence and radiant fail to find a head;
  - every hairless head has the reference's eyes (a brown iris) and a tinted buzz-cut scalp;
  - an arm that touches the side all the way down is taken for trunk (belted_shorts); skins keep the body's own painted underwear where the scan is not used (straps on the shoulders).
- [ ] **Hats, helmets and gloves.** They need slots of their own, such as `head` and `hands`. Found: templar, corinthian, leather and horned helmets, chainmail hood and gloves, wizard hat, flat cap, beanie (community 2014, 667, 1457, 1487, 2016, 2018, 1481, 1814, 2088).
- [x] **Body sliders** ([docs/formats/sliders.md](docs/formats/sliders.md)): weight, upper and lower body tone, breasts, belly, hips and thighs, from MakeHuman's targets, -1 to 1, changeable in the game. Garments hang over the body's hollows and follow every slider.
- [x] **Collision shapes and mass that follow the sliders**: a convex shape per bone, and its mass from the volume inside the skin.
- [ ] **Ragdolls**, from those shapes and masses, with joint limits.
- [ ] **Garments that change in the game**, like sliders: put on and taken off at runtime, with their mass.
- [x] **Garments for `male_medium_humanoid_m`**, with their sliders.
  - [x] his chest was soft and every top showed a bust: his chest is now lifted and smooth, without a `breasts` slider (`./run sliders bake`)
  - [ ] the man's `cargo_pants` show patches of the underwear at the hips and thighs at `weight` 1, and more at `hips` and `thighs` 1. The import's check reports no skin through them, as it looks at vertices only: let it look at the middles of the cloth's large triangles too
- [ ] **High heels.** A heeled shoe needs the foot inside to be posed; today it stays flat.

## Video memory

The game shares a 12 GB card with the LLM. See [docs/texture_memory.md](docs/texture_memory.md).

- [ ] **Compress textures** (BC1, BC7, BC5): they are loaded uncompressed today, at 4 bytes a pixel, and BC7 takes 1 and BC1 0.5. This includes the skin blended for each NPC.
- [ ] **Measure the video memory of a full room**, with and without compression.
- [ ] Perhaps, after that: **Intel's neural texture compression (TSNC)**, another 2 to 4 times less than block compression. Train offline, and decode in C# and shaders only.

Notes for learning: the skeleton and weights in Blender, [docs/blender_skeleton.md](docs/blender_skeleton.md).

## More Notes and TODO from Sinan
- I am note so sure about striped shirts or tops for the Path A. I am interested in tattoos, however, and furthermore, I want these to be very easy to create.
- [x] For Path A, I think that we want leggings. I would like to add one garment called leggins, and then add multiple textures to it, includeing opaque and transparent ones for different effects, i.e. leggings vs tights. The idea is to test the tranparency, but also give a good way to deal with the pants and tops clipping issue.
- All of the garments, whether Path A, B, or C, share the slots. It makes sense for Path A garments to take zero slots, some time.
- [ ] Garments should get a description. This should go into garment.yaml. It should also have stand-ins with curly brackets, particular for color. For example, garment.yaml could have description that reads "Military uniform: {color} pants with {belt_color} belt", and then the file navy_uniform_pants.yaml would have color: nacy and belt_color: black. (And then it is easy to change to miltary colors) This will eventually show up on the interface, but will also feed into an LLM for NPCs to choose colors, so they sort of have to be brief not to exhaust context window in desktop environments.
- [ ] We will have a concept called wardrobes, and this is different than static. The idea is that it will contain garments, and NPC can wear them. They don't always ahve to have a warbrobe shape, they can be
  - A wardrobe holds concrete items, not kinds: `tights (black, 40%)` is one item, and an NPC with access to it cannot wear `tights (blue, 30%)` instead. Today an NPC file may name any palette colour and opacity (`Outfit.cs`); with wardrobes, an outfit entry must name an item the NPC can reach.
- Eventually, there will be a prompt-generation function to send to an NPCs, and the NPC will effectively be a prompt + a tool selection defined by the environment. For instance, a tool is "walk" and then the input to that tool is a marker. "stand" is another one, and idle animations are also one. The prompt generation may include things in the environment, and may add tools based on this environment, and will include a message taken from the NPC description. How to incorporate history is an open consideration, probably selectively add to a history if some event is important. It should also include other stuf from the npc.yaml, with some text corrections (sliders should turn into actual height and weight measurements in metric, for instance, or meaningful descriptors - a tall muscled giant, or a giant short by giant standards), in fact, it could simply include all of it, with some definitions, and also what they are seeing in their environment. Much to think on here. However, in a way, the NPC is an agent with a bunch of MCP tools and a prompt. Both of those depend on the environment.
- At some point I need to design the save game format.
- [x] I have a consideration around textures. Same textures should not be loaded into memory more than once, identified through a hash. This is an optimization. (`engine/adapter/AssetCache.cs`; meshes in one room and animation clips are shared too.)
- I am planning to run this on a 12GB VRAM, so very limited rooms, small number of NPCs, and somehow the visuals and the LLM agent behaviour all fits without a crash. The LLM _needs to be_ locally hosted.
- We sort of have to find a way to deal with CTDs. No ownership smeantics in C#, so that's out. Open to suggestions from the LLM.
- We may want to have some instructions and tools for modder for tattoo generation.
- We may want to have some tools and descriptives for people to generate garments with an LLM assistance.
- We may want to include an MCP server or something of the sort to help an LLM generate interiors and NPCs.
- Just like each NPC can behave like an MCP server and an LLM, we might want to have a Dungeon Master/Game Master Agent. This one has access to a wider set of tools that actually change the world.
- [ ] Extend *_medium_humanoid_m bodies to satyrs, and whatever D&D models you can find, perhaps even some cartoonish characters. (See "More heads and bodies for fantasy races".)
- [ ] HIMBO is a body that is CC, or similar. Maybe we can use the safe versions for our game.
