"""A group's face expressions: the ARKit 52 shape keys (ADR 0005, docs/formats/expressions.md).

  ./run expressions seed [--group G] [--force] [--ict downloaded/ict_facekit/FaceXModel]

Writes `<group>/expressions/mesh.glb`: the group's reference body (as `sliders/mesh.glb`),
untextured, with one shape key per ARKit expression. `./run sliders refresh` then carries them,
with the sliders, onto every head of the group.

The shapes come from the ICT Face Model Light (ICT-FaceKit, MIT licence): a generic face with
ARKit-style expressions, one full mesh per shape, in centimetres, Y up, facing +Z, `_L` the
subject's left.
  1. The ICT face is placed on the group's reference head by its eyeball centres and nose tip
     (rotation, scale and position).
  2. It is wrapped onto the head's surface.
  3. Each head vertex takes the movement of the nearest point of the wrapped face that faces the
     same way. Lower-lip vertices take only from the ICT lower lip and upper-lip vertices only from
     its upper lip (sliders.carry), so the mouth opens. The eyeballs do not move.
ICT's split `browInnerUp_L/_R` and `cheekPuff_L/_R` are added into ARKit's single shapes;
`cheekRaiser` is not an ARKit shape and is left out. ICT has no `tongueOut`, and our heads have no
tongue, so there is none.
"""

import argparse
from pathlib import Path

import numpy as np
import trimesh
import yaml

import human_group as hg
import sliders as sl
import wrap as wrapmod
from character import load_cooked, weld, write_glb

EXPRESSIONS = sl.EXPRESSIONS
ICT = Path("downloaded/ict_facekit/FaceXModel")
FACE = (0, 9409)                         # ICT vertex range of the face (README, "Face")
EYEBALLS = ((21451, 23021), (23021, 24591))   # left, right
CM = 0.01
MOUTH = (5533, 5517)                     # ICT inner-lip middle points (landmarks 62 and 66)
MOUTH_REACH = 0.04                       # metres from the mouth's middle that the mouth's inside reaches
BLINK_OVERLAP = 1.1                      # a full blink closes the lids this many times their gap
LID_TUCK = 0.0012                        # metres a closed upper lid may pass the lower lid's edge

# ARKit name -> the ICT shapes that make it
ARKIT = {}
for side, suffix in (("Left", "_L"), ("Right", "_R")):
    for s in ("eyeBlink", "eyeLookDown", "eyeLookIn", "eyeLookOut", "eyeLookUp", "eyeSquint", "eyeWide",
              "mouthSmile", "mouthFrown", "mouthDimple", "mouthStretch", "mouthPress", "mouthLowerDown",
              "mouthUpperUp", "browDown", "browOuterUp", "cheekSquint", "noseSneer"):
        ARKIT[s + side] = [s + suffix]
for s in ("jawForward", "jawLeft", "jawRight", "jawOpen", "mouthClose", "mouthFunnel", "mouthPucker",
          "mouthLeft", "mouthRight", "mouthRollLower", "mouthRollUpper", "mouthShrugLower", "mouthShrugUpper"):
    ARKIT[s] = [s]
ARKIT["browInnerUp"] = ["browInnerUp_L", "browInnerUp_R"]
ARKIT["cheekPuff"] = ["cheekPuff_L", "cheekPuff_R"]
ORDER = ["eyeBlinkLeft", "eyeLookDownLeft", "eyeLookInLeft", "eyeLookOutLeft", "eyeLookUpLeft", "eyeSquintLeft",
         "eyeWideLeft", "eyeBlinkRight", "eyeLookDownRight", "eyeLookInRight", "eyeLookOutRight", "eyeLookUpRight",
         "eyeSquintRight", "eyeWideRight", "jawForward", "jawLeft", "jawRight", "jawOpen", "mouthClose",
         "mouthFunnel", "mouthPucker", "mouthLeft", "mouthRight", "mouthSmileLeft", "mouthSmileRight",
         "mouthFrownLeft", "mouthFrownRight", "mouthDimpleLeft", "mouthDimpleRight", "mouthStretchLeft",
         "mouthStretchRight", "mouthRollLower", "mouthRollUpper", "mouthShrugLower", "mouthShrugUpper",
         "mouthPressLeft", "mouthPressRight", "mouthLowerDownLeft", "mouthLowerDownRight", "mouthUpperUpLeft",
         "mouthUpperUpRight", "browDownLeft", "browDownRight", "browInnerUp", "browOuterUpLeft",
         "browOuterUpRight", "cheekPuff", "cheekSquintLeft", "cheekSquintRight", "noseSneerLeft", "noseSneerRight"]
assert sorted(ORDER) == sorted(ARKIT)


def read_obj(path, faces=False):
    """An OBJ's vertex positions, and with faces=True its polygons split into triangles."""
    v, f = [], []
    with open(path) as fh:
        for line in fh:
            if line.startswith("v "):
                v.append(line.split()[1:4])
            elif faces and line.startswith("f "):
                idx = [int(t.split("/")[0]) - 1 for t in line.split()[1:]]
                f += [(idx[0], idx[k], idx[k + 1]) for k in range(1, len(idx) - 1)]
    return np.array(v, float), (np.array(f, int) if faces else None)


def nose_tip(verts):
    """The ICT face's nose tip: the most forward point near the middle line between the eyes and
    the mouth."""
    face = verts[FACE[0]:FACE[1]]
    near = (np.abs(face[:, 0]) < 1.0) & (face[:, 1] > -2.0) & (face[:, 1] < 3.0)
    return face[near][np.argmax(face[near][:, 2])]


def boundary_loops(faces):
    """The open edges of a mesh, as loops of vertex indices."""
    e = np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])
    _, inv, cnt = np.unique(np.sort(e, 1), axis=0, return_inverse=True, return_counts=True)
    nxt = {a: c for a, c in e[cnt[inv.ravel()] == 1]}
    seen, out = set(), []
    for a in nxt:
        if a in seen:
            continue
        loop, cur = [], a
        while cur not in seen and cur in nxt:
            loop.append(cur)
            seen.add(cur)
            cur = nxt[cur]
        out.append(np.array(loop))
    return out


def eye_landmarks(ict, ict_faces, ref_verts, ref_faces, ref):
    """Wrap landmarks that put the ICT eye openings on the reference's: points around each ICT
    opening, paired by angle (on the opening's own ellipse, seen from the front) with points of
    the reference's opening. So the lid edges meet and a blink closes the eye."""
    head = ref.rest[ref.bone("Head")]
    inv = np.linalg.inv(head)

    def local(p):
        return p @ inv[:3, :3].T + inv[:3, 3]

    def nearest_loop(verts, loops, point):
        return min(loops, key=lambda L: np.linalg.norm(local(verts[L]).mean(0) - point))

    def angles(p):
        c = (p.max(0) + p.min(0)) / 2
        half = (p.max(0) - p.min(0)) / 2
        return np.arctan2((p[:, 1] - c[1]) / half[1], (p[:, 0] - c[0]) / half[0])

    ict_loops, ref_loops = boundary_loops(ict_faces), boundary_loops(ref_faces)
    marks, openings = [], {}
    for eye in hg.EYES:
        centre = local(ref.pos(eye)[None])[0]
        a = nearest_loop(ict, ict_loops, centre)
        b = nearest_loop(ref_verts, ref_loops, centre)
        openings[eye] = b
        dense = np.concatenate([ref_verts[b] * (1 - f) + ref_verts[np.roll(b, -1)] * f
                                for f in np.linspace(0, 1, 8, endpoint=False)])
        ta, tb = angles(local(ict[a])), angles(local(dense))
        for th in np.linspace(-np.pi, np.pi, 16, endpoint=False):
            ia = a[np.argmin(np.abs(np.angle(np.exp(1j * (ta - th)))))]
            pb = dense[np.argmin(np.abs(np.angle(np.exp(1j * (tb - th)))))]
            marks.append(([ia], pb))
        print(f"  {eye}: ICT opening {np.ptp(local(ict[a]), 0)[1] * 1000:.1f} mm tall, the head's "
              f"{np.ptp(local(ref_verts[b]), 0)[1] * 1000:.1f} mm; pinned at 16 points")
    return marks, openings


def close_blinks(ref, moved, openings, welded):
    """Scales each eyeBlink so the upper lid's edge meets the lower lid's at the middle of the eye.
    ICT's lids travel as far as its own eye opening needs; a head's opening differs."""
    head = ref.rest[ref.bone("Head")]
    inv = np.linalg.inv(head)
    first = np.zeros(welded.max() + 1, int)
    first[welded] = np.arange(len(welded))
    local = ref.verts @ inv[:3, :3].T + inv[:3, 3]
    for eye, key in (("LeftEye", "eyeBlinkLeft"), ("RightEye", "eyeBlinkRight")):
        q = ORDER.index(key)
        loop = first[openings[eye]]
        p = local[loop]
        cx, cy = (p[:, 0].max() + p[:, 0].min()) / 2, (p[:, 1].max() + p[:, 1].min()) / 2
        mid = np.abs(p[:, 0] - cx) < 0.3 * np.ptp(p[:, 0]) / 2
        up, down = loop[mid & (p[:, 1] > cy)], loop[mid & (p[:, 1] < cy)]
        d = moved[:, q] @ inv[:3, :3].T
        gap = local[up, 1].mean() - local[down, 1].mean()
        closing = d[down, 1].mean() - d[up, 1].mean()
        k = float(np.clip(BLINK_OVERLAP * gap / max(closing, 1e-6), 1.0, 2.0))
        side = np.sign(local[:, 0]) == np.sign(cx)
        moved[side, q] *= k
        # no point of the upper lid ends below the closed lower lid's edge (the corners, where the
        # lids are nearer, would otherwise cross)
        d = moved[:, q] @ inv[:3, :3].T
        lower = loop[p[:, 1] < cy]
        order = np.argsort(local[lower, 0])
        xs, ys = local[lower, 0][order], (local[lower, 1] + d[lower, 1])[order]
        half = np.ptp(p[:, 0]) / 2
        upper = (side & (np.abs(local[:, 0] - cx) < half * 1.2) & (local[:, 1] > cy - 0.002)
                 & (local[:, 1] < cy + 0.015) & ~np.isin(np.arange(len(local)), lower))
        floor = np.interp(local[upper, 0], xs, ys) - LID_TUCK
        end = local[upper, 1] + d[upper, 1]
        d[upper, 1] += np.maximum(floor - end, 0)
        moved[:, q] = d @ head[:3, :3].T
        print(f"  {key}: lids {gap * 1000:.1f} mm apart, ICT closes {closing * 1000:.1f} mm: scaled by {k:.2f}")


def cmd_seed(args):
    group = Path(args.group)
    out = group / EXPRESSIONS
    if out.exists() and not args.force:
        raise SystemExit(f"{out} exists: edit it in Blender, or pass --force to start over (edits are lost)")
    ict = Path(args.ict)
    licence = ict.parent / "LICENSE"
    if not licence.exists() or "MIT License" not in licence.read_text():
        raise SystemExit(f"{licence}: expected ICT-FaceKit's MIT licence next to {ict}")
    ref = hg.load_group_skeleton(group)

    # 1. the ICT face, in metres, placed on the reference head by its eyes and nose tip
    neutral, faces = read_obj(ict / "generic_neutral_mesh.obj", faces=True)
    neutral *= CM
    src = np.array([neutral[a:b].mean(0) for a, b in EYEBALLS] + [nose_tip(neutral)])
    head = ref.rest[ref.bone("Head")]
    _, tip_local = sl.nose_key(ref)
    dst = np.array([ref.pos("LeftEye"), ref.pos("RightEye"), head[:3, :3] @ tip_local + head[:3, 3]])
    s, r, t = sl.similarity(src, dst)
    placed = neutral @ (s * r).T + t
    print(f"ICT face placed: {s:.3f} times its size; eyes and nose tip within "
          f"{np.abs(src @ (s * r).T + t - dst).max() * 1000:.1f} mm")

    # the ICT face part, welded, with every shape's movement and how much it follows the jaw
    lo, hi = FACE
    tri = faces[(faces >= lo).all(1) & (faces < hi).all(1)] - lo
    welded, wpos = weld(placed[lo:hi])
    first = np.zeros(len(wpos), int)
    first[welded] = np.arange(len(welded))
    tri = welded[tri]
    tri = tri[(tri[:, 0] != tri[:, 1]) & (tri[:, 1] != tri[:, 2]) & (tri[:, 2] != tri[:, 0])]
    cache = {}

    def ict_delta(name):
        if name not in cache:
            v, _ = read_obj(ict / f"{name}.obj")
            cache[name] = ((v * CM - neutral)[lo:hi] @ (s * r).T)[first]
        return cache[name]
    deltas = np.stack([sum(ict_delta(n) for n in ARKIT[k]) for k in ORDER], 1)     # (wpos, keys, 3)
    jaw = np.linalg.norm(ict_delta("jawOpen"), axis=1)
    jaw /= jaw.max()

    # 2. the reference head: above the Neck bone, without eyeballs
    above = (hg.to_neck(ref, ref.verts)[:, 1] > 0) & ~sl.eye_vertices(ref)
    rw, rpos = weld(ref.verts)
    rfaces = rw[ref.faces][above[ref.faces].all(1)]
    rused = np.unique(rfaces)
    target = trimesh.Trimesh(rpos[rused], np.searchsorted(rused, rfaces), process=False)
    marks, openings = eye_landmarks(wpos, tri, rpos, rfaces, ref)
    fit = wrapmod.wrap(wpos, tri, target, landmarks=marks, stiffness=(40, 15, 6, 3), steps=3,
                       max_dist=(0.03, 0.006))

    # 3. every reference vertex above the neck takes the shapes' movement there
    moved, dist = sl.carry(fit, tri, deltas, ref.verts, ref.faces, jaw, sl.jaw_share(ref))
    mouth = placed[list(MOUTH)].mean(0)
    near_mouth = np.linalg.norm(ref.verts - mouth, axis=1) < MOUTH_REACH
    n, m = sl.follow_jaw(ref.verts, moved, dist, sl.jaw_share(ref), near_mouth)
    print(f"  inside the mouth: {n} vertices follow the jaw, as fitted to {m} of the chin's")
    reach = above & ((dist < 0.01) | near_mouth)
    moved[~reach] = 0
    close_blinks(ref, moved, openings, rw)
    print(f"  wrapped ICT face on the head: nearest point median {np.median(dist[above]) * 1000:.1f} mm, "
          f"95% {np.quantile(dist[above], 0.95) * 1000:.1f} mm")
    morphs = []
    for q, name in enumerate(ORDER):
        morphs.append((name, sl.clear_eyes(ref, moved[:, q]), None))
        print(f"  {name}: up to {np.linalg.norm(moved[:, q], axis=1).max() * 1000:.1f} mm")
    write_glb(out, ref, name="expressions", extras={"expressions_of": str(group)}, morphs=morphs)

    prov_path = group / "skeleton" / "provenance.yaml"
    prov = yaml.safe_load(prov_path.read_text()) if prov_path.exists() else {}
    prov.pop("changes", None)
    hg.write_provenance(out.parent, prov, "the group's reference body, untextured, with the ARKit expressions as "
                        "shape keys, carried from the ICT Face Model Light by tools/importers/expressions.py",
                        filename="mesh.glb")
    hg.write_provenance(out.parent, {
        "source": "https://github.com/USC-ICT/ICT-FaceKit",
        "title": "ICT Face Model Light (ICT-FaceKit), expression blend shapes",
        "author": "USC Institute for Creative Technologies",
        "licence": "MIT",
        "licence_url": "https://github.com/USC-ICT/ICT-FaceKit/blob/master/LICENSE",
        "attribution": "Copyright (c) 2020 USC Institute for Creative Technologies. MIT License. "
                       "Li et al., Learning Formation of Physically-Based Face Attributes, CVPR 2020.",
    }, "the expression shapes' movement, carried onto the reference head; browInnerUp and cheekPuff "
       "are the sum of ICT's left and right shapes; cheekRaiser left out", filename="ICT-FaceKit")
    print(f"Wrote {out}: {len(ORDER)} ARKit shapes (no tongueOut). Next: ./run sliders refresh --group {group}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("seed", help="write the group's expressions mesh from the ICT face model")
    p.add_argument("--group", default=str(hg.GROUP))
    p.add_argument("--force", action="store_true")
    p.add_argument("--ict", default=str(ICT))
    args = ap.parse_args(argv)
    hg.use_group(args.group)
    {"seed": cmd_seed}[args.cmd](args)


if __name__ == "__main__":
    main()
