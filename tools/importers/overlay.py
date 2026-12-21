"""Make overlays: clothes painted onto the skin (docs/formats/garments.md, Overlays).

  ./run overlay band GROUP... NAME LOOK --from waist --to ankle --color 1d1d22 [--opacity 1] [--label L] [--slots ...]
  ./run overlay band GROUP... NAME neutral --from waist --to ankle [--opacity 0.55] [--slots ...]

An overlay's texture is laid out like the group's skin: the same picture can be painted in any
editor over a copy of skins/<skin>.png. `band` paints one for you: everything on the body between
two heights in the rest pose, in one colour, with a faint weave. --opacity below 1 lets the skin
show through, as tights do.

Heights are named after the group's bones, so one command fits every group:

  waist   at the navel, over the painted underwear
  hips    the hip joints
  knee    the knees
  ankle   just above the ankle bones
  sole    below the feet: the feet are covered too

Writes <group>/overlays/<name>/textures/<look>.png and <look>.yaml, and overlay.yaml with --slots
the first time. Give several groups to paint each from its own body.

The look `neutral` is the picture an NPC colours from the palette, <pack>/cloth_colours/
(`tights (navy)` in an NPC file): light grey, NEUTRAL, with the weave, and not see-through where it
covers. Its --opacity goes into overlay.yaml as the overlay's own, which an NPC file can change
(`tights (tan, 40%)`). It writes no look file.
"""

import argparse
import sys
from pathlib import Path

import numpy as np
import yaml
from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
from gltfio import Gltf  # noqa: E402
from meshio import dilate  # noqa: E402

EDGE = 0.004            # metres over which a band's edge fades in
WEAVE = 0.035           # how far the weave's noise moves the colour, either way
ARMS = ("Shoulder", "Arm", "Hand", "Thumb", "Index", "Middle", "Ring", "Little")   # in bone names
NEUTRAL = "f0f0f0"      # the neutral picture's middle: a colour shows at 0.94 of itself, and the weave is not clipped
GUTTER = 6              # texels the paint grows past the UV islands' edges, against seams at mipmaps


def body_of(group):
    """The group's body mesh: positions, UVs, triangles, how much each vertex is on the arms (0 to 1),
    and its bones' rest positions."""
    bodies = sorted((group / "bodies").glob("*/mesh.glb"))
    if not bodies:
        raise SystemExit(f"{group}: no bodies/<name>/mesh.glb")
    g = Gltf(bodies[0])
    prim = next(p for m in g.json["meshes"] for p in m["primitives"])
    a = prim["attributes"]
    pos, uv = g.accessor(a["POSITION"]).astype(np.float64), g.accessor(a["TEXCOORD_0"]).astype(np.float64)
    tris = g.accessor(prim["indices"]).reshape(-1, 3)
    skin = g.json["skins"][0]["joints"]
    joints = {g.nodes[j].get("name"): g.world(j)[:3, 3] for j in skin}
    arm = np.array([any(k in g.nodes[j].get("name", "") for k in ARMS) for j in skin])
    js, ws = g.accessor(a["JOINTS_0"]).astype(int), g.accessor(a["WEIGHTS_0"]).astype(np.float64)
    on_arms = (ws * arm[js]).sum(1) / ws.sum(1).clip(1e-9)
    return bodies[0], pos, uv, tris, on_arms, joints


def height(place, joints):
    """A named height, in metres, from the bones."""
    y = lambda *names: np.mean([joints[n][1] for n in names])
    try:
        hips, knee, foot = y("LeftUpperLeg", "RightUpperLeg"), y("LeftLowerLeg", "RightLowerLeg"), y("LeftFoot", "RightFoot")
    except KeyError as e:
        raise SystemExit(f"the body has no bone {e}") from None
    return {
        "waist": hips + 0.14,                    # at the navel: over the painted briefs, whose edge is ragged
        "hips": hips,
        "knee": knee,
        "ankle": foot + 0.025,
        "sole": -1.0,
    }[place]


def skin_size(group):
    skins = sorted((group / "skins").glob("*.png"))
    skins = [s for s in skins if s.name.count(".") == 1]
    if not skins:
        raise SystemExit(f"{group}: no skins/<name>.png to take the texture's size from")
    return Image.open(skins[0]).size


def raster(uv, tris, value, w, h):
    """Interpolates a per-vertex value over the UV layout: (values, covered), at texel centres."""
    out = np.zeros((h, w), np.float64)
    covered = np.zeros((h, w), bool)
    px = np.stack([uv[:, 0] * w - 0.5, uv[:, 1] * h - 0.5], 1)         # glTF: v runs down from the top
    for t in tris:
        p = px[t]
        x0, y0 = np.floor(p.min(0)).astype(int)
        x1, y1 = np.ceil(p.max(0)).astype(int)
        x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, w - 1), min(y1, h - 1)
        if x1 < x0 or y1 < y0:
            continue
        xs, ys = np.meshgrid(np.arange(x0, x1 + 1), np.arange(y0, y1 + 1))
        (ax, ay), (bx, by), (cx, cy) = p
        d = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
        if abs(d) < 1e-12:
            continue
        l0 = ((by - cy) * (xs - cx) + (cx - bx) * (ys - cy)) / d
        l1 = ((cy - ay) * (xs - cx) + (ax - cx) * (ys - cy)) / d
        l2 = 1 - l0 - l1
        inside = (l0 >= -1e-6) & (l1 >= -1e-6) & (l2 >= -1e-6)
        out[ys[inside], xs[inside]] = (l0 * value[t[0]] + l1 * value[t[1]] + l2 * value[t[2]])[inside]
        covered[ys[inside], xs[inside]] = True
    return out, covered


def smooth(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def cmd_band(args):
    neutral = args.look == "neutral"
    if neutral and args.color:
        raise SystemExit("the neutral picture has no --color: an NPC file gives it one from the palette")
    if not neutral and not args.color:
        raise SystemExit("give a --color, such as 1d1d22, or paint the look 'neutral'")
    colour = NEUTRAL if neutral else args.color
    rgb = np.array([int(colour.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)], np.float64) / 255
    for g in args.groups:
        group = Path(g)
        path, pos, uv, tris, on_arms, joints = body_of(group)
        top, bottom = height(args.top, joints), height(args.bottom, joints)
        if top <= bottom:
            raise SystemExit(f"--from {args.top} is not above --to {args.bottom}")
        w, h = skin_size(group)
        y, covered = raster(uv, tris, pos[:, 1], w, h)
        arms, _ = raster(uv, tris, on_arms, w, h)            # hands hang below the waist: never paint them
        alpha = smooth((top - y) / EDGE) * smooth((y - bottom) / EDGE) * (arms < 0.5) * covered
        weave = np.random.default_rng(7).normal(0, WEAVE, (h, w))
        img = np.clip(rgb[None, None] * (1 + weave[..., None]), 0, 1)
        img = np.concatenate([img, alpha[..., None] * (1.0 if neutral else args.opacity)], 2)
        img, _ = dilate(img, covered, GUTTER)                # the gutter takes the paint beside it

        out = group / "overlays" / args.name
        (out / "textures").mkdir(parents=True, exist_ok=True)
        Image.fromarray((img * 255 + 0.5).astype(np.uint8), "RGBA").save(out / "textures" / f"{args.look}.png", optimize=True)
        if not neutral:
            (out / f"{args.look}.yaml").write_text(yaml.safe_dump(
                {"label": args.label or args.look.replace("_", " ").title(), "texture": f"{args.look}.png"}, sort_keys=False))
        made = out / "overlay.yaml"
        spec = (yaml.safe_load(made.read_text()) or {}) if made.exists() else {}
        if not spec.get("slots"):
            if not args.slots:
                raise SystemExit(f"{made} is new: give its --slots, such as --slots legs thighs waist")
            spec["slots"] = args.slots
        if neutral:
            spec["opacity"] = args.opacity
        made.write_text(yaml.safe_dump(spec, default_flow_style=None, sort_keys=False))
        prov = out / "provenance.yaml"
        if not prov.exists():
            prov.write_text(yaml.safe_dump({
                "source": "generated", "licence": "CC0-1.0",
                "changes": f"painted by ./run overlay band on {path.relative_to(group)}'s texture layout"}, sort_keys=False))
        share = alpha[covered].mean()
        print(f"{out}: {args.look}.png, {w}x{h}, {args.top} {top:.3f} m to {args.bottom} {bottom:.3f} m, "
              f"{share:.0%} of the skin, opacity {args.opacity:g}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("band", help="paint the body between two heights in one colour")
    b.add_argument("groups", nargs="+", help="group folders, then the overlay's name and the look's name")
    b.add_argument("--from", dest="top", default="waist", choices=["waist", "hips", "knee", "ankle"])
    b.add_argument("--to", dest="bottom", default="ankle", choices=["hips", "knee", "ankle", "sole"])
    b.add_argument("--color", help="hex, such as 1d1d22; none for the look neutral")
    b.add_argument("--opacity", type=float, default=1.0, help="1 hides the skin; tights are about 0.5")
    b.add_argument("--label")
    b.add_argument("--slots", nargs="+")
    args = ap.parse_args(argv)
    if len(args.groups) < 3:
        ap.error("give at least one group, then the overlay's name and the look's name")
    args.groups, args.name, args.look = args.groups[:-2], args.groups[-2], args.groups[-1]
    if not 0 < args.opacity <= 1:
        ap.error("--opacity is between 0 and 1")
    cmd_band(args)


if __name__ == "__main__":
    main()
