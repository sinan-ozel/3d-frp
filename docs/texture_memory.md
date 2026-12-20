# Texture memory

The game shares a 12 GB graphics card with a local LLM, so the less the textures take, the larger the model or the room can be.

## Where it stands

`AssetLoader.LoadTexture` reads a PNG or JPG and hands it to the card as it is: 4 bytes a pixel, plus a third more for mipmaps. A 2048 × 2048 skin takes 21 MB; a 4096 × 4096 one takes 85 MB. Each NPC also gets a skin of its own, blended with its face (`NeckBlend`), which no other NPC shares. The textures in `female_medium_humanoid_m` alone would take about 1.5 GB this way, if all were loaded.

## Step 1: block compression (do first)

Every card since about 2010 reads block-compressed textures directly. Compressing them gives:

| format | bytes a pixel | for |
|---|---|---|
| uncompressed | 4 | today |
| BC7 | 1 | color with see-through parts, the best quality |
| BC1 | 0.5 | opaque color |
| BC5 | 1 | normal maps |

That is 4 to 8 times less, with no change to shaders or materials. Godot can do it at load time (`Image.Compress`), which costs time at every load; or a tool can compress them once, into files the engine loads as they are. The blended NPC skin is made at runtime, so it is compressed at runtime.

## Step 2, perhaps: TSNC

[Intel's Texture Set Neural Compression](https://github.com/intel/tsnc) (MIT license) compresses a material's maps (color, normal, roughness) together, and a small neural network rebuilds them on the card. In Intel's test, block compression took 40 MB, TSNC's quality preset 20 MB and its smallest preset 10.6 MB. That is 2 to 4 times less than step 1. The "up to 18 times" headline compares against uncompressed textures.

The plan, if we take it: train offline with Intel's tools, and write only the loading and decoding in C# and in shaders. Porting the training would be a long project.

Before starting, find out:

- **Where it decodes.** If it decodes into block-compressed textures when loading, it saves disk space and downloads, not video memory. Only decoding at each texture read saves video memory.
- **What decoding at each read needs.** Every material that uses it needs a shader of its own instead of Godot's standard material, including the shaders for garments, skins and see-through parts. Filtering and mipmaps have to work, and the cost per pixel has to be acceptable on cards without Intel's matrix units.
- **What it gains here.** Most of our maps are color only. Many garments have no normal or roughness map, so a set of maps compressed together has less to share.

Decide after step 1, with the video memory of a full room measured.
