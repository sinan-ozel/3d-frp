# TODO

## Next

1. **The men**: faces from generated portraits for `young_man`, as for `young_human`, and more outfits. Done 2026-12-25: face sliders on male M, `young_man` reshaped (and his lips no longer pulled into points: `close_lips`), 16 portraits fitted (`testbed/interiors/photo_faces_men`), eight garments (`testbed/interiors/new_clothes_men`), S and L made again from M (`sliders size`). Scan heads `black_tee` and `firefighter` removed, `trekker` kept as an example. Still to do: hairlines cut straight across the forehead on some short hair
2. **A tavern** to demo and test in: an innkeeper (the corset top), staff and patrons. Begun 2026-12-24: `testbed/interiors/tavern`, a room and furniture made by tools/testbed_assets/tavern.py (bar, shelf, barrels, fireplace, tables, benches, stools, candle wheels, mugs; ours, MIT), nine people standing, dancing and sitting. Its men have fitted faces (m10, m02, m05, m08, m15), and the candle wheels no longer streak the walls with their own shadows. Still to do: people who walk between places and sit down (sitting_enter); proper furniture models later (Poly Haven, CC0)
3. **Higher-resolution textures**: bodies and clothes, and higher still for faces. The plan: [docs/high_res_textures.md](docs/high_res_textures.md) (compression first, then a face texture of its own, detail maps, larger skins). Compression and skin detail are on by default since 2026-12-25 (`--no-compress`, `--no-detail` in the viewer turn them off).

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

- [ ] **Heads without hair.** A head is the head alone: `human_group head` keeps the source's hair today, and should cut it off and leave the scalp. The heads made with MPFB are bald already and take hair from the hair folders; this is for heads from other sources. A source whose hair is part of the same surface as the head (most scans and generated models) cannot give a head.
- [ ] **More heads and bodies for fantasy races**: elves, half-orcs, tieflings, satyrs, dwarves; and perhaps cartoonish ones. Bodies on the same skeleton join an existing group; others need groups of their own.
- [ ] **A face from a photo**, for `young_human` only (female M): [docs/face_generation.md](docs/face_generation.md) in short, [docs/agents/face_from_photo.md](docs/agents/face_from_photo.md) in full. A generated passport photo gives a face texture and values for 42 face sliders (nose, mouth, lips, eyes and lids, chin, jaw, cheeks, temples, brows, face width). 36 generated faces (`testbed/interiors/photo_faces`, `photo_faces_2`) and six elves (`testbed/interiors/elves`).
  - [x] **the texture blend**: towards the outline the portrait's colour is taken to the head's skin's, the large scale only (`Painter.match`)
  - [x] **more texture for the face**: a surface and a picture of its own, about 6 pixels per millimetre (docs/high_res_textures.md, step 2)
  - [ ] larger portraits (2048) for still more; full size only for close and close-up NPCs (Video memory)
  - [ ] skin hue: the head's and the body's skin matched to the portrait's colour; a grey or blue elf has a face unlike its body
  - [ ] claudia's head (`sliders refresh`); pointed ears (elves); teeth show at the mouth's sides
  - depth by hand: `nose_jut`, `mouth_depth`, `brow_jut` (2026-12-28); nothing in a photo from the front measures them
  - [ ] the eyes' range: `eye_height` ends at -1 on 5 of 12 eyes in the passport check, `eye_width` on 3: young_human's eyes rest too large for the portraits. Shape the head's rest (`sliders shape ... eye_height=-0.4`) or draw the -1 keys further
  - [ ] the brows in the game read about 2 of the portraits' spreads higher than the portrait's: the game's brows are the texture's, painted over the lids' and the forehead's points, and the landmarker finds them higher; a correction for the brows moved the rest more than the brows
  - [ ] portraits lit from one side: 23 of 58 are over 1.15 times brighter on one side (worst 1.9). The fit evens it (`even_sides`). The prompt can, too: "flat even lighting from directly in front, both sides of the face equally lit, symmetrical lighting" with "side lighting, split lighting, rembrandt lighting, window light, one side of the face darker" in the negative gave 1.05 to 1.4 on the four worst; "ring light" in the prompt put the lamp in the picture
  - photos of real people only with their consent; a generated face can still look like someone real by chance
- [x] **Eyes of their own** ([docs/formats/eyes.md](docs/formats/eyes.md)): `eyes: brown` puts a 2048 picture on the head's own eyeballs (nine colours from MakeHuman, CC0, upscaled ×4), and the pupils open and close with the light at the eyes, by a radial stretch of the picture (`closes: circular`). The tavern's NPCs wear them.
  - [ ] **vertical closure**, `closes: vertical`: a slit pupil up and down, a cat's or a snake's. The shader stretches the picture across only, so the iris closes in from the sides; at its narrowest a slit, at its widest nearly round. Each eye's `closes` says which way it closes; an eye made for it may want a picture with a slit painted in
  - [ ] horizontal closure, `closes: horizontal`: a bar across, a goat's
  - [ ] shadows in the light at the eyes: a lamp behind a wall or a hat's brim counts today
  - [x] the eye colour read from the portrait: the face fit picks the nearest of the pack's eyes (`pick_eyes`), `darkbrown` added for the portraits' browns
  - [ ] eyes for every NPC: without `eyes:` they are still the face texture's; a default by group
- [ ] **Groups that are not human.** The engine plays any skeleton; the import tools ask for a humanoid one. Add an importer for one-piece creatures (deer, dragon), whose file brings its own skeleton and clips.

## What characters wear

- [x] **Garments on a second body.** A group is one clothing size, so every body in it should wear the group's garments as fitted (a satyr next to a human: same skeleton, same size, another mesh). The body contract ([docs/formats/body_contract.md](docs/formats/body_contract.md), a draft) checks a new body against the group's reference body: skeleton, sliders, weights, shape by zone, and girths within the size. On a body a garment was not fitted to, the engine works out the skin it covers when the NPC is loaded (`CoverFit.cs`).
  - [ ] even out the men's sizes: `_s` and `_m` have nearly the same chest (96.6 and 97.3 cm) and `_l` jumps to 111.6; or set the bands from a size table instead of from the reference bodies
- [ ] **Groups by size.** Name groups by sex, D&D 5e size and clothing size.
  - [ ] later: `(male|female)_small_humanoid_(s|m|l)`, for hobbits, halflings, gnomes, dwarves, perhaps goblins. They do not meet the medium groups at the borders; keep their ranges reasonable. Needs bodies and garments that fit them; not every conversion may work.
- [ ] **Bone weights of their own for each group**, if the look asks for it: men and women have the same peak weights on every bone today, and the three sizes the same weights throughout. The breast bones stay on the man. `_s` and `_l` are copied from `_m`, so a size's own weights need a step in `./run sliders size`, or they are lost when it runs again; garments take the body's weights, so they are fitted again after.
  - [ ] let the sliders change the swing: more with `breasts` and `weight`, less with the tones
  - [ ] **a belly soft bone** (and perhaps thigh ones), so a heavy body's belly sways as it walks, as the breasts and buttocks do: a bone under `Spine` at the belly, weights taken from the belly's skin (as the breast bones' are), an entry in `soft_bones.yaml`, its swing growing with `weight` and `belly`. Mostly for male L and the heavier sliders; a garment holds it still unless it swings. To think over before building:
    - why: today the body's flesh has no motion of its own, every vertex follows the skeleton exactly. A belly bone makes the belly lag behind a step, a landing or a sit-down, then settle; the garment over it follows, since it takes the body's weights
    - more than one: upper and lower (the lower hanging from the upper) lets the lower belly lag the upper, which reads as heavy flesh; left and right flanks sway unevenly on turns. It shows when running, jumping or landing, hardly at idle or a walk
    - the limit: where two bones blend, their springs must not drift too far apart or the skin creases; the limits are tuned per bone
    - cost: running, nothing to speak of (a spring per bone, skinning already capped at 4 bones a vertex); the work is the weights per bone, and fitting the group's garments again (once, however many bones)
    - collision is apart from this: bones do not collide, shapes hung on them do (DrapeCloth's leg capsules). A shape needs a bone of its own only if that part moves by itself (a belly capsule on the belly bone, so a coat swings off the belly). Fitting garments by physics at runtime would need a collider made from the body mesh, not more bones
- [x] **A height slider** for real-life heights: 155 to 191 cm for men, 143 to 176 cm for women, the same for every clothing size. It scales the bones and what is on them in the engine (`NpcBones`), collision shapes and mass too.
  - [ ] still to scale with it: walking speed and step height
- [ ] **Weight to the end of the healthy range for women too**, as for men (75 kg at 173 cm is a body mass index of 25; for her 159 cm that is 63 kg, and `_m` at 1 is about 53). Changes the shape of `_l`, so her 72 garments are fitted again in all three sizes.
- [ ] **Tucked in or left out.** A top and trousers both reach the waist, so one shows through the other. The NPC file could say which is tucked in; that one would lose its triangles under the other. Not designed yet. A way in: engine/adapter/CoverFit.cs already finds, at load, the skin a garment covers on a body it was not fitted to (rays out of the skin, at each slider's ends); with the inner garment in the body's place, it would find the inner garment's triangles to leave out and the edge to tuck under the outer. The default could be the top left out over the trousers, with `tucked: true` in the NPC file the other way round.
- [x] **A gap at the waist.** On `young_man`, `shirt_and_tie` (a tucked-in shirt) ended above `trousers` and `t_shirt` above `jeans`, with a strip of skin between: `--lengthen` (garments.md) carried their hems 5 and 3 cm down. Where the trousers stand further off the skin, the two meet in a slightly jagged line: the tucking item above would make it clean.
  - [ ] the polo shirt: the jeans' waistband pokes through its front, above the hem (the tucking item above, the other way round: the polo left out over the jeans)
- [ ] **Keys that add up.** Each garment key is fitted at its own slider alone; when several move the same place (weight and breasts under the bust), the cloth stands further off than any one key, up to 60–80 mm on a loose T-shirt at every slider at 1. Under a short top the hole left by the skin it hides then shows from below. Fit the sums too, or limit a key where others already move the cloth.
- [ ] **Overlays (Path A):** skin-tight clothes, painted onto the skin: a texture, no mesh ([docs/formats/garments.md](docs/formats/garments.md), Overlays).
  - [ ] sheer tights look denser at the body's outline, where the eye sees through more cloth: a shader that adds opacity at grazing angles
  - [ ] tattoos: an easy way to place a picture on the body (a decal from the viewer, baked into the overlay's layout)
  - [ ] put on and take off at runtime, with garments
  - Candidates already found in MakeHuman's packs:
  - skinny jeans and disco pants, striped shirt, tube top, crop tops (pants02, shirts02, shirts03)
  - hero, heroine, body and skin suits, wetsuit, triathlon suit (suits02, suits03)
  - over-knee boots that fit like stockings (shoes01)
  - motorcycle pants, riding breeches, sports tights, leotards (community 836, 1565, 3551, 3575)
  - in the library already, but tight enough to become overlays: `halter_top`, `bodice`
- [ ] **Hanging garments:** clothes that swing, with physics and collision (no separate kind: garments with cloth on chains). It should need no work per garment: import, choose slots, done.
  - [ ] cannot run in it: `running: false` in `garment.yaml` (`long_full_skirt`, `tiered_skirt`) is written but not read; the engine should keep an NPC wearing it to walking. Jogging in a long skirt is not worth making work
  - [ ] collision capsules as thick as the NPC's own limbs: today their radii are fixed numbers (`DrapeCloth.cs`, `SleeveSwing.cs`, `HairSwing.cs`), so on a heavy thigh the cloth sinks in and on a thin one it stops short. Measure each from the body after its sliders, when the NPC is built and when a slider changes
  - [ ] the denim skirt from Sketchfab (downloaded/clothes/jeans_skirt.glb, CC-BY): the first garment not made for MakeHuman's base mesh, so it needs placing on the body; also the black mini dress and sweater dress there
  Candidates:
  - long open cardigan (shirts02); the monk and wizard robes for women (the men have them)
  - ruffled flares and elephant pants (pants02)
  - skirts and dresses (skirts01, skirts02, dress01 to dress03)
  - medieval: viking dress, celtic skirt and bodice, chitons, ponchos, capes (community 143, 12, 1962, 64, 2048)
  - trench coat (community 1815)
  - leather jacket and denim jacket over a T-shirt (community 1203 with 1955, and with 954): two layers in one mesh, so the shirt shows through the jacket when the sliders move. Removed from the library until then-
- [x] **Overlays in colours**: a neutral picture per overlay and a palette of 19 cloth colours, `<pack>/cloth_colours/`; `tights (navy)`, `tights (tan, 40%)` in an NPC file (`testbed/interiors/overlay_colours`)
  - [ ] changing hair by those: within one texture and length, loose, ponytail and bun without a hairdresser; a cut makes it shorter, and it grows back over time
  - [ ] eyebrows coloured like the hair, from the same palette
  - [ ] chains that collide with garments too (collars, hoods), and a high ponytail that swings from where it is tied
  - [ ] hair on claudia's head, a scan: it keeps the hair in its surface, so it takes none
- [ ] **Beards and moustaches**, as a kind of their own, `<group>/facial_hair/<name>/`, with `facial_hair: name` in an NPC file, in the hair's colour by default (neutral pictures, the same palette). 18 in MakeHuman's community (Facialhair), for the men's groups in every size.
  - [ ] they move with the mouth: the face clips move it with shape keys (`jawOpen`, `mouthPucker`, ...; docs/formats/face_clips.md), so a beard needs the same keys. Make each key from the head's: every beard vertex moves as the skin under it does, as garments follow the body's sliders
  - [ ] fitted per head: the MakeHuman ones hang on the base mesh, so they fit the MPFB heads (`young_man`, `darker_complexion`); the scanned head (`trekker`) is shaped differently
  - [ ] a length, as for hair: 0 stubble to 3 full, for trimming and growth later; stubble may be better painted on the face as an overlay than as a mesh
- [ ] **Faces, hair, clothes and skins from whole downloaded people** (downloaded/for-face; `testbed/interiors/overnight`). Hairless heads by `./run dehair` (the group's head laid on the scan's face and wrapped onto it); hair by `./run hair --parts`; a top and a skirt by `./run garment --person` (tools/importers/takeoff.py); skins by `./run scan_skin`. Still to do:
  - eight large scans run out of memory (6 GB) in dehair and scan_skin: midnight, zelinne, kavrina, serenyth, vexa, midnight_b, stand_pose, isolvera, and firefighter's skin; casual_confidence and radiant fail to find a head;
  - every hairless head has the reference's eyes (a brown iris) and a tinted buzz-cut scalp;
  - an arm that touches the side all the way down is taken for trunk (belted_shorts); skins keep the body's own painted underwear where the scan is not used (straps on the shoulders).
- [ ] **Hats, helmets and gloves.** They need slots of their own, such as `head` and `hands`. Found: templar, corinthian, leather and horned helmets, chainmail hood and gloves, wizard hat, flat cap, beanie (community 2014, 667, 1457, 1487, 2016, 2018, 1481, 1814, 2088).
- [ ] **Ragdolls**, from those shapes and masses, with joint limits.
- [ ] **Garments that change in the game**, like sliders: put on and taken off at runtime, with their mass.
- [x] **Garments for `male_medium_humanoid_m`**, with their sliders.
  - [ ] the man's `cargo_pants` show patches of the underwear at the hips and thighs at `weight` 1, and more at `hips` and `thighs` 1. The import's check reports no skin through them, as it looks at vertices only: let it look at the middles of the cloth's large triangles too
- [ ] **High heels.** A heeled shoe needs the foot inside to be posed; today it stays flat.
- [x] **Garments that shape the body** (docs/formats/garments.md): `shape:` in garment.yaml adds to the sliders while worn, `soft:` changes the soft bones' swing. New sliders `breast_lift` and `breast_closeness` in the female groups. `corset_top` is a push-up in S, M and L.
  - [ ] a small dark tab at the middle of the corset's top edge, between the breasts: the corset's own cloth, standing up into the cleavage at the push-up (not hidden skin: the skin the garment hides is now checked at its own shape too, `garment.shaped`)
  - [ ] more of them: a corset that cinches the waist (`belly`, `hips`), a breastplate that flattens
- [ ] **A vest over a shirt.** `leather_vest` takes `torso`, as every top does, so it cannot be worn over a shirt; a slot of its own (or the `coat` layer, fitted loose) would let it

## Video memory

The game shares a 12 GB card with the LLM. See [docs/texture_memory.md](docs/texture_memory.md).

- [x] **Compress textures** (BC1, BC7, BC5): they were loaded uncompressed, at 4 bytes a pixel, and BC7 takes 1 and BC1 0.5. This includes the skin blended for each NPC. The default since 2026-12-25 (docs/texture_memory.md): the NPCs' textures five times smaller, no visible change
- [x] **Measure the video memory of a full room**, with and without compression: the viewer prints it with each screenshot; the tavern 1532 MB of textures, 857 compressed, 708 of it the room and renderer

Notes for learning: the skeleton and weights in Blender, [docs/blender_skeleton.md](docs/blender_skeleton.md).

## Simplification
- We might remove some of the stuff that's already in


## Static Objects
- I am thinking of something like this: statics get behaviours, and behaviours map to groups and animations. If an animation exists under the group, then that animaition can be used. Also, an initialization coordinate and a starting coordinate relative to the static object needs to be given. An easy start might be treadmill. This gets even more interesting, because each object is registered as a tool in an MCP server, handed to the NPC, which acts like an agent.



## More Notes and TODO from Sinan
- I am note so sure about striped shirts or tops for the Path A. I am interested in tattoos, however, and furthermore, I want these to be very easy to create.
- All of the garments, whether Path A, B, or C, share the slots. It makes sense for Path A garments to take zero slots, some time.
- [ ] Garments should get a description. This should go into garment.yaml. It should also have stand-ins with curly brackets, particular for color. For example, garment.yaml could have description that reads "Military uniform: {color} pants with {belt_color} belt", and then the file navy_uniform_pants.yaml would have color: nacy and belt_color: black. (And then it is easy to change to miltary colors) This will eventually show up on the interface, but will also feed into an LLM for NPCs to choose colors, so they sort of have to be brief not to exhaust context window in desktop environments.
- [ ] We will have a concept called wardrobes, and this is different than static. The idea is that it will contain garments, and NPC can wear them. They don't always ahve to have a warbrobe shape, they can be
  - A wardrobe holds concrete items, not kinds: `tights (black, 40%)` is one item, and an NPC with access to it cannot wear `tights (blue, 30%)` instead. Today an NPC file may name any palette colour and opacity (`Outfit.cs`); with wardrobes, an outfit entry must name an item the NPC can reach.
- Eventually, there will be a prompt-generation function to send to an NPCs, and the NPC will effectively be a prompt + a tool selection defined by the environment. For instance, a tool is "walk" and then the input to that tool is a marker. "stand" is another one, and idle animations are also one. The prompt generation may include things in the environment, and may add tools based on this environment, and will include a message taken from the NPC description. How to incorporate history is an open consideration, probably selectively add to a history if some event is important. It should also include other stuf from the npc.yaml, with some text corrections (sliders should turn into actual height and weight measurements in metric, for instance, or meaningful descriptors - a tall muscled giant, or a giant short by giant standards), in fact, it could simply include all of it, with some definitions, and also what they are seeing in their environment. Much to think on here. However, in a way, the NPC is an agent with a bunch of MCP tools and a prompt. Both of those depend on the environment.
- At some point I need to design the save game format.
- I am planning to run this on a 12GB VRAM, so very limited rooms, small number of NPCs, and somehow the visuals and the LLM agent behaviour all fits without a crash. The LLM _needs to be_ locally hosted.
- We sort of have to find a way to deal with CTDs. No ownership smeantics in C#, so that's out. Open to suggestions from the LLM.
- We may want to have some instructions and tools for modder for tattoo generation.
- We may want to have some tools and descriptives for people to generate garments with an LLM assistance.
- We may want to include an MCP server or something of the sort to help an LLM generate interiors and NPCs.
- Just like each NPC can behave like an MCP server and an LLM, we might want to have a Dungeon Master/Game Master Agent. This one has access to a wider set of tools that actually change the world.
- [ ] Extend *_medium_humanoid_m bodies to satyrs, and whatever D&D models you can find, perhaps even some cartoonish characters. (See "More heads and bodies for fantasy races".)
- [ ] HIMBO is a body that is CC, or similar. Maybe we can use the safe versions for our game.
- [ ] Orc face mesh
- [ ] Small bodies, hafling and dwarf face meshes. halfling should `(male|female)_small_humanoid_m` and dwarves should be `(male|female)_small_humanoid_l`. Perhaps kobolds are `(male|female)_small_humanoid_s`?
- [ ] 
