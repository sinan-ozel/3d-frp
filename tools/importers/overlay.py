"""Make overlays: clothes painted onto the skin (docs/formats/garments.md, Overlays).

  ./run overlay band GROUP... NAME LOOK --from waist --to ankle --color 1d1d22 [--opacity 1] [--label L] [--slots ...]
  ./run overlay band GROUP... NAME neutral --from waist --to ankle [--opacity 0.55] [--slots ...]
  ./run overlay project GROUP... NAME LOOK --glb PANTS.glb --to ankle [--turn 180] [--contrast 3] --author A --licence L --url U [--slots ...]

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

`project` takes the picture of tight trousers modelled on their own (a .glb, any size or stance) and
lays it on the body from the navel down to --to. Each leg is matched by its height down the leg, from
the waistband through the crotch to the hem, and by its angle round the leg's own middle at that
height; above the crotch, each half of the hips round its own middle. So the trousers need not fit
the body: only their picture is used.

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


SAMPLES = 3_000_000     # points spread over the trousers' surface, to look their picture up at
SLICE = 0.01            # of the height of the trousers or legs: slices this thick find each leg's middle


def trousers(path, turn=0.0):
    """The trousers' surface, Y up, turned TURN degrees about the upright so they face +Z as the bodies do:
    positions, triangles, UVs (0..1, v down) and picture."""
    import trimesh
    scene = trimesh.load(path, force="scene")
    v, f, uv, pic = [], [], [], None
    for name in scene.graph.nodes_geometry:
        t, geom = scene.graph[name]
        m = scene.geometry[geom]
        f.append(m.faces + sum(len(x) for x in v))
        v.append(trimesh.transform_points(m.vertices, t))
        uv.append(np.asarray(m.visual.uv, np.float64))
        if pic is None:
            mat = m.visual.material
            pic = getattr(mat, "baseColorTexture", None) or getattr(mat, "image", None)
    if pic is None:
        raise SystemExit(f"{path}: no picture")
    a = np.radians(turn)
    spin = np.array([[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]])
    v = [x @ spin.T for x in v]
    uv = np.concatenate(uv)
    uv[:, 1] = 1 - uv[:, 1]                                   # trimesh turns v up; pictures run down
    return np.concatenate(v), np.concatenate(f), uv, np.asarray(pic.convert("RGB"), np.float64) / 255


def crotch_of(pos, top, bottom):
    """The height of the crotch: the lowest point near the middle, between TOP and BOTTOM."""
    span = top - bottom
    mid = np.median(pos[(pos[:, 1] < top) & (pos[:, 1] > bottom), 0])
    near = (np.abs(pos[:, 0] - mid) < 0.02 * span) & (pos[:, 1] < top - 0.05 * span) & (pos[:, 1] > bottom)
    if not near.any():
        raise SystemExit("cannot find the crotch")
    return float(pos[near, 1].min()), float(mid)


def leg_frame(pos, top, crotch, bottom, mid):
    """Per point: the side (0 right, 1 left of MID), how far down (0 at TOP, 1 at the crotch, 2 at BOTTOM)
    and the angle round that side's middle at that height."""
    down = np.where(pos[:, 1] > crotch, (top - pos[:, 1]) / (top - crotch), 1 + (crotch - pos[:, 1]) / (crotch - bottom))
    side = (pos[:, 0] > mid).astype(int)
    slices = np.clip((down / SLICE).astype(int), 0, int(2 / SLICE) + 1)
    centre = np.zeros((len(pos), 2))
    for sd in (0, 1):
        for k in np.unique(slices[side == sd]):
            here = (side == sd) & (np.abs(slices - k) <= 1)
            pts = pos[here][:, [0, 2]]
            centre[(side == sd) & (slices == k)] = (pts.min(0) + pts.max(0)) / 2
    d = pos[:, [0, 2]] - centre
    return side, down, np.arctan2(d[:, 1], d[:, 0])


def features(side, down, angle):
    # an angle of a radian counts as much as a tenth of the way to the crotch; the sides never meet
    return np.stack([side * 100.0, down * 10.0, np.cos(angle), np.sin(angle)], 1)


def cmd_project(args):
    from scipy.spatial import cKDTree
    tv, tf, tuv, pic = trousers(args.glb, args.turn)
    t_top, t_bottom = tv[:, 1].max(), tv[:, 1].min()
    t_crotch, t_mid = crotch_of(tv, t_top, t_bottom)
    # points spread over the surface, by area, each with its UV
    tri = tv[tf]
    area = np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1)
    rng = np.random.default_rng(3)
    pick = rng.choice(len(tf), SAMPLES, p=area / area.sum())
    r1, r2 = rng.random(SAMPLES), rng.random(SAMPLES)
    flip = r1 + r2 > 1
    r1[flip], r2[flip] = 1 - r1[flip], 1 - r2[flip]
    bary = np.stack([1 - r1 - r2, r1, r2], 1)
    spts = (tri[pick] * bary[..., None]).sum(1)
    suv = (tuv[tf[pick]] * bary[..., None]).sum(1)
    tree = cKDTree(features(*leg_frame(spts, t_top, t_crotch, t_bottom, t_mid)))
    if args.contrast != 1:
        mean = pic.reshape(-1, 3).mean(0)
        pic = np.clip(mean + (pic - mean) * args.contrast, 0, 1)      # details lighter, the cloth as dark
    ph, pw = pic.shape[:2]
    print(f"{args.glb}: {len(tf)} triangles, {t_top - t_bottom:.3f} high, crotch {(t_top - t_crotch) / (t_top - t_bottom):.0%} down")
    for g in args.groups:
        group = Path(g)
        path, pos, uv, tris, on_arms, joints = body_of(group)
        top, bottom = height("waist", joints), height(args.bottom, joints)
        w, h = skin_size(group)
        xyz = np.stack([raster(uv, tris, pos[:, i], w, h)[0] for i in range(3)], -1)
        covered = raster(uv, tris, pos[:, 1], w, h)[1]
        arms, _ = raster(uv, tris, on_arms, w, h)
        alpha = smooth((top - xyz[..., 1]) / EDGE) * smooth((xyz[..., 1] - bottom) / EDGE) * (arms < 0.5) * covered
        crotch, mid = crotch_of(pos[on_arms < 0.5], top, bottom)
        on = alpha > 0
        _, near = tree.query(features(*leg_frame(xyz[on], top, crotch, bottom, mid)), workers=-1)
        at = suv[near]
        px = np.clip((at[:, 0] % 1) * pw, 0, pw - 1).astype(int)
        py = np.clip((at[:, 1] % 1) * ph, 0, ph - 1).astype(int)
        img = np.zeros((h, w, 4))
        img[on, :3] = pic[py, px]
        img[..., 3] = alpha * args.opacity
        img, _ = dilate(img, covered, GUTTER)
        out = group / "overlays" / args.name
        (out / "textures").mkdir(parents=True, exist_ok=True)
        Image.fromarray((img * 255 + 0.5).astype(np.uint8), "RGBA").save(out / "textures" / f"{args.look}.png", optimize=True)
        (out / f"{args.look}.yaml").write_text(yaml.safe_dump(
            {"label": args.label or args.look.replace("_", " ").title(), "texture": f"{args.look}.png"}, sort_keys=False))
        made = out / "overlay.yaml"
        spec = (yaml.safe_load(made.read_text()) or {}) if made.exists() else {}
        if not spec.get("slots"):
            if not args.slots:
                raise SystemExit(f"{made} is new: give its --slots, such as --slots legs thighs waist")
            spec["slots"] = args.slots
            spec["opacity"] = 1.0
        made.write_text(yaml.safe_dump(spec, default_flow_style=None, sort_keys=False))
        (out / "provenance.yaml").write_text(yaml.safe_dump({
            "title": args.title or Path(args.glb).stem, "source": args.url, "author": args.author, "licence": args.licence,
            "changes": f"its picture laid on {path.relative_to(group)}'s texture layout by ./run overlay project, "
                       "leg by leg, by height and angle round the leg; the mesh is not used"}, sort_keys=False))
        print(f"{out}: {args.look}.png, {w}x{h}, waist {top:.3f} m to {args.bottom} {bottom:.3f} m, crotch {crotch:.3f} m")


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
    pr = sub.add_parser("project", help="lay the picture of tight trousers modelled on their own on the body")
    pr.add_argument("groups", nargs="+", help="group folders, then the overlay's name and the look's name")
    pr.add_argument("--glb", required=True, help="the trousers")
    pr.add_argument("--to", dest="bottom", default="ankle", choices=["knee", "ankle", "sole"])
    pr.add_argument("--opacity", type=float, default=1.0)
    pr.add_argument("--contrast", type=float, default=1.0, help="times the picture's differences from its mean colour")
    pr.add_argument("--turn", type=float, default=0.0, help="degrees to turn the trousers about the upright so they face +Z")
    pr.add_argument("--label")
    pr.add_argument("--slots", nargs="+")
    pr.add_argument("--title")
    pr.add_argument("--author", required=True)
    pr.add_argument("--licence", required=True)
    pr.add_argument("--url", required=True)
    args = ap.parse_args(argv)
    if len(args.groups) < 3:
        ap.error("give at least one group, then the overlay's name and the look's name")
    args.groups, args.name, args.look = args.groups[:-2], args.groups[-2], args.groups[-1]
    if not 0 < args.opacity <= 1:
        ap.error("--opacity is between 0 and 1")
    (cmd_project if args.cmd == "project" else cmd_band)(args)


if __name__ == "__main__":
    main()
