# Face generation in the game (an idea, not planned yet)

Today faces are made offline with tools we run ourselves ([face_generation.md](face_generation.md)). One option for later is to let the player make a face in the game's character creation. This page lists what each step would need.

| Step | Model | Size | Runs on | In the game |
|---|---|---|---|---|
| 1. portrait | Z-Image (text to image) | several GB | a strong GPU | the hard part, see below |
| 2. upscale | Real-ESRGAN ×4 | about 64 MB | GPU, or slowly on the CPU | possible |
| 3. landmarks | MediaPipe Face Landmarker (Apache 2.0) | 3.6 MB | CPU | easy, for example through ONNX Runtime from C# |
| 4. fit | none: numpy and scipy maths in `tools/face_photo/fit.py` | none | CPU | port to C# |

All of these are open models and run locally. Nothing needs the network once the files are on disk.

## The portrait step

The text-to-image model is the obstacle: it is several gigabytes and needs a GPU with a lot of memory, which many players won't have.

Still open. Two things may solve it:
- A smaller text-to-image model may come out that is good enough for portraits.
- The game could make sure nothing else is using a lot of GPU memory while the portrait is generated, for example by generating it on a character-creation screen with no 3D scene behind it.

Other options:
- Ship only steps 2–4, so the player gives their own front-on portrait instead of a text prompt. Steps 3–4 alone already make the face; the upscale helps the texture.
- Ship the faces we have already generated, plus the full set of face sliders, and keep generating new faces as our own tool.
- Offer the generator as an optional download for players with a strong GPU.
