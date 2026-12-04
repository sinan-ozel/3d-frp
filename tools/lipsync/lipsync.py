"""Lip-sync: a speech recording to a face clip (docs/formats/face_clips.md).

  ./run lipsync AUDIO.wav --text "what is said" --out packs/core/animations/face/NAME
  ./run lipsync --say "what to say" --out packs/core/animations/face/NAME     (espeak-ng speaks it)

Rhubarb Lip Sync (MIT) finds the mouth shape at each moment of the recording: nine shapes, A to H
and X (rest), from Preston Blair's set. Each becomes a mix of ARKit shapes (SHAPES below), the
mixes are blended over BLEND seconds, and the result is written as a face clip:

  NAME.glb   one animation of the ARKit shape weights, sampled at FPS, on a placeholder mesh that
             carries the ARKit shape names (engines import shape weight tracks only with a mesh)
  NAME.wav   the recording, played with the clip
  NAME.provenance.yaml

The text is optional for a recording but helps Rhubarb find the sounds.
"""

import argparse
import json
import shutil
import struct
import subprocess
import tempfile
from datetime import date
from pathlib import Path

import numpy as np

FPS = 60
BLEND = 0.05            # seconds: time constant of the move from one mouth shape to the next

# Rhubarb's mouth shapes as ARKit shape weights (Rhubarb README, "Mouth shapes")
SHAPES = {
    "X": {},                                                                    # rest
    "A": {"mouthPressLeft": 0.4, "mouthPressRight": 0.4, "mouthRollUpper": 0.15,
          "mouthRollLower": 0.15},                                              # M, B, P: lips pressed
    "B": {"jawOpen": 0.08, "mouthStretchLeft": 0.3, "mouthStretchRight": 0.3,
          "mouthSmileLeft": 0.15, "mouthSmileRight": 0.15},                    # K, S, T, EE: teeth nearly closed
    "C": {"jawOpen": 0.25, "mouthStretchLeft": 0.25, "mouthStretchRight": 0.25,
          "mouthLowerDownLeft": 0.3, "mouthLowerDownRight": 0.3},              # EH, AE: open
    "D": {"jawOpen": 0.5, "mouthLowerDownLeft": 0.4, "mouthLowerDownRight": 0.4,
          "mouthUpperUpLeft": 0.2, "mouthUpperUpRight": 0.2},                  # AA: wide open
    "E": {"jawOpen": 0.25, "mouthFunnel": 0.45},                                # AO, ER: slightly rounded
    "F": {"jawOpen": 0.1, "mouthPucker": 0.8, "mouthFunnel": 0.3},              # UW, OW, W: puckered
    "G": {"jawOpen": 0.08, "mouthRollLower": 0.6, "mouthUpperUpLeft": 0.25,
          "mouthUpperUpRight": 0.25},                                           # F, V: teeth on the lower lip
    "H": {"jawOpen": 0.3, "mouthStretchLeft": 0.1, "mouthStretchRight": 0.1},  # L: tongue up, mouth open
}
NAMES = sorted({k for mix in SHAPES.values() for k in mix})


def rhubarb(wav, text=None):
    """Rhubarb's mouth cues: [(start seconds, end seconds, shape)]."""
    cmd = ["rhubarb", "-f", "json", "--extendedShapes", "GHX", "-q"]
    with tempfile.TemporaryDirectory() as tmp:
        if text:
            dialog = Path(tmp) / "dialog.txt"
            dialog.write_text(text)
            cmd += ["-d", str(dialog)]
        out = subprocess.run(cmd + [str(wav)], check=True, capture_output=True, text=True).stdout
    return [(c["start"], c["end"], c["value"]) for c in json.loads(out)["mouthCues"]]


def curves(cues):
    """Shape weights over time: (times, (frames, len(NAMES))). Each cue's mix is the target; the
    weights move towards it with time constant BLEND, run forwards and backwards so that a shape is
    reached around the middle of its cue, not late."""
    end = cues[-1][1]
    t = np.arange(int(np.ceil(end * FPS)) + 1) / FPS
    target = np.zeros((len(t), len(NAMES)))
    for start, stop, shape in cues:
        frames = (t >= start) & (t < stop)
        for name, value in SHAPES[shape].items():
            target[frames, NAMES.index(name)] = value
    a = 1 - np.exp(-1 / (FPS * BLEND))
    out = target.copy()
    for order in (range(1, len(t)), range(len(t) - 2, -1, -1)):
        step = 1 if order.step == 1 else -1
        for i in order:
            out[i] = out[i - step] + a * (out[i] - out[i - step])
    out[0] = out[-1] = 0
    return t, out


def write_clip(path, name, times, weights):
    """A glTF binary: one triangle with the shapes as (empty) morph targets, and one animation of
    their weights."""
    bin_ = bytearray()
    views, accessors = [], []

    def add(array, kind, target=None, bounds=False):
        array = np.ascontiguousarray(array, np.float32)
        while len(bin_) % 4:
            bin_.append(0)
        view = {"buffer": 0, "byteOffset": len(bin_), "byteLength": array.nbytes}
        if target:
            view["target"] = target
        views.append(view)
        bin_.extend(array.tobytes())
        acc = {"bufferView": len(views) - 1, "componentType": 5126, "count": len(array), "type": kind}
        if bounds:
            flat = array.reshape(len(array), -1)
            acc["min"], acc["max"] = flat.min(0).tolist(), flat.max(0).tolist()
        accessors.append(acc)
        return len(accessors) - 1

    tri = np.array([[0, 0, 0], [0.001, 0, 0], [0, 0.001, 0]])
    pos = add(tri, "VEC3", 34962, bounds=True)
    zero = add(np.zeros((3, 3)), "VEC3", 34962, bounds=True)
    inp = add(times, "SCALAR", bounds=True)
    out = add(weights.reshape(-1), "SCALAR")
    gltf = {
        "asset": {"version": "2.0", "generator": "tools/lipsync/lipsync.py"},
        "scene": 0, "scenes": [{"nodes": [0]}],
        "nodes": [{"name": "Face", "mesh": 0}],
        "meshes": [{"name": "Face", "primitives": [{"attributes": {"POSITION": pos},
                                                     "targets": [{"POSITION": zero}] * len(NAMES)}],
                    "weights": [0.0] * len(NAMES), "extras": {"targetNames": NAMES}}],
        "animations": [{"name": name, "samplers": [{"input": inp, "output": out, "interpolation": "LINEAR"}],
                        "channels": [{"sampler": 0, "target": {"node": 0, "path": "weights"}}]}],
        "buffers": [{"byteLength": len(bin_)}], "bufferViews": views, "accessors": accessors,
    }
    js = json.dumps(gltf, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    while len(bin_) % 4:
        bin_.append(0)
    with open(path, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(bin_)))
        f.write(struct.pack("<II", len(js), 0x4E4F534A) + js)
        f.write(struct.pack("<II", len(bin_), 0x004E4942) + bytes(bin_))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("audio", nargs="?", help="a WAV recording of the line")
    ap.add_argument("--text", help="what the recording says (optional, improves the result)")
    ap.add_argument("--say", help="no recording: speak this text with espeak-ng")
    ap.add_argument("--voice", default="en-us", help="espeak-ng voice for --say (default en-us)")
    ap.add_argument("--out", required=True, help="clip path without extension, e.g. packs/core/animations/face/hello")
    args = ap.parse_args(argv)
    if bool(args.audio) == bool(args.say):
        ap.error("give either AUDIO or --say")
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    wav = out.with_suffix(".wav")
    if args.say:
        subprocess.run(["espeak-ng", "-v", args.voice, "-s", "150", "-w", str(wav), args.say], check=True)
        text, source = args.say, f"spoken by espeak-ng ({args.voice}) from the text"
        licence = "own work: speech synthesised by espeak-ng (its GPL covers the program, not what it says)"
    else:
        if Path(args.audio).resolve() != wav.resolve():
            shutil.copyfile(args.audio, wav)
        text, source = args.text, f"recording {args.audio}"
        licence = "that of the recording"
    cues = rhubarb(wav, text)
    times, weights = curves(cues)
    write_clip(out.with_suffix(".glb"), out.name, times, weights)
    used = sorted({c[2] for c in cues})
    prov = (f"title: {out.name}\nsource: {source}\ntext: {json.dumps(text)}\n"
            f"made: '{date.today().isoformat()}'\nlicence: {licence}\n"
            f"changes: mouth shapes found by Rhubarb Lip Sync {'(with the text)' if text else ''}, "
            f"turned into ARKit shape weights by tools/lipsync/lipsync.py\n")
    out.with_suffix(".provenance.yaml").write_text(prov)
    print(f"Wrote {out}.glb ({times[-1]:.2f} s, {len(cues)} mouth cues, shapes {''.join(used)}) and {wav.name}")


if __name__ == "__main__":
    main()
