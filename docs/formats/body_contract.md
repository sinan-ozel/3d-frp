# Body contract: what a body must satisfy to join a group

**Draft.** The limits below will change while the male and female bodies are reworked. They live in one block at the top of `tools/importers/human_group.py` (`BODY_*`); change them there and in the table here together.

A group shares one skeleton, one set of animations and one set of garments (docs/design.md, Groups). Every garment is fitted to one body of the group, its **reference body**. This contract says how far another body may differ from that body and still belong to the group. A body that differs more is a different clothing size or creature, so it belongs to another group.

`./run human_group check NAME --group GROUP` tests it on `bodies/NAME`, after the neck contract (docs/formats/neck_contract.md). To check a body in a pack that extends the group, add `--out FOLDER`.

## The reference body

The reference body is the one the group's garments name as fitted to: the `body` in each garment's extras. All garments must name the same body. A group with no garments uses its only body. Nothing is copied: when the reference body is imported again, its garments are fitted again anyway (docs/formats/garments.md), and the contract follows it.

| Group | Reference body |
| --- | --- |
| `female_medium_humanoid_{s,m,l}` | `young_human` |
| `male_medium_humanoid_{s,m,l}` | `young_man` |

## Rules

| Rule | Limit |
| --- | --- |
| **Skeleton.** The body has every bone of the group skeleton (`skeleton/mesh.glb`), and each bone rests where the group's does | 1 cm |
| **Sliders.** The body has every shape key of the reference body (docs/formats/sliders.md) | All |
| **Weights.** At each point, the main bone (the bone with the most weight) is the reference body's main bone at the nearest point. This counts only points where the reference's main bone holds at least 60% | 95% of points |
| **Shape.** By zone (below), how far the surface lies outside and inside the reference body's. This is measured at rest, with each slider alone at its end, then with all at 1 and all at -1. It ignores the neck band, which belongs to the neck contract | 99% of each zone's points within the zone's limits |
| **Girths.** Chest, waist and hips, at rest, lie in this clothing size's band (below) | Band |

### Shape, by zone

A point's zone is that of its main bone. *Outside* means the body sticks out past the reference body there; *inside* means it falls short of it. Both are tested both ways: from the body to the reference, and from the reference to the body. A missing part, such as a foot, therefore counts as inside.

| Zone | Bones | Outside, at most | Inside, at most |
| --- | --- | --- | --- |
| torso | Hips, Spine, Chest, UpperChest, shoulders, breasts, neck below the band | 4 mm | 2.5 cm |
| arms | UpperArm, LowerArm | 4 mm | 2 cm |
| hands | Hand, fingers | 6 mm | 1 cm |
| legs | UpperLeg, LowerLeg, buttocks | 4 mm | 2.5 cm |
| feet | Foot, Toes | 4 mm | 1.5 cm |

The reasoning behind the limits:
- **Outside.** Skin under a garment is pushed at least 4 mm under the cloth (docs/formats/garments.md, Covered skin). A body no more than 4 mm outside the reference stays under the cloth that covers the reference.
- **Inside.** A body that is thinner leaves a gap at hems, cuffs and necklines. Up to 2 to 3 cm, the gap does not read as a different size.
- **Hands and feet.** These are bare more often than covered, so they get more room outside and less inside.

### Girths and clothing sizes

Girths are taken like a tape measure: the convex perimeter of the trunk's cross-section (torso and legs zones, not the arms). Each is found at the level where it applies:

- **Chest:** the largest within 6 cm of the breast bones.
- **Waist:** the smallest between the Hips and Chest bones.
- **Hips:** the largest from 12 cm below the legs' joints to 5 cm above the Hips bone.

A size's band runs from half-way to the next smaller size's reference body to half-way to the next larger one's. At either end of the range, the band reaches as far again past the size's reference as it does on its inner side. So the clothing sizes of one creature size meet at their borders, as docs/design.md asks. Today's reference bodies, in cm:

| Group | Chest (band) | Waist (band) | Hips (band) |
| --- | --- | --- | --- |
| female S | 80.0 (77.1–82.8) | 66.9 (64.2–69.6) | 89.0 (86.1–91.8) |
| female M | 85.7 (82.8–91.5) | 72.2 (69.6–75.3) | 94.7 (91.8–97.8) |
| female L | 97.4 (91.5–103.2) | 78.4 (75.3–81.6) | 101.0 (97.8–104.1) |
| male S | 96.6 (96.3–96.9) | 70.5 (69.0–72.0) | 89.3 (86.5–92.2) |
| male M | 97.3 (96.9–104.4) | 73.5 (72.0–82.1) | 95.0 (92.2–99.3) |
| male L | 111.6 (104.4–118.7) | 90.6 (82.1–99.2) | 103.6 (99.3–107.9) |

The men's sizes are uneven. S and M have almost the same chest, which leaves the S chest band 6 mm wide, and L jumps to 111.6 cm. Fix this when the male body is reworked, either by spacing the reference bodies evenly or by replacing the derived bands with a fixed size table.

## A skin from a scanned person

A scanned person's body is too far from the reference to pass: in its own shape, clothes and pose it is centimetres off. What can come across is how they look: `./run scan_skin` paints the scan onto the group's body as a new skin (`skins/<name>.png`), and the body keeps its mesh, skeleton, weights and sliders, so it passes by construction.

```bash
./run scan_skin downloaded/for-face-work/shirtless/model.glb --group packs/core/groups/male_medium_humanoid_m --name shirtless
```

- The trunk and legs take the scan's colours, found as tools/importers/takeoff.py finds the cloth (same height and direction round the body).
- The arms, hands, neck and the neck band's strip keep the body's own skin, tinted to the scan's bare skin.
- Hands resting on the clothes, and long hair lying on the back, are painted over with the cloth round them, or with the cloth of the front.
- Only tight clothes look right: a tank top, shorts, briefs. A jacket or a dress does not, and neither do sleeves, which would need the arms.

Wear it with `skin: <name>` in an NPC file.

## What passing gives a body

A body that passes:
- has the group's skeleton, so every animation plays on it;
- carries the sliders;
- moves with the shared weights;
- fits inside every garment of the group.

The skin each garment covers is worked out for it when the NPC is loaded, as the stored list belongs to the fitted body (docs/formats/garments.md, How it works). That only hides skin that is under the cloth. Skin that lies outside the cloth, on a body that fails the shape rule, shows through. For example, a Character Creator man converted into a local pack was 2 to 10 cm outside the reference body on the chest and crotch. He showed through a T-shirt, a sweater and shorts, while jeans, where he was within the limits, were clean.

## Bodies that are not human

These rules also apply to bodies with fur, paws or hooves. The parts that are not human stay out of the body mesh:

- **Tails** are parts of their own, like hair: rooted on the Hips bone, with chains of their own. They are not in the body mesh, so the shape and skeleton rules do not see them.
- **Paws and hooves** stay within the feet zone's limits, on the human foot bones and standing flat. A raised heel can be shaped into the mesh to suggest a digitigrade leg. Whether such feet can wear shoes is a question for the garments, not for this contract.
- **Digitigrade legs** with bones of their own break the skeleton rule. They need a group of their own, with its own skeleton, animations and garments.

## Changing the contract

1. Change the `BODY_*` constants in `tools/importers/human_group.py` and this page together.
2. Run `./run human_group check NAME --group GROUP` on every body of every group.
3. Only the bodies are checked, so changing the contract never changes a file.
