"""A bare skull as a head, for every group: cut from a downloaded skeleton, rigid.

  ./run skull_head downloaded/for-face/rusthowl__the_bonebound_renegade.glb --name skull --title "RUSTHOWL // The Bonebound Renegade" \
      --author Atahan3D --licence CC-BY-4.0 --url https://sketchfab.com/3d-models/rusthowl-the-bonebound-renegade-933907e14aae417bab6a01ae3e14d54f [GROUP...]

Writes <group>/heads/<name>/mesh.glb, <group>/faces/<name>.png and provenance.yaml for each GROUP
(default: the six medium humanoid groups of packs/core).

What is taken (REGION, in the source's metres, Y up, facing +Z): the skull above its base, the jaw in
front of the spine, and the neck's vertebrae, a column round the spine; not the jacket's collar round
them. Loose scraps are dropped.

How it is put on a group: scaled so it is as high, crown to chin, as the group's own head (heads/young_human
or young_man), and moved so its eye sockets are where that head's eyes are. Under it, the bottom of the
group's head is kept: its neck below CAP_AT above the seam, which meets the body at the neck seam and
follows the body's sliders as every head's neck does, closed by a flat cap that the vertebrae come out of.
The skull itself has no sliders and no expressions: its jaw does not move.

The skull and jaw are on Head, the vertebrae go over from Neck to Head going up; the neck as it was.
"""

import argparse
import datetime
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

sys.path.insert(0, str(Path(__file__).parent))
import human_group as hg  # noqa: E402
from character import Character, load_cooked, load_morphs, write_glb  # noqa: E402

Image.MAX_IMAGE_PIXELS = None
GROUPS = [f"packs/core/groups/{s}_medium_humanoid_{z}" for s in ("female", "male") for z in "sml"]
REGION = dict(skull_base=0.80,                     # the skull's base: everything above, within SKULL_X
              skull_x=0.11, skull_back=-0.16,
              jaw_low=0.69, jaw_back=-0.012, jaw_x=0.075,   # the jaw: below the base, in front of the spine
              spine=(0.0, -0.04), spine_r=0.032)    # the vertebrae: a column round the spine (x, z), below the base
SKULL = dict(crown=0.948, chin=0.695, eyes=(0.835, 0.065))   # the source's crown and chin height, eye sockets' (y, z)
SCRAP = 500                                         # faces: smaller loose pieces are dropped
CAP_AT = 0.015                                      # metres above the seam (front) where the kept neck ends
TEXTURE = 2048                                      # pixels, at most, across the skull's texture
STUMP = (58, 30, 26)                                # the cap's colour: dark, dried flesh
MATERIAL = {"name": "head", "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0.0,
                                                     "roughnessFactor": 0.8}}


def taken(src):
    """The faces of SRC that make the skull, jaw and neck (REGION), without scraps."""
    v = src.verts
    x, y, z = v[:, 0], v[:, 1], v[:, 2]
    r = REGION
    skull = (y > r["skull_base"]) & (np.abs(x) < r["skull_x"]) & (z > r["skull_back"])
    jaw = (y > r["jaw_low"]) & (z > r["jaw_back"]) & (np.abs(x) < r["jaw_x"])
    spine = ((x - r["spine"][0]) ** 2 + (z - r["spine"][1]) ** 2) < r["spine_r"] ** 2
    keep = (skull | jaw | spine)[src.faces].all(1)
    # loose pieces: weld by position, then keep the big ones
    key = np.round(v / 1e-5).astype(np.int64)
    _, weld = np.unique(key, axis=0, return_inverse=True)
    weld = weld.ravel()
    f = weld[src.faces[keep]]
    n = weld.max() + 1
    g = coo_matrix((np.ones(3 * len(f)), (np.r_[f[:, 0], f[:, 1], f[:, 2]], np.r_[f[:, 1], f[:, 2], f[:, 0]])), shape=(n, n))
    _, lab = connected_components(g, directed=False)
    fl = lab[f[:, 0]]
    ids, counts = np.unique(fl, return_counts=True)
    big = np.isin(fl, ids[counts >= SCRAP])
    out = np.zeros(len(src.faces), bool)
    out[np.flatnonzero(keep)[big]] = True
    return out


def crop_texture(image, uv, size):
    """The part of IMAGE that UV (glTF, v down from the top) uses, at most SIZE across, with a strip
    below it for the cap's colour. Returns (picture, uv in it, uv of the strip)."""
    img = Image.open(image).convert("RGB")
    w, h = img.size
    lo, hi = uv.min(0), uv.max(0)
    box = (int(np.floor(lo[0] * w)), int(np.floor(lo[1] * h)), int(np.ceil(hi[0] * w)), int(np.ceil(hi[1] * h)))
    part = img.crop(box)
    k = min(1.0, size / max(part.size))
    part = part.resize((max(1, int(part.width * k)), max(1, int(part.height * k))), Image.LANCZOS)
    strip = max(8, part.height // 32)
    out = Image.new("RGB", (part.width, part.height + strip), STUMP)
    out.paste(part, (0, 0))
    span = np.array([(box[2] - box[0]) / w, (box[3] - box[1]) / h])
    new = (uv - [box[0] / w, box[1] / h]) / span
    new[:, 1] *= part.height / out.height
    cap_uv = np.array([0.5, (part.height + strip / 2) / out.height])
    return out, new, cap_uv


def head_measures(head):
    """The group's own head: its crown's and chin's height, and its eyes' (y, z)."""
    v = head.verts
    front = v[:, 2] > v[:, 2].max() - 0.05
    mid = np.abs(v[:, 0]) < 0.02
    chin = v[front & mid, 1].min()
    eyes = np.mean([head.pos(n) for n in ("LeftEye", "RightEye")], 0)
    return v[:, 1].max(), chin, eyes


def build(group, src, keep, picture, uv, cap_uv, name, prov, log=print):
    group = Path(group)
    own = "young_man" if "male_" in group.name and "female" not in group.name else "young_human"
    head_path = group / "heads" / own / "mesh.glb"
    head = load_cooked(head_path)
    morphs = load_morphs(head_path)
    crown, chin, eyes = head_measures(head)
    s = (crown - chin) / (SKULL["crown"] - SKULL["chin"])
    used, inv = np.unique(src.faces[keep].ravel(), return_inverse=True)
    sv = src.verts[used]
    sn = src.normals[used]
    faces = inv.reshape(-1, 3)
    # scaled about the eye sockets, which go where the head's eyes are
    origin = np.array([0.0, SKULL["eyes"][0], SKULL["eyes"][1]])
    to = np.array([0.0, eyes[1], eyes[2]])
    place = lambda p: (p - origin) * s + to                             # noqa: E731
    sv = place(sv)
    log(f"{group.name}: scaled {s:.3f}, crown {crown:.3f} m, chin {chin:.3f} m")

    # the head's own neck below CAP_AT above the seam's front, and a cap over it
    neck_b, head_b = head.bone("Neck"), head.bone("Head")
    seam_front = head.verts[:, 1].min()
    low = head.verts[:, 1] < seam_front + 0.045 + CAP_AT                   # the seam rises 4.5 cm to the sides
    dense = np.zeros((len(head.verts), len(head.names)))
    for q in range(4):
        np.add.at(dense, (np.arange(len(head.verts)), head.joints[:, q]), head.weights[:, q])
    on_neck = dense[:, neck_b] > 0.5
    stub_f = (on_neck & low)[head.faces].all(1)
    hu, hinv = np.unique(head.faces[stub_f].ravel(), return_inverse=True)
    stub_v, stub_faces = head.verts[hu], hinv.reshape(-1, 3)
    # its top edge: the edges used once, above the seam
    e = np.sort(np.r_[stub_faces[:, [0, 1]], stub_faces[:, [1, 2]], stub_faces[:, [2, 0]]], 1)
    uniq, cnt = np.unique(e, axis=0, return_counts=True)
    edge = uniq[cnt == 1]
    top = edge[(stub_v[edge].mean(1)[:, 1] > seam_front + 0.01)]
    centre = stub_v[np.unique(top)].mean(0)
    cap_faces = np.c_[top, np.full(len(top), len(stub_v))]
    # wound to face up
    tri = np.r_[stub_v, centre[None]][cap_faces]
    up = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])[:, 1] < 0
    cap_faces[up] = cap_faces[up][:, [0, 2, 1]]
    log(f"  the neck kept: {len(stub_v)} vertices, closed by a cap of {len(cap_faces)} triangles")

    # all of it as one mesh
    n_s, n_st = len(sv), len(stub_v) + 1
    verts = np.r_[sv, stub_v, centre[None]]
    normals = np.r_[sn, head.normals[hu], [[0, 1.0, 0]]]
    uvs = np.r_[uv[used], np.tile(cap_uv, (n_st, 1))]
    all_faces = np.r_[faces, stub_faces + n_s, cap_faces + n_s]
    joints = np.zeros((len(verts), 4), int)
    weights = np.zeros((len(verts), 4))
    # the skull and jaw on Head; the vertebrae from Neck at the cap to Head at the skull's base
    base_y = place(np.array([[0, REGION["skull_base"], 0]]))[0, 1]
    up_neck = np.clip((sv[:, 1] - centre[1]) / max(base_y - centre[1], 1e-3), 0, 1)
    joints[:n_s, 0], joints[:n_s, 1] = head_b, neck_b
    weights[:n_s, 0], weights[:n_s, 1] = up_neck, 1 - up_neck
    joints[n_s:n_s + len(stub_v)] = head.joints[hu]
    weights[n_s:n_s + len(stub_v)] = head.weights[hu]
    joints[-1, 0], weights[-1, 0] = neck_b, 1.0
    face_part = np.zeros(len(all_faces), int)
    c = Character(list(head.names), np.array(head.parents), np.array(head.rest), verts, normals, uvs, all_faces,
                  face_part, joints, weights, [src.parts[0]])

    # shape keys: the neck's own, so it follows the body's sliders; the cap with the mean of its rim's
    out_morphs = []
    for mname, d, dn in morphs:
        sd = d[hu]
        if np.abs(sd).max() < 1e-6:
            continue
        full = np.zeros((len(verts), 3))
        full[n_s:n_s + len(stub_v)] = sd
        full[-1] = sd[np.unique(top)].mean(0)
        out_morphs.append((mname, full, None))
    log(f"  {len(all_faces)} triangles; {len(out_morphs)} slider keys on the neck")

    folder = group / "heads" / name
    folder.mkdir(parents=True, exist_ok=True)
    write_glb(folder / "mesh.glb", c, bones=[head.bone(n) for n in head.names], material=MATERIAL, name="head",
              morphs=out_morphs)
    (group / "faces").mkdir(exist_ok=True)
    picture.save(group / "faces" / f"{name}.png")
    hg.write_provenance(folder, prov, "the skull, jaw and neck's vertebrae cut from the whole figure (tools/importers/skull_head.py); "
                        f"scaled to the height of heads/{own} and put where its eyes are; under it, heads/{own}'s own neck "
                        "up to the seam, closed by a cap; texture cropped to the skull")
    return folder


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source")
    ap.add_argument("groups", nargs="*", default=GROUPS)
    ap.add_argument("--name", default="skull")
    ap.add_argument("--title", default="")
    ap.add_argument("--author", required=True)
    ap.add_argument("--licence", required=True)
    ap.add_argument("--url", required=True)
    args = ap.parse_args(argv)
    src = hg.load_unrigged(args.source)
    keep = taken(src)
    print(f"{args.source}: {len(src.faces)} triangles, {keep.sum()} taken")
    used = np.unique(src.faces[keep].ravel())
    picture, uv_new, cap_uv = crop_texture(src.parts[0].image, src.uv[used], TEXTURE)
    uv = np.zeros_like(src.uv)
    uv[used] = uv_new
    print(f"  texture {picture.size[0]}x{picture.size[1]}")
    prov = {"title": args.title or Path(args.source).stem, "source": args.url, "author": args.author,
            "licence": args.licence, "fetched": datetime.date.today().isoformat()}
    for g in args.groups:
        build(g, src, keep, picture, uv, cap_uv, args.name, prov)


if __name__ == "__main__":
    main()
