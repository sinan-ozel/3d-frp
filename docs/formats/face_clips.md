# Facial clips: `core/animations/face/<name>.glb`

A facial clip animates the ARKit shape weights (ADR 0005, docs/formats/expressions.md). It plays on any head, of any group, because every head has the same shape names. It plays on top of the body clip.

## Files

| File | What it is |
| --- | --- |
| `<name>.glb` | One animation of ARKit shape weights. The weights are on a placeholder triangle that carries the shape names, because engines import shape-weight tracks only with a mesh. |
| `<name>.wav` or `<name>.ogg` | Optional: the sound the clip goes with, such as the spoken line. |
| `<name>.provenance.yaml` | Where the clip and its sound came from. |

## In an NPC file

```yaml
animation: idle_talkingphone_loop     # body clip, from the group
face_animation: talk_test             # facial clip, from core/animations/face
```

`animation: none` plays no body clip: the NPC stands in its rest pose, a T-pose with the head level (for a passport photo of a fitted face; docs/agents/face_from_photo.md). Without `animation`, the NPC plays `idle_talkingphone_loop`.

The engine loops the facial clip on a second AnimationPlayer, so it runs alongside the body clip. Each track drives the shape key of that name on every part of the NPC that has it. The sound plays from the Head bone, in the same animation, so mouth and voice stay in step.

## Lip-sync from speech: `./run lipsync`

```bash
./run lipsync AUDIO.wav --text "what is said" --out packs/core/animations/face/NAME
./run lipsync --say "what to say" --out packs/core/animations/face/NAME
```

`--say` has espeak-ng speak the text, for tests without a recording. It sounds robotic.

[Rhubarb Lip Sync](https://github.com/DanielSWolf/rhubarb-lip-sync) (MIT) finds the mouth shape at each moment of the recording. It uses nine shapes from Preston Blair's set. The text is optional, but it helps. Each Rhubarb shape becomes a mix of ARKit shapes:

| Rhubarb | Sounds | ARKit mix |
| --- | --- | --- |
| X | rest | none |
| A | M, B, P | `mouthPress` 0.4, `mouthRollUpper`/`Lower` 0.15 |
| B | K, S, T, EE | `jawOpen` 0.08, `mouthStretch` 0.3, `mouthSmile` 0.15 |
| C | EH, AE | `jawOpen` 0.25, `mouthStretch` 0.25, `mouthLowerDown` 0.3 |
| D | AA | `jawOpen` 0.5, `mouthLowerDown` 0.4, `mouthUpperUp` 0.2 |
| E | AO, ER | `jawOpen` 0.25, `mouthFunnel` 0.45 |
| F | UW, OW, W | `jawOpen` 0.1, `mouthPucker` 0.8, `mouthFunnel` 0.3 |
| G | F, V | `jawOpen` 0.08, `mouthRollLower` 0.6, `mouthUpperUp` 0.25 |
| H | L | `jawOpen` 0.3, `mouthStretch` 0.1 |

The weights move from one mix to the next with a 50 ms time constant, smoothed forwards and backwards so a shape lands in the middle of its sound. They are sampled at 60 frames a second. The table is `SHAPES` in `tools/lipsync/lipsync.py`.

### Eyes

Unless `--no-eyes` is given, `lipsync` adds blinks and glances, so that a talking face does not stare:

- **Blinks** come every 2 to 5 seconds. A blink closes in 70 ms and opens in 120 ms (`eyeBlinkLeft`/`Right`).
- **Glances** come every 0.6 to 1.8 seconds. The eyes jump in 40 ms to a new place, 9° to 21° to one side and up to 8° up or 10° down. Often they jump back to the listener. These are `eyeLookIn`/`Out`/`Up`/`Down` per eye. For the left eye, `Out` is to the subject's left.
- **The end:** the clip ends with the eyes open and looking ahead, so that it loops.

They are random, but each clip always gets the same ones.

The gaze shapes move only the skin round the eyes. The engine turns the eyeballs (`NpcEyes`, after the animation). It reads each eye's gaze weights from the head and turns its LeftEye or RightEye bone. A weight of 1 is 30° to the side, 20° up or 25° down.

Other sources (a phone's face capture, a video through MediaPipe, NVIDIA Audio2Face) can write the same `.glb`. A tool for each is still to be written.

## In use

| Clip | What it is |
| --- | --- |
| `talk_eyes` | A test line spoken by espeak-ng, with blinks and glances. Every NPC of `testbed/interiors/overnight` plays it. |
| `talk_test` | A test line spoken by espeak-ng. It is played by `young_human`, `carla_head_young_human_body`, `claudia_head_young_human_body` and `trekker_head_young_man_body` in the test room, over the phone clip. |
