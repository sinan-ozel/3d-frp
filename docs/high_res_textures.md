# Higher-resolution textures (a plan, partly built)

Bodies and clothes should hold up closer to the camera, and faces closer still. This page measures where we stand and proposes an order. Video memory is the limit: the game shares a 12 GB card with the LLM ([texture_memory.md](texture_memory.md)).

## Where it stands (female M, 2026-12-24)

| What | Size | Detail |
|---|---|---|
| Skins | 1561 × 2136 | the whole body in one picture: about 1.3 pixels per millimetre of skin |
| Head textures (`faces/`) | 2252 × 3080 | the face takes about 350 pixels across, about 2.5 per millimetre; a generated portrait has about 1000 |
| Garments | 2048² (57), 1024² (51), 512² (21) | the importer keeps them "no sharper than needed", at most 2048 |
| Hair | 512² to 2048² | cards with see-through parts |

All of them are loaded uncompressed, 4 bytes a pixel.

## The order

1. **Block compression first** ([texture_memory.md](texture_memory.md), step 1). It makes every texture 4 to 8 times smaller, with no change to how anything looks. Everything below costs memory, so it comes after this, and it is the best value for the work. Tried as `--compress` in the viewer: the NPCs' textures five times smaller, a face close-up unchanged to the eye.
2. **Faces: a face texture of its own.** Today the portrait is painted into the head's texture, where the face is a small island. Instead, give the front of the face its own surface on the head, with its own UVs (a projection from the front, which is how the portrait is taken anyway) and its own picture, 2048² for the face alone: about 1800 pixels across the face, 5 times today's. The rest of the head keeps its skin texture. The fit (tools/face_photo/fit.py) would write the portrait into that picture directly, which is simpler than today's way through the head's UVs. The seam between the two surfaces needs the blend that is on the TODO already (the texture blend). This replaces the TODO's other idea, laying out the head's UVs again, which would change the head and bake every face again.
   **Done, 2026-12-26**, for young_human and young_man in every size (docs/agents/face_from_photo.md, step 6; engine/adapter/FaceFront.cs). Not 2048² but about 6 pixels per millimetre, as much as a portrait has: 720 × 1152 for young_human, 768 × 1248 for young_man. The head's mesh is not changed: the engine splits it as it loads it, by a mask in the head's UVs, and the head's UVs go along in CUSTOM0 for the lids' shading, the neck's blend and the skin detail, which tiles through them on both surfaces so the pores run on unbroken. The fit paints both pictures from the same colours, so the surfaces meet without a line, and now matches the portrait's colour to the head's skin towards the outline (the texture blend). The sides of the nose and the face, which turn away from the front, stay on the head's texture.
3. **Detail maps for skin and cloth.** A small tiling normal map (pores for skin, a weave for cloth), repeated many times over the body, gives detail up close at almost no memory cost: one 512² map shared by every NPC. Godot's standard material has detail maps built in (`detail_enabled`, with UV2 or a second scale of UV1). Skin first, then the garments that are plain cloth.
   **Done for skin, on by default since 2026-12-25** (`--no-detail` in the viewer leaves it out, `--detail=1.5` makes it stronger; engine/adapter/Detail.cs). The map, packs/core/details/skin.normal.png, is drawn by tools/testbed_assets/details.py: 40 mm of skin each way, soft bumps, the fine net of creases, and pores. It goes on the body and the head where they have no normal map of their own, through a copy of their UVs as UV2, tiled so that one repeat is 40 mm whatever the texture's size (the mesh's own pixels per millimetre: about 1.1 on the body, 3 on the head). In the tavern: textures 1532 → 1534 MB, buffers 199 → 265 MB (the copies of the meshes with UV2, since the first ones stay cached), the same load time. Faces up close get a fine, matte grain instead of plastic; from a metre it hardly shows. Not tried yet: a weave for cloth, which needs a scale per garment, since each garment's UVs are laid out differently.
4. **Larger skins.** 4096 tall instead of 2136, upscaled with Real-ESRGAN (which we have), with the detail map on top. About 4 times the memory per skin before compression.
5. **Garments at their source size.** Many were made at 2048 or 4096 and brought down to 1024 or 512. Import them again at their own size once compression is in.
6. **Full size only near the camera.** Godot does not stream textures. Load two sizes of the large ones (the face picture, the skin) and swap by distance, so a room of 10 NPCs carries full size for the two or three close to the camera. The TODO's "full size only for close and close-up NPCs" is this.

## Measuring

The viewer prints the video memory with each screenshot (`Video memory: textures ..., buffers ..., all ...`, from Godot's own counters). On 2026-12-24, uncompressed: the tavern (nine NPCs and its furniture) 1532 MB of textures, 1809 MB in all; the test room 960 MB and 1187 MB. Before and after each step: those, and a close-up of a face and of a sleeve.
