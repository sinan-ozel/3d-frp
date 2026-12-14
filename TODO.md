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

- [ ] **New man's body.** Make the body of `man` with MakeHuman (MPFB), as for `female_humanoid`.
- [ ] **Groups that are not human.** The engine plays any skeleton; the import tools ask for a humanoid one. Add an importer for one-piece creatures (deer, dragon), whose file brings its own skeleton and clips.

## What characters wear

- [x] **Garments (Path B)** ([docs/formats/garments.md](docs/formats/garments.md)): clothes and armour as separate meshes, with the skin under them left out.
- [ ] **Pants**, to prove swapping with the shorts.
- [ ] **Garments on a second body.** Fit one garment to every body of its group.
- [ ] **Garments straight from a MakeHuman download.** Fit an `.mhclo` to a body without opening Blender: its points hang on the base mesh, which the export of the body contains.
- [ ] **Family-friendly bodies and skins.** The bodies of `female_humanoid` are undressed under their garments: use textures and meshes without the details.
- [ ] **Overlays (Path A):** painted onto the skin.
- [ ] **Drapes (Path C):** physics with collision, for cloaks and long skirts.
