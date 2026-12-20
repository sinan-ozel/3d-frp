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

- [x] **A man's body** (Sinan). Made with MakeHuman (MPFB), undressed, as a new group `male_humanoid`: an MPFB body does not fit the group `man`, whose proportions come from a scan. Steps: [docs/mpfb.md](docs/mpfb.md), "A man, in two complexions".
- [x] **The man's darker complexion** (Sinan). The same person exported again with another skin, and imported with `--only skin`.
- [ ] **Retire the group `man`** once `male_humanoid` stands: refit its heads to the new group, or drop them.
- [ ] **Groups that are not human.** The engine plays any skeleton; the import tools ask for a humanoid one. Add an importer for one-piece creatures (deer, dragon), whose file brings its own skeleton and clips.

## What characters wear

- [x] **Garments (Path B)** ([docs/formats/garments.md](docs/formats/garments.md)): clothes and armour as separate meshes, with the skin under them left out.
- [x] **A library of garments**, with pants, shoes, boots and armour: 80, listed in [packs/core/README.md](packs/core/README.md).
- [ ] **Garments on a second body.** The command fits a download to any MPFB body, one at a time. Still to do: let one garment hold a mesh for each body of its group.
- [x] **Garments straight from a MakeHuman download**, with one command and without Blender.
- [ ] **Family-friendly skins**, before anything is pushed. Plain underwear is painted into the skin itself ([docs/mpfb.md](docs/mpfb.md), "Underwear, painted on"); no garment or layer is added.
  - [x] both skins of `female_humanoid`, and the body's mesh smoothed under it
  - [x] the same for the man: both skins of `male_humanoid`, with briefs
  - [x] remove the undressed skins from the local commits
  - [ ] replace the history on GitHub, which still has the first two (a force push, or a fresh repository, since GitHub keeps Git LFS files)
- [ ] **Overlays (Path A):** skin-tight clothes, painted onto the skin: a texture, no mesh. Candidates already found in MakeHuman's packs:
  - skinny jeans and disco pants, striped shirt, tube top, crop tops (pants02, shirts02, shirts03)
  - hero, heroine, body and skin suits, wetsuit, triathlon suit (suits02, suits03)
  - over-knee boots that fit like stockings (shoes01)
  - motorcycle pants, riding breeches, sports tights, leotards (community 836, 1565, 3551, 3575)
  - in the library already, but tight enough to become overlays: `tube_top`, `halter_top`, `bodice`
- [ ] **Drapes (Path C):** clothes that swing, with physics and collision. It should need no work per garment: import, choose slots, done. Candidates:
  - monk robe, wizard robe, long open cardigan (suits02, suits03, shirts02)
  - ruffled flares and elephant pants (pants02)
  - skirts and dresses (skirts01, skirts02, dress01 to dress03)
  - medieval: viking dress, celtic skirt and bodice, chitons, medieval dress, ponchos, capes (community 143, 12, 1962, 1379, 64, 2048)
  - trench coat (community 1815)
- [ ] **Hats, helmets and gloves.** They need slots of their own, such as `head` and `hands`. Found: templar, corinthian, leather and horned helmets, chainmail hood and gloves, wizard hat, flat cap, beanie (community 2014, 667, 1457, 1487, 2016, 2018, 1481, 1814, 2088).
- [ ] **High heels.** A heeled shoe needs the foot inside to be posed; today it stays flat.
