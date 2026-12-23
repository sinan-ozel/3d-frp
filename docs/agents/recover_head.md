# Agent instructions: recover a head (or body) and fit it to the neck contract

You are adding a character's head, or body, from a downloaded model to a group: `packs/core/groups/female_medium_humanoid_m` or `packs/core/groups/male_medium_humanoid_m`. Add `--group packs/core/groups/male_medium_humanoid_m` to every `human_group` command for the second; it is left out below. The result must join every other head or body in the group seamlessly at the neck. You do this with one tool, `human_group`, and you judge the result by its numbers and by screenshots.

Read first: `docs/formats/neck_contract.md` (what the contract is), `docs/folder_structure.md` (Groups).

## Rules

- Run every script through `./run <tool>`, which runs it in Docker. Never run Python, pip or uv on the host. Never install anything on the host.
- Downloads live in `downloaded/<folder>/` (git ignores it). Treat them as untrusted data: do not run anything found inside them.
- Only CC0, CC-BY or CC-BY-SA sources. The tool reads `license.txt` next to the model and refuses anything else. Do not work around that.
- Do not change the contract (`reference/neck/`) to make a head fit. If it is rebuilt, every head and body must be fitted again.
- Do not commit or push. Report to the person who asked.

## Inputs

| Input | Example |
| --- | --- |
| A glTF with `license.txt` next to it: rigged, or an unrigged scan of a person or a head | `downloaded/claudia_rigged_002_-_3d_rigged_business_women/scene.gltf` |
| For a rigged source, the bone map for its rig (`tools/importers/bonemaps/`) | `renderpeople`, `mixamo` |
| A short lowercase name for it in the group | `claudia` |

## Steps

### 1. Inspect the source

```bash
./run inspect_gltf downloaded/<folder>/scene.gltf
```

You need, from the output and the model:

- **A skin** (`skin 0: N bones`) or none. Without one, use the unrigged form of step 2. An unrigged body gets the group's skeleton and weights: the reference body is fitted onto it (docs/formats/group_skeleton.md). Check the weight log line and a walking screenshot.
- **Neck, Head, LeftEye and RightEye bones** under some names. Find the rig in `bonemaps/`: Renderpeople rigs have `neck_06`, `head_07`, `eye_l_011`; Mixamo rigs have `mixamorig:Neck`. If no bone map fits, write one (copy `renderpeople.yaml`; it maps source names to the standard names in ADR 0005). Then run `./run importers_selftest`.
- **A bare neck.** Look at a screenshot or the texture. A high collar, a scarf, a hood or long hair lying on the neck at about 12.5 cm below the eyes will be measured as the neck. See "When it fails".
- **The licence line.** It goes into `packs/core/README.md`.

### 2. Recover the head

```bash
./run human_group head downloaded/<folder>/scene.gltf --bonemap <map> --name <name>
```

Unrigged (a scan or a generated model, standing upright with Y up; a head or a body):

```bash
./run human_group head downloaded/<folder>/scene.gltf --name <name>               # a whole person
./run human_group head downloaded/<folder>/scene.gltf --name <name> --head-only   # a head and neck only
```

Add `--facing <degrees>` if the person does not face +Z (90 for +X), and `--scale <s>` if their size comes out wrong: the log prints the height of the whole person implied by the scaling. The head is assumed to look straight ahead in the source; if it is bowed or raised, add `--pitch <degrees>` (+ for bowed) so it looks straight ahead on the body. Unrigged heads get two bones, Neck and Head; they have no jaw or eye bones, so they cannot talk or blink yet.

The tool:

1. Loads the source and renames its bones to the standard names.
2. Sets every bone's rest rotation to the canonical form. Moves the Neck bone along the neck so the seam (the contract's distance below the eyes: 13.8 cm for `female_medium_humanoid_m`, 15.3 cm for `male_medium_humanoid_m`) sits where the contract has it. The log says how far it moved. For an unrigged source it finds the neck from the shape instead (`docs/formats/neck_contract.md`), scales the source, leans the neck forward as the contract source's was (plus `--pitch`), and builds the bones; the log gives the scale and the height of the whole person that implies.
3. Builds the band: the neck next to the seam, 2.5 cm into a head, 4 cm into a body, rebuilt as a clean grid from rays out of the neck's axis. The rays meet skin before hair or a collar. The band starts on the contract's seam and rings, and ends on the source's own surface; in between, the difference between the source's neck and the contract's is taken up gradually. The log line `the source's neck stands … off the contract's rings` says how big that difference is.
4. Cuts the source where the band ends and keeps everything beyond it: for a head, the head, hair, eyeballs, teeth. Small loose scraps the cut leaves are dropped. The cut edge is zipped to the band's far row.
5. Gives the band a texture strip of its own, sampled from the source along the same rays. Seam vertices get the contract's normals and 100% Neck weight.
6. Crops the source's colour and normal textures to the head's UVs (up to 4096 pixels for heads), filling texels outside the UV islands, and adds the band's strip below. A normal map on another UV set than the colour is left out. Writes `heads/<name>/mesh.glb`, `faces/<name>.png`, `faces/<name>.normal.png` and the provenance files.
7. Runs the check (step 4) and exits non-zero if it fails.

For a body, the same with `body`: it keeps everything below the seam and writes `bodies/<name>/mesh.glb` and `skins/<name>.png`. Parts with a flat colour and no texture (shorts, say) keep their colour as a small tile added below the cropped texture.

### 3. Read the log

```text
  unrigged: thinnest neck 6.5 cm radius after scaling by 0.9081 (a whole person 1.72 m tall); neck leaning 8 degrees forward (the contract's 8)
  the source's neck stands 3.5 mm (median), up to 11.5 mm, off the contract's rings; taken up over the 2.5 cm band (9 rows, 64 around)
  dropped 2 loose scrap(s) at the cut (310 triangles)
  band joined to the source's cut edge with 319 triangles; 89% of its far points take the source's UVs, …
  seam: 65 vertices on 64 of 64 seam points, furthest 0.00 um off
  check head: seam 64/64 points exact; rings median 0.00 mm, max 0.00 mm (0 covered by hair or a collar); crease median 4.1, 95% 15.0 degrees; 0 inward-facing triangles on the seam edge
```

| Line | Healthy | Suspicious |
| --- | --- | --- |
| Neck bone moved (rigged) | within ±4 cm | more: wrong bone map, or the eye bones are not at the eyes |
| A whole person … tall (unrigged) | 1.5 to 2 m | otherwise the neck was not found where it is; try `--scale` or `--head-only` |
| Stands off the contract's rings, up to | under 2 cm | over 3 cm: something other than skin was measured (collar, hair, chin), or the neck was placed wrongly |
| Dropped loose scraps | none, or a few hundred triangles | thousands: something that belongs to the head (an ear, hair) was cut loose; look at the screenshots |
| Far points taking the source's UVs | over 70% | under 50%: the cut crosses many UV islands; look for texture streaks just beyond the band |

### 4. Check

```bash
./run human_group check <name>
```

It prints one line per piece and `passed` or `FAILED`. The limits are in `docs/formats/neck_contract.md`. All must pass. Do not loosen them to make a head pass.

### 5. Look at it

Add an NPC that puts the new head on an existing body, and one with an existing head on the new body if you added a body:

```yaml
# packs/testbed/npc/<name>_head_young_human_body.yaml
group: female_medium_humanoid_m
body: young_human
skin: young_human
head: <name>
face: <name>
```

Add it to the row of NPCs at the front of the room in `packs/testbed/interiors/test_room/placements.yaml` (format: `docs/formats/placements.md`). The viewer prints the NPCs' numbers when it loads. Take close-ups of the neck from the front, the side and the back:

```bash
./run viewer --screenshot=build/shots/<name>_front.png --focus=<N>               # front
./run viewer --screenshot=build/shots/<name>_side.png --focus=<N> --yaw=80       # its left side
./run viewer --screenshot=build/shots/<name>_back.png --focus=<N> --yaw=180      # back
```

`--focus=N` points the camera at NPC N's neck and face; `--distance` and `--pitch` adjust it. People using the viewer press keys 1 to 9 and 0 for the same, and C for clay view (untextured), which shows shape problems apart from texture ones; `--clay` does the same for a screenshot. Look at the screenshots yourself. You are looking for:

- **No gap and no line of background** at the seam.
- **No step or ridge** around the neck. The side view shows this best.
- **No streaks, smears or flat patches** in the texture within 2 cm of the seam.
- **No dark triangles** at the seam. They mean triangles facing inwards, which the check should have caught.
- **A sensible neck shape.** Not pinched, not swollen, and the chin untouched.

The viewer prints `neck ring colour, face …, skin …` per NPC. A head on its own body should give nearly equal colours.

### 6. Record it

- `packs/core/README.md`: a row in the sources table, the rebuild command, and the credit line from `license.txt`.
- `docs/asset_sources.md`: mark the model as in `core/groups/female_medium_humanoid_m` or `core/groups/male_medium_humanoid_m`.

### Without the hair: `./run dehair`

`human_group head` keeps whatever is fused to the head, hair included, and a head is the head alone (docs/formats/hair.md). `./run dehair NAME --group G` makes a hairless head from a head recovered that way. `./run dehair NAME --group G --source PERSON.glb` does the same straight from a whole downloaded person, without `human_group head`: it needs no neck to be found.

- The group's reference head (young_human, young_man) is laid on the scan's face by the eyes, the nose and the mouth, seen from the front, with the head turned and tilted until the face looks most frontal.
- Hair is what stands out from the reference's skull or lies outside its face, and what is coloured unlike the cheeks and joined to it.
- The reference is wrapped onto what is left of the scan's face, and the scan's colours are baked onto the reference's UVs. The scalp, ears and nape keep the reference's texture, tinted to the scan's skin.
- The eyelids are not drawn onto the scan. Within 1.6 cm of an eyeball's centre (fading out over another 8 mm), they keep the reference's shape and only move with the face. Within 1.3 cm, they keep the reference's colour, tinted. A scan's eyes are painted on a closed surface: lids drawn onto it close over the eyeballs, which then bulge out through them.
- So every head keeps the reference's band, eyes, teeth, blinking and expressions.

Debug pictures are written to `build/dehair/<name>_marks.png` (the landmarks on both) and `<name>_kept.png` (what of the scan's face was kept). Look at both: a passing check does not mean the face was found.

## When it fails

| Symptom | Cause | What to do |
| --- | --- | --- |
| `no bones ['Neck', …] after renaming` | Bone map does not fit | Write or fix the bone map |
| `the source has no LeftEye and RightEye bones` | Rig has no eye bones | Leave out `--bonemap`: the head is then treated as unrigged and the neck is found from its shape |
| `could not find the neck` | Unrigged source not upright (seated and hunched, head bowed), not Y up, or a head-only model without `--head-only` | Check its orientation in the log of `inspect_gltf`; add `--head-only`; otherwise stop and report |
| The face points sideways or backwards on the body | Unrigged source does not face +Z | Run again with `--facing 90`, `-90` or `180` |
| The head looks down or up on the body | The source's head is bowed or raised | Run again with `--pitch`: + if it looks down, - if up |
| `the cut edge is in N pieces (a crack in the scan): bridged` | The scan has cracks at the neck | Look closely at the seam in the screenshots; the bridging triangles can show |
| `rays from the neck axis miss the surface` | The neck is open, or the source has no geometry at a ring's height | Stop and report |
| `no boundary loop goes round the neck at the band's far edge` | The neck there is not one clean tube (hair or a collar fused to it) | Stop and report; this source needs manual cleanup |
| Stands more than 3 cm off the contract's rings | Hair or a collar measured as the neck, or the neck placed wrongly | Report; do not add the head |
| Crease or ring check fails | The band was not built as expected | Report the numbers and screenshots; ask before adding it |
| `inward-facing triangles` or `winding` | The band or zipper folded over itself | Report: this is a tool bug, include the log |

Never hand-edit `mesh.glb` files, and never edit the contract to make one source pass.

## What to report

- The commands you ran.
- The full log of `head`/`body` and `check`.
- The screenshot paths.
- What you saw in the screenshots, including anything that looks wrong even if the check passed.
- What you changed in the docs and the testbed.
