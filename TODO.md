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

- [ ] **Slim down the scanned heads** (`scarlet`, `polished`, `tripo`). With the face shapes they are 115 to 505 MB each and use several GB of memory in the viewer. Reduce the triangles when importing.
- [ ] **Throat notch.** On MPFB bodies a small notch shows at the base of the throat, seen from the side.

## Clothes

- [ ] **Clothes as separate assets.** One complete body; each garment has its own mesh on the group's skeleton, its own copy of the sliders, and a list of the skin it covers, which the engine leaves out. Start with shorts and pants on one MPFB body, then fit them to a second.
