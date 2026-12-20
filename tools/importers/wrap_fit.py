"""SET ASIDE (Nov 30, 2026): the earlier wrap-and-bake approach, replaced by human_group.py (neck
contract). Not run by any service; kept for reference only.

Build the human group: one reference mesh, then every source fitted onto it.

  ./run human_group reference SOURCE --bonemap B --eyes-from SOURCE2 --eyes-bonemap B2
  ./run human_group fit SOURCE --bonemap B --name NAME

GROUP defaults to packs/core/groups/female_medium_humanoid_m. See docs/folder_structure.md (Groups) and docs/design.md
(Characters, Seam contract).

reference: cuts SOURCE at a plane across the middle of the neck into the reference head and
  body. Both pieces share the cut ring. The ring is weighted fully to the Neck bone. Faces
  weighted fully to the eye bones are dropped; the eyeball comes from SOURCE2 instead.
  Writes GROUP/reference/{head,body,eyes}/mesh.glb and GROUP/eyes/<eye texture>.png.

fit: poses the reference to SOURCE's skeleton, wraps it onto SOURCE's surface with the ring held
  at the reference ring (in SOURCE's neck frame) and the eye openings pinned to SOURCE's eye
  bones, then bakes SOURCE's textures onto the reference UVs. Within 4 cm of the ring the fit
  follows the reference neck rather than the source, so collars and hoods do not bend it. Skin
  colour across the ring is matched by the engine when it assembles an NPC.
  Writes GROUP/heads/NAME, GROUP/bodies/NAME, GROUP/faces/NAME.png, GROUP/skins/NAME.png.

Bone rests are made canonical for every character: each bone's Y axis points at its main child,
Z towards the front. The eye bones are world-aligned. So the neck frame means the same thing on
every skeleton, whichever rig it came from.
"""

import argparse
import datetime
import re
import sys
from pathlib import Path

import numpy as np
import trimesh
import yaml
from PIL import Image
from scipy.spatial import cKDTree

import wrap as wrapmod
from gltfio import Gltf
from character import (Character, components, load_character, submesh, weld,
                       write_glb, FORWARD)
from meshio import dilate, face_tangents, orthonormal_frame, sample, save_texture, load_texture
from uv_transfer import rasterize

GROUP = Path("packs/core/groups/female_medium_humanoid_m")
TEX = 2048
RING_FREE = 0.04            # metres either side of the ring where the fit ignores the source surface
EYES = ("LeftEye", "RightEye")


# ---- skeleton conventions ----------------------------------------------------------------------

def canonicalize(c):
    """Rewrite bone rest rotations: Y towards the main child, Z to the front. Eyes world-aligned."""
    rest = c.rest.copy()
    for i, name in enumerate(c.names):
        p = c.rest[i][:3, 3]
        child = wrapmod.CHILD.get(name)
        if name in EYES:
            r = np.eye(3)
        elif child and c.pos(child) is not None and np.linalg.norm(c.pos(child) - p) > 1e-6:
            y = c.pos(child) - p
            y /= np.linalg.norm(y)
            z = FORWARD if abs(y @ FORWARD) < 0.9 else np.array([0.0, 1.0, 0.0])
            x = np.cross(y, z)
            x /= np.linalg.norm(x)
            r = np.c_[x, y, np.cross(x, y)]
        else:
            r = None
        if r is not None:
            rest[i][:3, :3] = r
    for i in range(len(c.names)):                       # leaves and extras: the parent's rotation
        if np.allclose(rest[i][:3, :3], c.rest[i][:3, :3]) and c.names[i] not in EYES and c.parents[i] >= 0 \
                and wrapmod.CHILD.get(c.names[i]) is None:
            rest[i][:3, :3] = rest[c.parents[i]][:3, :3]
    c.rest = rest
    return c


def neck_frame(c):
    return c.rest[c.bone("Neck")]


def reassign(c, allowed, to):
    """Move all weight on bones outside `allowed` to bone `to`; keep the four largest."""
    n, nb = len(c.verts), len(c.names)
    dense = np.zeros((n, nb))
    for k in range(4):
        np.add.at(dense, (np.arange(n), c.joints[:, k]), c.weights[:, k])
    out = np.setdiff1d(np.arange(nb), list(allowed))
    dense[:, to] += dense[:, out].sum(1)
    dense[:, out] = 0
    j = np.argsort(-dense, 1)[:, :4]
    w = np.take_along_axis(dense, j, 1)
    c.joints, c.weights = j, w / w.sum(1, keepdims=True).clip(1e-9)


def eye_faces(c):
    eye = [c.bone(e) for e in EYES if c.bone(e) is not None]
    w_eye = np.where(np.isin(c.joints, eye), c.weights, 0).sum(1)
    return w_eye[c.faces].min(1) > 0.99


# ---- reference ---------------------------------------------------------------------------------

def cut(c, point, normal):
    """Split faces along a plane. Returns (new character, face is above plane, ring vertex indices)."""
    d = (c.verts - point) @ normal
    d[np.abs(d) < 1e-7] = 1e-7
    above = d > 0
    verts, normals, uv = list(c.verts), list(c.normals), list(c.uv)
    joints, weights = list(c.joints), list(c.weights)
    neck = c.bone("Neck")
    cache = {}

    def edge_vertex(a, b):
        key = (min(a, b), max(a, b))
        if key not in cache:
            t = d[a] / (d[a] - d[b])
            verts.append(c.verts[a] + t * (c.verts[b] - c.verts[a]))
            n = c.normals[a] + t * (c.normals[b] - c.normals[a])
            normals.append(n / max(np.linalg.norm(n), 1e-12))
            uv.append(c.uv[a] + t * (c.uv[b] - c.uv[a]))
            joints.append(np.array([neck, 0, 0, 0]))
            weights.append(np.array([1.0, 0, 0, 0]))
            cache[key] = len(verts) - 1
        return cache[key]

    faces, labels, parts = [], [], []
    for fi, f in enumerate(c.faces):
        s = above[f]
        if s.all() or not s.any():
            faces.append(f); labels.append(bool(s[0])); parts.append(c.face_part[fi])
            continue
        lone = int(np.nonzero(s != (s.sum() >= 2))[0][0])
        p, q, r = f[lone], f[(lone + 1) % 3], f[(lone + 2) % 3]
        e1, e2 = edge_vertex(p, q), edge_vertex(p, r)
        for tri, lab in (((p, e1, e2), bool(s[lone])), ((e1, q, r), not s[lone]), ((e1, r, e2), not s[lone])):
            faces.append(np.array(tri)); labels.append(lab); parts.append(c.face_part[fi])
    out = Character(c.names, c.parents, c.rest, np.array(verts), np.array(normals), np.array(uv),
                    np.array(faces), np.array(parts), np.array(joints), np.array(weights), c.parts)
    return out, np.array(labels), np.array(sorted(cache.values()))


def fit_uv(uv):
    """Scale and move UVs uniformly to fill 0.01..0.99."""
    lo, hi = uv.min(0), uv.max(0)
    return 0.01 + 0.98 * (uv - lo) / (hi - lo).max()


def cmd_reference(args):
    group = Path(args.group)
    c = canonicalize(load_character(args.source, args.bonemap))
    keep = ~eye_faces(c)
    print(f"Reference from {args.source}: {len(c.verts)} vertices, {(~keep).sum()} eyeball faces dropped")
    c, _ = submesh(c, keep)
    neck, head = c.pos("Neck"), c.pos("Head")
    axis = (head - neck) / np.linalg.norm(head - neck)
    point = neck + args.ring * (head - neck)
    c, above, ring = cut(c, point, axis)
    nw, _ = weld(c.verts[ring])
    print(f"  ring: {len(np.unique(nw))} positions ({len(ring)} vertices with UV seams), "
          f"{args.ring:.0%} of the way from Neck to Head")
    head_c, head_idx = submesh(c, above)
    body_c, body_idx = submesh(c, ~above)
    neck_subtree = c.subtree(c.bone("Neck"))
    reassign(head_c, neck_subtree, c.bone("Neck"))
    reassign(body_c, [b for b in range(len(c.names)) if b not in neck_subtree or b == c.bone("Neck")], c.bone("Neck"))
    head_c.uv, body_c.uv = fit_uv(head_c.uv), fit_uv(body_c.uv)
    prov = provenance(args.source)
    write_glb(group / "reference/head/mesh.glb", head_c, bones=neck_subtree, name="head")
    write_glb(group / "reference/body/mesh.glb", body_c, name="body")
    write_provenance(group / "reference/head", prov, "cut from the source at the neck ring; eyeballs removed; UVs rescaled")
    write_provenance(group / "reference/body", prov, "cut from the source at the neck ring; UVs rescaled")
    print(f"  wrote reference head ({len(head_c.verts)} vertices) and body ({len(body_c.verts)} vertices)")
    hw, _ = weld(head_c.verts)
    loops = boundary_loops(hw.max() + 1, hw[head_c.faces])
    first = np.zeros(hw.max() + 1, int)
    first[hw] = np.arange(len(hw))
    depth = []
    for side in EYES:
        centre = min((head_c.verts[first[l]].mean(0) for l in loops), key=lambda m: np.linalg.norm(m - c.pos(side)))
        depth.append(float((centre - c.pos(side)) @ FORWARD))
    print(f"  eye openings sit {np.mean(depth) * 1000:.1f} mm in front of the eye bones")
    write_eyes(group, args, np.mean(depth))


def write_eyes(group, args, opening_depth):
    """The group's eyeball: from a source with separate eyeball meshes on the eye bones, scaled by
    --eye-scale (1 keeps the source's size: right when the eyes come from the reference source)."""
    from gltfio import GlbWriter
    e = canonicalize(load_character(args.eyes_from, args.eyes_bonemap))
    sel = eye_faces(e)
    w = GlbWriter()
    w.add("materials", {"name": "eye", "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0.0, "roughnessFactor": 0.3}})
    region = None
    for side in EYES:
        b = e.bone(side)
        side_faces = sel & (np.isin(e.joints, [b]) & (e.weights > 0.99)).any(1)[e.faces].all(1)
        piece, _ = submesh(e, side_faces)
        lab = components(len(piece.verts), piece.faces)
        parts = [submesh(piece, lab[piece.faces[:, 0]] == k)[0] for k in np.unique(lab)]
        # Only the piece with the iris and sclera: the largest in the texture. Others are a back
        # cap or a cornea shell meant to be transparent.
        front = int(np.argmax([np.prod(p.uv.max(0) - p.uv.min(0)) for p in parts]))
        parts, front = [parts[front]], 0
        lo, hi = parts[front].uv.min(0), parts[front].uv.max(0)
        region = region or (lo, hi)
        front_z = (np.concatenate([p.verts for p in parts]) - e.pos(side))[:, 2].max()
        scale = args.eye_scale
        prims = []
        for k, p in enumerate(parts):
            local = (p.verts - e.pos(side)) * scale        # eye bones are world-aligned
            uvn = (p.uv - lo) / (hi - lo) if k == front else 0.01 + 0.06 * (p.uv - p.uv.min(0)) / np.maximum(p.uv.max(0) - p.uv.min(0), 1e-9)
            prims.append(w.primitive(local, p.faces, p.normals, uvn, material=0))
        w.json["scenes"][0]["nodes"].append(w.add("nodes", {"name": side, "mesh": w.add("meshes", {"name": side, "primitives": prims})}))
        print(f"  eyeball {side}: {len(parts)} pieces, front of the cornea {front_z * scale * 1000:.1f} mm in front of the "
              f"eye bone, eye openings at {opening_depth * 1000:.1f} mm")
    (group / "reference/eyes").mkdir(parents=True, exist_ok=True)
    w.save(group / "reference/eyes/mesh.glb")
    prov = provenance(args.eyes_from)
    write_provenance(group / "reference/eyes", prov, "eyeball faces taken from the source, moved into eye-bone space, UVs scaled to 0..1")
    img = Image.open(e.parts[0].image).convert("RGB")
    W, H = img.size
    lo, hi = region
    box = (int(lo[0] * W), int(lo[1] * H), int(np.ceil(hi[0] * W)), int(np.ceil(hi[1] * H)))
    (group / "eyes").mkdir(parents=True, exist_ok=True)
    img.crop(box).resize((512, 512), Image.LANCZOS).save(group / "eyes" / f"{args.eye_name}.png")
    write_provenance(group / "eyes", prov, f"cropped from the colour texture, pixels {box}", f"{args.eye_name}.png")
    print(f"  wrote eyes/{args.eye_name}.png")


# ---- fit ---------------------------------------------------------------------------------------

def load_reference(group):
    head = load_character(group / "reference/head/mesh.glb", "standard")
    body = load_character(group / "reference/body/mesh.glb", "standard")
    remap = np.array([body.names.index(n) for n in head.names])
    nh = len(head.verts)
    t = Character(body.names, body.parents, body.rest,
                  np.r_[head.verts, body.verts], np.r_[head.normals, body.normals], np.r_[head.uv, body.uv],
                  np.r_[head.faces, body.faces + nh], np.zeros(len(head.faces) + len(body.faces), int),
                  np.r_[remap[head.joints], body.joints], np.r_[head.weights, body.weights], [])
    return t, nh


def boundary_loops(n, faces):
    e = np.sort(np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]]), 1)
    uniq, count = np.unique(e, axis=0, return_counts=True)
    b = uniq[count == 1]
    if not len(b):
        return []
    lab = components(n, np.c_[b, b[:, :1]])
    used = np.unique(b)
    return [used[lab[used] == k] for k in np.unique(lab[used])]


def cmd_fit(args):
    group = Path(args.group)
    t, nh = load_reference(group)
    s = canonicalize(load_character(args.source, args.bonemap))
    print(f"Fitting the reference onto {args.source}")
    missing = [b for b in ("Neck", "Head", "LeftEye", "RightEye") if s.bone(b) is None]
    if missing:
        raise SystemExit(f"source lacks bones {missing}")

    # target surface: welded, without eyeballs, small pieces (teeth, hair cards, jewellery) dropped
    keep = ~eye_faces(s)
    w_of, wpos = weld(s.verts)
    wf = w_of[s.faces]
    lab = components(len(wpos), wf)
    size = np.bincount(lab)
    big = size[lab[wf[:, 0]]] >= 0.02 * len(wpos)
    keep &= big
    target = trimesh.Trimesh(wpos, wf[keep], process=False)
    print(f"  target: {keep.sum()} of {len(s.faces)} faces (dropped eyeballs and pieces under 2%)")

    # pose, weld
    mats = wrapmod.pose_transforms(t, s)
    posed = wrapmod.skin(t.verts, t.joints, t.weights, mats)
    tw, _ = weld(t.verts)
    nwv = tw.max() + 1
    first = np.zeros(nwv, int)
    first[tw[::-1]] = np.arange(len(tw))[::-1]
    x0 = posed[first]
    faces_w = tw[t.faces]
    faces_w = faces_w[(faces_w[:, 0] != faces_w[:, 1]) & (faces_w[:, 1] != faces_w[:, 2]) & (faces_w[:, 0] != faces_w[:, 2])]

    # ring: welded vertices shared by head and body pieces
    ring = np.intersect1d(np.unique(tw[:nh]), np.unique(tw[nh:]))
    to_s = neck_frame(s) @ np.linalg.inv(neck_frame(t))
    ring_ref = t.verts[first[ring]]
    fixed = {int(i): to_s[:3, :3] @ p + to_s[:3, 3] for i, p in zip(ring, ring_ref)}

    # Eye size: how far the front of the source's own eyeball sits in front of its eye bone,
    # against the group's eyeball. The eyeball is scaled by this ratio, and the eye openings sit
    # that much nearer or further. Without eyeballs in the source, the eye spacing decides.
    ref_eye = Gltf(group / "reference/eyes/mesh.glb")
    ref_front = max(ref_eye.accessor(m["primitives"][0]["attributes"]["POSITION"])[:, 2].max() for m in ref_eye.json["meshes"])
    fronts = []
    for side in EYES:
        sel = eye_faces(s) & (np.isin(s.joints, [s.bone(side)]) & (s.weights > 0.99)).any(1)[s.faces].all(1)
        if sel.any():
            fronts.append(((s.verts[np.unique(s.faces[sel])] - s.pos(side)) @ FORWARD).max())
    spacing = lambda c: np.linalg.norm(c.pos("LeftEye") - c.pos("RightEye"))
    eye_scale = float(np.mean(fronts) / ref_front) if fronts else float(spacing(s) / spacing(t))
    print(f"  eyeball scale {eye_scale:.3f} ({'from the source eyeballs' if fronts else 'from the eye spacing'})")

    # eye openings: boundary loops of the head nearest each eye bone
    nfh = int(np.sum(t.faces.max(1) < nh))
    loops = boundary_loops(nwv, tw[t.faces[:nfh]])
    loops = [l for l in loops if not np.isin(l, ring).any()]
    landmarks = []
    for side in EYES:
        cands = [(np.linalg.norm(t.verts[first[l]].mean(0) - t.pos(side)), l) for l in loops]
        dist, loop = min(cands, key=lambda c: c[0])
        centre = t.verts[first[loop]].mean(0)
        m = mats[t.bone(side)]
        r = m[:3, :3] / np.cbrt(abs(np.linalg.det(m[:3, :3])))
        goal = np.r_[s.pos(side) + eye_scale * r @ (centre - t.pos(side)), 1]
        landmarks.append((loop, goal[:3]))
        print(f"  {side} opening: {len(loop)} vertices, {dist * 1000:.0f} mm from the eye bone")

    # Only the main surface is wrapped. Small inner pieces (teeth, tongue, mouth) follow the
    # displacement of the surface around them.
    tlab = components(nwv, faces_w)
    tsize = np.bincount(tlab)
    main = tsize[tlab] >= 0.02 * nwv
    idx = np.nonzero(main)[0]
    local = -np.ones(nwv, int)
    local[idx] = np.arange(len(idx))
    mf = local[faces_w[main[faces_w[:, 0]]]]
    sub_fixed = {int(local[i]): p for i, p in fixed.items()}
    sub_marks = [(local[l], g) for l, g in landmarks]
    # Near the ring the source's own neck is often hidden (a collar, a hood) and always differs
    # from the ring's shape: there, vertices follow their neighbours instead of the surface, so
    # the neck blends smoothly from the fixed ring into the fitted face and chest.
    inv_t = np.linalg.inv(neck_frame(t))
    h_t = (t.verts[first] @ inv_t[:3, :3].T + inv_t[:3, 3])[:, 1]
    h_t -= np.mean((ring_ref @ inv_t[:3, :3].T + inv_t[:3, 3])[:, 1])
    ramp = np.clip(np.abs(h_t) / RING_FREE, 0, 1)
    fitted_w = x0.copy()
    fitted_w[idx] = wrapmod.wrap(x0[idx], mf, target, fixed=sub_fixed, landmarks=sub_marks,
                                 data_weight=(ramp * ramp * (3 - 2 * ramp))[idx],
                                 layered=~np.isin(np.arange(nwv), tw[:nh])[idx])
    inner = np.nonzero(~main)[0]
    if len(inner):
        d, nb = cKDTree(x0[idx]).query(x0[inner], k=12)
        wgt = 1 / np.maximum(d, 1e-4)
        disp = fitted_w[idx] - x0[idx]
        fitted_w[inner] = x0[inner] + np.einsum("nk,nkj->nj", wgt / wgt.sum(1, keepdims=True), disp[nb])
        print(f"  {len(inner)} vertices in small inner pieces follow the surface around them")
    fitted = fitted_w[tw]

    # pieces, normals (ring normals from the reference ring, so every head and body agree there)
    normals_w = wrapmod.vertex_normals(fitted_w, faces_w)
    ring_n = t.normals[first[ring]] @ to_s[:3, :3].T
    normals_w[ring] = ring_n / np.linalg.norm(ring_n, axis=1, keepdims=True)
    normals = normals_w[tw]

    # weights: reference weights by bone name onto the source skeleton
    remap = np.zeros(len(t.names), int)
    for i, name in enumerate(t.names):
        k = i
        while k >= 0 and s.bone(t.names[k]) is None:
            k = t.parents[k]
        remap[i] = s.bone(t.names[k]) if k >= 0 else s.bone("Hips")
    joints = remap[t.joints]

    def piece(lo, hi, flo, fhi):
        return Character(s.names, s.parents, s.rest, fitted[lo:hi], normals[lo:hi], t.uv[lo:hi],
                         t.faces[flo:fhi] - lo, np.zeros(fhi - flo, int), joints[lo:hi], t.weights[lo:hi], [])

    head = piece(0, nh, 0, nfh)
    body = piece(nh, len(t.verts), nfh, len(t.faces))

    # textures
    prov = provenance(args.source)
    src_mesh = trimesh.Trimesh(s.verts, s.faces[keep], process=False)
    src_parts = s.face_part[keep]
    pts, fidx = trimesh.sample.sample_surface(src_mesh, args.samples, seed=5)
    bary = trimesh.triangles.points_to_barycentric(src_mesh.triangles[fidx], pts)
    s_uv = np.einsum("nk,nkj->nj", bary, s.uv[s.faces[keep][fidx]])
    pnormals = src_mesh.face_normals[fidx]
    tree = cKDTree(pts)
    for label, c, folder in (("face", head, "faces"), ("skin", body, "skins")):
        colour, normal = bake(c, s, np.nonzero(keep)[0], src_parts, pts, pnormals, fidx, s_uv, tree, args.size,
                              layered=label == "skin")
        out = group / folder / f"{args.name}.png"
        out.parent.mkdir(parents=True, exist_ok=True)
        save_texture(out, colour)
        files = [f"{args.name}.png"]
        if normal is not None:
            save_texture(group / folder / f"{args.name}.normal.png", normal)
            files.append(f"{args.name}.normal.png")
        for f in files:
            write_provenance(group / folder, prov, f"baked from the source onto the {GROUP.name} group's {'head' if label == 'face' else 'body'} UV layout", f)
        print(f"  wrote {folder}/{', '.join(files)}")

    head_bones = s.subtree(s.bone("Neck"))
    write_glb(group / "heads" / args.name / "mesh.glb", head, bones=head_bones, name="head",
              extras={"eye_scale": round(eye_scale, 4)})
    write_glb(group / "bodies" / args.name / "mesh.glb", body, name="body")
    for folder in ("heads", "bodies"):
        write_provenance(group / folder / args.name, prov, "the group's reference mesh fitted to the source's shape and skeleton")
    print(f"  wrote heads/{args.name} and bodies/{args.name}")


def bake(c, s, kept_faces, src_parts, pts, pnormals, fidx, s_uv, tree, size, layered):
    """Colour (and tangent normal, if the source has normal maps) for piece c from the source."""
    bl = lambda uv: np.c_[uv[:, 0], 1 - uv[:, 1]]          # glTF -> bottom-left, as meshio expects
    tm = trimesh.Trimesh(c.verts, c.faces, process=False)
    tm.visual = trimesh.visual.TextureVisuals(uv=bl(c.uv))
    ys, xs, tf, tb = rasterize(tm, size)
    t_pts = np.einsum("nk,nkj->nj", tb, c.verts[c.faces[tf]])
    t_nrm = np.einsum("nk,nkj->nj", tb, c.normals[c.faces[tf]])
    t_nrm /= np.linalg.norm(t_nrm, axis=1, keepdims=True).clip(1e-12)
    pick = wrapmod.outermost if layered else wrapmod.nearest_facing
    _, near = pick(tree, pts, pnormals, t_pts, t_nrm, limit=0.05)
    _, nearest = tree.query(t_pts, workers=-1)
    near = np.where(near >= 0, near, nearest)
    # The exact point on the chosen source triangle, along the texel's normal (or the nearest
    # point in its plane when the triangle is edge-on): samples only pick the triangle, so the
    # texture is read continuously, not in patches around each sample.
    sface = kept_faces[fidx[near]]
    tri = s.verts[s.faces[sface]]
    fn = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    fn /= np.linalg.norm(fn, axis=1, keepdims=True).clip(1e-12)
    denom = np.sum(t_nrm * fn, 1)
    along = np.sum((tri[:, 0] - t_pts) * fn, 1)
    steep = np.abs(denom) > 0.3
    hit = np.where(steep[:, None], t_pts + t_nrm * (along / np.where(steep, denom, 1))[:, None],
                   t_pts + fn * along[:, None])
    bary = trimesh.triangles.points_to_barycentric(tri, hit).clip(0, None)
    bary /= bary.sum(1, keepdims=True).clip(1e-12)
    exact_uv = np.einsum("nk,nkj->nj", bary, s.uv[s.faces[sface]])
    filled = np.zeros((size, size), bool)
    filled[ys, xs] = True
    colour = np.zeros((size, size, 3), np.float32)
    part_of = src_parts[fidx[near]]
    for k, part in enumerate(s.parts):
        m = part_of == k
        if not m.any():
            continue
        if part.image is None:
            colour[ys[m], xs[m]] = 0.8
        else:
            colour[ys[m], xs[m]] = sample(load_texture(part.image)[..., :3], bl(exact_uv[m]))
    colour = fill(colour, filled)
    normal = None
    if any(p.normal_image for p in s.parts):
        src_tm = trimesh.Trimesh(s.verts, s.faces, process=False)
        src_tm.visual = trimesh.visual.TextureVisuals(uv=bl(s.uv))
        st, sb = face_tangents(src_tm)
        s_bary = bary
        sn = np.einsum("nk,nkj->nj", s_bary, s.normals[s.faces[sface]])
        sn, stt, sbb = orthonormal_frame(sn, st[sface], sb[sface])
        n_obj = np.zeros((len(near), 3))
        for k, part in enumerate(s.parts):
            m = part_of == k
            if not m.any():
                continue
            if part.normal_image is None:
                n_obj[m] = sn[m]
                continue
            n = sample(load_texture(part.normal_image)[..., :3], bl(exact_uv[m])) * 2 - 1
            n_obj[m] = n[:, :1] * stt[m] + n[:, 1:2] * sbb[m] + n[:, 2:3] * sn[m]
        t_vn = np.einsum("nk,nkj->nj", tb, c.normals[c.faces[tf]])
        tt, tbb = face_tangents(tm)
        tn, tt, tbb = orthonormal_frame(t_vn, tt[tf], tbb[tf])
        v = np.stack([np.sum(n_obj * tt, 1), np.sum(n_obj * tbb, 1), np.sum(n_obj * tn, 1)], 1)
        v /= np.linalg.norm(v, axis=1, keepdims=True).clip(1e-12)
        normal = np.zeros((size, size, 3), np.float32)
        normal[:] = [0.5, 0.5, 1.0]
        normal[ys, xs] = v * 0.5 + 0.5
        normal = fill(normal, filled)
    return colour, normal


def fill(img, filled):
    """Fill every empty texel from the nearest filled ones (push-pull over a pyramid), so no
    mip level mixes a background colour into the edges of UV islands."""
    img, filled = img.copy(), filled.copy()
    img, filled = dilate(img, filled, 4)
    if filled.all():
        return img
    h, w = filled.shape
    m = filled.astype(np.float32)[..., None]
    pad_h, pad_w = h + h % 2, w + w % 2
    acc = np.zeros((pad_h, pad_w, img.shape[2]), np.float32)
    cnt = np.zeros((pad_h, pad_w, 1), np.float32)
    acc[:h, :w], cnt[:h, :w] = img * m, m
    acc = acc.reshape(pad_h // 2, 2, pad_w // 2, 2, -1).sum((1, 3))
    cnt = cnt.reshape(pad_h // 2, 2, pad_w // 2, 2, 1).sum((1, 3))
    small = np.where(cnt > 0, acc / np.maximum(cnt, 1e-9), 0)
    small = fill(small, cnt[..., 0] > 0) if small.shape[0] > 1 else small
    up = np.repeat(np.repeat(small, 2, 0), 2, 1)[:h, :w]
    return np.where(filled[..., None], img, up)


# ---- provenance --------------------------------------------------------------------------------

def provenance(source):
    lic = Path(source).parent / "license.txt"
    if not lic.exists():
        raise SystemExit(f"no license.txt next to {source}")
    text = lic.read_text()
    field = lambda key: (re.search(rf"\*\s*{key}:\s*(.+)", text) or [None, ""])[1].strip()
    licence = re.sub(r"\s*\(.*\)$", "", field("license type"))
    if licence not in ("CC0-1.0", "CC-BY-4.0", "CC-BY-SA-4.0"):
        raise SystemExit(f"{source}: licence '{licence}' cannot go in a committed pack")
    credit = re.search(r"This work is based on (.+)", text)
    return {"source": field("source"), "title": field("title"),
            "author": re.sub(r"\s*\(.*\)$", "", field("author")),
            "author_url": (re.search(r"\((https?://[^)]+)\)", field("author")) or [None, None])[1],
            "licence": licence,
            "licence_url": (re.search(r"\((https?://[^)]+)\)", field("license type")) or [None, None])[1],
            "attribution": ("This work is based on " + credit[1].strip()) if credit else f"{field('title')} by {field('author')}",
            "fetched": datetime.date.today().isoformat()}


def write_provenance(folder, prov, changes, filename=None):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    entry = dict(prov, changes=changes)
    path = folder / "provenance.yaml"
    if filename:
        data = yaml.safe_load(path.read_text()) if path.exists() else {}
        data = data or {}
        data[filename] = entry
    else:
        data = entry
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=120))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("reference")
    r.add_argument("source")
    r.add_argument("--bonemap", required=True)
    r.add_argument("--eyes-from", required=True)
    r.add_argument("--eyes-bonemap", required=True)
    r.add_argument("--eye-name", default="brown")
    r.add_argument("--eye-scale", type=float, default=1.0, help="scale the eyeball, for eyes from another source")
    r.add_argument("--ring", type=float, default=0.5, help="ring position from Neck (0) to Head (1)")
    f = sub.add_parser("fit")
    f.add_argument("source")
    f.add_argument("--bonemap", required=True)
    f.add_argument("--name", required=True)
    f.add_argument("--reference-name", default="eric", help="NAME the reference source was fitted under")
    f.add_argument("--size", type=int, default=TEX)
    f.add_argument("--samples", type=int, default=2_000_000)
    for p in (r, f):
        p.add_argument("--group", default=str(GROUP))
    args = ap.parse_args(argv)
    {"reference": cmd_reference, "fit": cmd_fit}[args.cmd](args)


if __name__ == "__main__":
    main()
