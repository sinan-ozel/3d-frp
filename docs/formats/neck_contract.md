# Neck contract: `<group>/reference/neck/mesh.glb`

**The neck seam is optional, and each group decides for itself.** It exists for one purpose: several faces on one body. A group without separate heads needs no neck contract, and nothing else depends on it: skeleton, animations, sliders and garments work the same.

| The group | Neck seam |
| --- | --- |
| Heads are swapped: people, orcs, goblins | Yes, its own, shaped to its own necks |
| One piece per creature: a deer, a dragon | No. `bodies/<name>/` holds the whole creature, head included, and NPC files have no `head`. Variety comes from skins and sliders. |
| A human neck on another body: a centaur | Yes, at the neck only. The human and the animal half are one body, with no second seam at the waist. |

A group that splits heads from bodies has one neck contract. It fixes the shape of the neck where heads and bodies meet, so that any head joins any body without a gap, a step or a crease. `human_group contract` measures it from one source, and `human_group head` and `human_group body` fit every head and body to it (`docs/agents/recover_head.md`).

## What it holds

A short tube around the neck: `rings` rings of `angles` points each, `spacing` metres apart along the neck. The middle ring, index `seam`, is the seam: the line where head and body meet. The rings on either side fix the slope of the surface there, so the surface turns the same way on both sides of the seam.

The seam is not horizontal. It follows the jawline: lowest just under the chin, rising `jaw_lift_side` along the jaw to under the ears, and `jaw_lift_back` at the back of the neck, where hair usually covers it. Its height above the front, at angle θ around the neck (0 at the front), is

    lift(θ) = b/2 · (1 − cos θ) + (s − b/2) · sin² θ        s = jaw_lift_side, b = jaw_lift_back

Every ring follows the same curve, offset by its distance from the seam.

The rings are measured, then straightened: along each of the 32 columns, the radius is made a straight-line function of height, fitted to what was measured. A shirt collar or a fold on the source leaves no bump for every head and body to copy, and the seam keeps its measured shape around the neck.

| | `female_medium_humanoid_m` group | `male_medium_humanoid_m` group |
| --- | --- | --- |
| Rings | 5, from 1 cm below the seam to 1 cm above it | same |
| Points per ring | 32 | same |
| Spacing | 0.5 cm | same |
| Jaw lift | 4.5 cm under the ears, 2.5 cm at the back | same |
| Seam | 13.8 cm below the eye line at the front, measured along the neck | 15.3 cm |
| Measured from | `young_human`, made with MPFB | `young_man`, made with MPFB |

## Coordinates: the seam frame

Points are in the **seam frame**. Start from the Neck bone's canonical rest, which every skeleton in the group gets: Y along the neck towards the Head bone, Z forward, X to the character's left. Turn it by `tilt` degrees about X (0 in both groups). Then subtract lift(θ) from every height, with θ measured around the Neck bone's axis. In this frame the seam and every ring are level: ring `r` lies at height `heights[r]`. To get a real position back, add lift(θ) to the height.

Point `a` of a ring sits at angle `2π·a/angles` around the neck, measured from the front (+Z) towards +X, on a ray from `centre` (in the seam frame, at that ring's height). The ray meets the skin first, before hair or a collar.

Rigs put the Neck bone in different places along the neck; the eyes do not move. So before a rigged head or body is fitted, its Neck bone is moved along the neck until the point `eyes_to_seam` below its eye line lies at the seam's height. Every piece written to the group has its Neck bone moved like this.

An unrigged source has no bones. The tool finds the thinnest part of its neck, with rays from the inside so hair does not count. The seam centre goes `narrowest_to_seam` along the neck from that point, as on the contract's source. The source is scaled so the top of its head is `head_above_narrowest` above that point. The neck leans forward by `neck_tilt`, as the contract source's Neck bone did, so a head scanned looking straight ahead still looks straight ahead on any body. A source whose head is bowed or raised is given `--pitch`. The tool then builds a Neck and a Head bone around it. A head then takes the group's skeleton from Neck down; a body is fitted with the group's reference body for its full skeleton and weights (docs/formats/group_skeleton.md).

## The file

One glTF node, `neck`, with one mesh:

- `POSITION`: `rings × angles` points, ring by ring, lowest first.
- `NORMAL`: the tube's outward normals.
- Triangles joining the rings, so the file opens in any viewer.

The node's `extras`:

```json
{"rings": 5, "angles": 32, "seam": 2, "spacing": 0.005, "tilt": 0.0,
 "jaw_lift_side": 0.045, "jaw_lift_back": 0.025,
 "eyes_to_seam": 0.12, "narrowest_to_seam": 0.006, "head_above_narrowest": 0.223, "neck_tilt": 10.1,
 "centre": [0.0, 0.0, -0.016],
 "frame": "seam frame: the Neck bone's canonical rest (Y to Head, Z forward) turned by tilt degrees about X"}
```

## How a head or body is fitted

Next to the seam, the piece's own mesh is replaced by a band: 2.5 cm into the head, 4 cm into the body. It is a grid of rows around the neck, 64 points around (the seam's), built from rays out of the contract's `centre`, which meet the source's skin first:

- The rows on the contract's rings are the contract's points: the seam and the two rings on that side.
- Beyond them, a row every 2.5 mm follows the source's surface at its height, moved in or out by as much as that column moved at the contract's last ring, fading to nothing at the band's far row.
- The far row lies on the source's surface. The source is cut there, and its cut edge is zipped to that row. Small loose pieces the cut leaves (scan scraps) are dropped.

So a neck thicker or thinner than the contract's is taken up over the whole band, and no fold, flap or doubled layer of the scan survives next to the seam. Skin weights go from all Neck at the seam to the source's own at the far row. The band's texture is a strip of its own, added below the piece's cropped texture: each texel is the source's colour where the ray at its height and angle meets the source. The band's normal map there is flat.

## What a head or body carries

Each head and body records the seam on its mesh node, as glTF `extras`: `{"seam_tilt": 0.0, "seam_height": 0.05, "jaw_lift_side": 0.045, "jaw_lift_back": 0.025, "neck_strip": [0.9492, 0.9987]}`. `neck_strip` is where the band's strip lies in the texture: its height (V) at the seam and at the far row. Across, every strip goes once around the neck, from the front. So the strips of a head and a body match texel for texel, and the engine continues the head's into the body's when it loads an NPC (docs/design.md, Seamless skin).

## What a head or body must satisfy

`human_group check NAME` tests these on `heads/NAME` and `bodies/NAME`.

| Rule | Limit |
| --- | --- |
| The piece's open edge at the neck has exactly the seam's 64 points: the contract's 32, and the midpoint of the straight edge between each two | Exact (float rounding) |
| Those 64 points form one loop of 64 boundary edges | Exact |
| Seam vertices are weighted 100% to Neck and carry the contract's normals | Exact |
| On the piece's side, its surface passes through the contract's rings. Ring points lying more than 1.5 cm outside the contract are hair or a collar over the neck and are left out | Median 1.5 mm, maximum 4 mm; at most 25% left out |
| Shading normals of the first row of vertices next to the seam follow the contract's surface | Median angle 12° |
| No triangle the tool made on the seam edge faces into the neck, and their winding agrees with their neighbours | None |

A head and a body that both pass share their seam vertices exactly and match in slope, so the engine can put any head on any body. Texture colour across the seam is matched when the NPC is loaded (`docs/design.md`, Seamless skin).

## Changing the contract

Rebuilding the contract invalidates every head and body in the group: fit them all again. The tool refuses pieces when the contract's tilt, jaw lift or spacing differs from its own settings.
