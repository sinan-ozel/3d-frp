"""Self-test for the importers, on synthetic data with known answers. No network.

  ./run importers_selftest

uv_transfer: an ellipsoid with one UV layout is scaled, moved and rotated, its textures re-baked
onto the same ellipsoid with a different UV layout, and compared with the analytic answer.
eye_remap: a synthetic iris is detected and moved to a new layout.
sketchfab: the licence and denylist rules, on made-up metadata.
packcheck: group names across made-up packs.
textures: two textured parts and an embedded image merged onto one texture.
wrap: a piece of the template with nothing to match stays where it is.
mpfb: the face shapes' data, and an export that cannot be used is refused.
"""

import sys
import tempfile
from pathlib import Path

import numpy as np
import trimesh
import yaml
from PIL import Image

import eye_remap
import packcheck
import sketchfab
import uv_transfer
from meshio import load_texture, save_texture

RADII = np.array([0.5, 1.0, 0.3])
failures = []


def expect(name, value, limit):
    ok = value <= limit
    print(f"  {'ok  ' if ok else 'FAIL'} {name}: {value:.4f} (limit {limit})")
    if not ok:
        failures.append(name)


def ellipsoid(lon0=0.0, rings=48, segments=96):
    """Lat-long ellipsoid; u = (longitude - lon0) / 2pi, v = latitude from 0 (south) to 1."""
    lat = np.linspace(-np.pi / 2, np.pi / 2, rings + 1)
    lon = lon0 + np.linspace(0, 2 * np.pi, segments + 1)
    la, lo = np.meshgrid(lat, lon, indexing="ij")
    d = np.stack([np.cos(la) * np.sin(lo), np.sin(la), np.cos(la) * np.cos(lo)], -1).reshape(-1, 3)
    uv = np.stack([((lo - lon0) / (2 * np.pi)).ravel(), ((la + np.pi / 2) / np.pi).ravel()], -1)
    w = segments + 1
    faces = [(r * w + s, r * w + s + 1, (r + 1) * w + s + 1) for r in range(rings) for s in range(segments)]
    faces += [(r * w + s, (r + 1) * w + s + 1, (r + 1) * w + s) for r in range(rings) for s in range(segments)]
    return d * RADII, uv, np.array(faces)


def directions(size, lon0):
    """Unit-sphere direction and true surface normal for every texel of a lat-long texture."""
    ys, xs = np.mgrid[0:size, 0:size]
    u, v = (xs + 0.5) / size, 1 - (ys + 0.5) / size
    la, lo = v * np.pi - np.pi / 2, u * 2 * np.pi + lon0
    d = np.stack([np.cos(la) * np.sin(lo), np.sin(la), np.cos(la) * np.cos(lo)], -1)
    n = d / RADII
    return d, n / np.linalg.norm(n, axis=-1, keepdims=True)


def write_glb(path, verts, uv, faces):
    m = trimesh.Trimesh(verts, faces, process=False)
    m.visual = trimesh.visual.TextureVisuals(uv=uv, image=Image.new("RGB", (4, 4), (128, 128, 128)))
    m.export(path)


def test_uv_transfer(tmp):
    print("uv_transfer")
    size, lon_src, lon_tgt = 256, 0.0, 1.3
    sv, suv, sf = ellipsoid(lon_src)
    tv, tuv, tf = ellipsoid(lon_tgt, rings=40, segments=80)
    rot = uv_transfer.rotation("y:90")
    write_glb(tmp / "src.glb", (sv * 2.5) @ rot.T + [3, 1, -2], suv, sf)    # bigger, moved, turned
    write_glb(tmp / "tgt.glb", tv, tuv, tf)

    d, n = directions(size, lon_src)
    save_texture(tmp / "color.png", (d + 1) / 2)
    save_texture(tmp / "flat.png", np.broadcast_to([0.5, 0.5, 1.0], d.shape).copy())
    save_texture(tmp / "msn.png", ((n @ rot.T) + 1) / 2)                        # model space of the turned mesh
    uv_transfer.main([str(tmp / "src.glb"), str(tmp / "tgt.glb"), "--source-rotate", "y:-90",
                      "--color", str(tmp / "color.png"), str(tmp / "out_color.png"),
                      "--normal", str(tmp / "flat.png"), str(tmp / "out_flat.png"),
                      "--normal-model", str(tmp / "msn.png"), str(tmp / "out_msn.png"),
                      "--size", str(size), "--samples", "400000"])

    dt, _ = directions(size, lon_tgt)
    body = np.abs(dt[..., 1]) < 0.9                     # ignore the poles, where lat-long degenerates
    got = load_texture(tmp / "out_color.png")
    expect("colour error (mean, 0..1)", np.abs(got - (dt + 1) / 2)[body].mean(), 0.02)
    flat = np.array([0.5, 0.5, 1.0])
    expect("tangent normal -> flat (mean)", np.abs(load_texture(tmp / "out_flat.png") - flat)[body].mean(), 0.02)
    expect("model normal -> flat (mean)", np.abs(load_texture(tmp / "out_msn.png") - flat)[body].mean(), 0.03)


def test_eye_remap(tmp):
    print("eye_remap")
    size = 256
    ys, xs = np.mgrid[0:size, 0:size]
    r = np.hypot((xs + 0.5) / size - 0.47, (ys + 0.5) / size - 0.52)
    img = np.ones((size, size, 3)) * [0.92, 0.90, 0.86]
    img[r < 0.18] = [0.25, 0.40, 0.55]
    img[r < 0.06] = [0.02, 0.02, 0.02]
    save_texture(tmp / "eye.png", img)
    cx, cy, rad = eye_remap.detect_iris(load_texture(tmp / "eye.png"), centre=(0.47, 0.52))
    expect("detected iris radius error", abs(rad - 0.18), 0.01)
    eye_remap.main([str(tmp / "eye.png"), str(tmp / "out_eye.png"), "--source", "0.47,0.52,0.18",
                    "--target", "0.5,0.5,0.3", "--size", "256"])
    _, _, rad2 = eye_remap.detect_iris(load_texture(tmp / "out_eye.png"))
    expect("remapped iris radius error", abs(rad2 - 0.3), 0.01)


def test_sketchfab():
    print("sketchfab rules")
    deny = yaml.safe_load((Path(sketchfab.__file__).parent / "denylist.yaml").read_text())

    def meta(uid="0" * 32, slug="by", user="someone", name="Rigged human", desc="", tags=()):
        return {"uid": uid, "name": name, "description": desc, "tags": [{"name": t} for t in tags],
                "license": {"slug": slug, "label": slug}, "user": {"username": user}}

    cases = [
        ("CC-BY original", meta(), True),
        ("CC0", meta(slug="cc0"), True),
        ("non-commercial", meta(slug="by-nc"), False),
        ("no derivatives", meta(slug="by-nd"), False),
        ("denylisted model", meta(uid="623e3f52b7da4116a4576f38479eaaaf"), False),
        ("denylisted user", meta(user="jungle_jim"), False),
        ("Character Creator in description", meta(desc="Made with Character Creator 4"), False),
        ("DAZ3D in description", meta(desc="Made with FaceGen, DAZ3D & CC4"), False),
        ("MetaHuman tag", meta(tags=["metahuman"]), False),
        ("unrelated word containing 'daz'", meta(desc="Dazzling outfit"), True),
    ]
    for label, m, want in cases:
        ok, reasons, _ = sketchfab.check(m, deny, accept_warning=False)
        good = ok == want
        print(f"  {'ok  ' if good else 'FAIL'} {label}: {'accepted' if ok else 'refused'}"
              + ("" if ok else f" ({reasons[0]})"))
        if not good:
            failures.append(label)


def test_bone_names():
    print("bone names")
    from character import load_bonemap, standard_names
    cases = [
        ("mixamo", "mixamorig:LeftArm_09", "LeftUpperArm"),
        ("mixamo", "mixamorig_Spine1_03", "Chest"),
        ("mixamo", "mixamorig_Head_06_2", "Head_aux2"),          # helper added by Sketchfab
        ("mixamo", "mixamorig_LeftHandIndex4_022", "LeftHandIndex4"),
        ("mixamo", "_rootJoint", "Root"),
        ("renderpeople", "spine_01_03", "Spine"),
        ("renderpeople", "thumb_01_l_027", "LeftThumbMetacarpal"),
        ("renderpeople", "middle_02_l_00", "LeftMiddleIntermediate"),
        ("renderpeople", "lowerarm_twist_l_046", "lowerarm_twist_l"),
        ("renderpeople", "head_end_08", "HeadTop"),
        ("charactercreator", "CC_Base_Hip_03", "Hips"),
        ("charactercreator", "CC_Base_R_Upperarm_08", "RightUpperArm"),
        ("charactercreator", "CC_Base_R_UpperarmTwist01_09", "R_UpperarmTwist01"),
        ("charactercreator", "CC_Base_L_Pinky3", "LeftLittleDistal"),       # straight from CC, no suffix
        ("charactercreator", "CC_Base_NeckTwist01_45", "Neck"),
    ]
    for bonemap, raw, want in cases:
        got = standard_names([raw], load_bonemap(bonemap))[0]
        good = got == want
        print(f"  {'ok  ' if good else 'FAIL'} {bonemap}: {raw} -> {got}" + ("" if good else f" (want {want})"))
        if not good:
            failures.append(raw)


def test_packcheck(tmp):
    print("packcheck")

    def make(*paths, yaml_text=None, pack=None):
        for p in paths:
            f = tmp / p
            f.parent.mkdir(parents=True, exist_ok=True)
            f.touch()
        if yaml_text is not None:
            (tmp / "packs" / pack / "pack.yaml").write_text(yaml_text)

    def case(label, want):
        errors = packcheck.check(tmp)
        good = len(errors) == want
        print(f"  {'ok  ' if good else 'FAIL'} {label}: {len(errors)} error(s), want {want}")
        for e in errors:
            print("       " + e)
        if not good:
            failures.append("packcheck " + label)

    make("packs/core/groups/woman/reference/neck/contract.yaml",
         "packs/core/groups/woman/bodies/carla/mesh.glb",
         "packs/core/groups/woman/skins/carla.png", "packs/core/groups/woman/skins/provenance.yaml")
    case("one pack", 0)
    make("packs/extra/groups/woman/bodies/other/mesh.glb", "packs/extra/groups/woman/skins/provenance.yaml")
    case("extends with new parts", 0)
    make("packs/extra/groups/woman/skins/carla.normal.png")
    case("extends with a part core has", 1)
    make(yaml_text="replaces:\n  core/groups/woman/skins/carla: extra/groups/woman/skins/carla\n", pack="extra")
    case("the same part, replaced in pack.yaml", 0)
    make("packs/extra/groups/elf/bodies/a/mesh.glb")
    case("extends a group nobody defines", 1)
    make("packs/extra/groups/elf/skeleton/mesh.glb", "packs/testbed2/groups/woman/skeleton/mesh.glb")
    case("two packs define woman", 1)


def check(name, good, detail=""):
    print(f"  {'ok  ' if good else 'FAIL'} {name}" + ("" if good else f": {detail}"))
    if not good:
        failures.append(name)


def test_textures(tmp):
    print("textures")
    import textures
    from character import Character, Part
    from gltfio import Gltf
    write_glb(tmp / "embedded.glb", np.eye(3), np.eye(3)[:, :2], np.array([[0, 1, 2]]))
    im = Image.open(Gltf(tmp / "embedded.glb").image_path(0)).convert("RGB")
    check("embedded image unpacked", im.size == (4, 4) and im.getpixel((0, 0)) == (128, 128, 128), im)

    # a skin quad, left half red and right half green, and a hair quad, blue with a see-through top
    skin, hair = np.zeros((600, 800, 3), np.uint8), np.zeros((512, 512, 4), np.uint8)
    skin[:, :400], skin[:, 400:], hair[..., 2] = (255, 0, 0), (0, 255, 0), 255
    hair[256:, :, 3] = 255
    Image.fromarray(skin).save(tmp / "skin.png")
    Image.fromarray(hair).save(tmp / "hair.png")
    quad = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0]], float)
    uv = np.array([[0, 1], [1, 1], [1, 0], [0, 0]], float)
    n = 8
    c = Character(["Root"], np.array([-1]), np.eye(4)[None], np.concatenate([quad, quad + [0, 0, 1]]), np.tile([0., 0, 1], (n, 1)),
                  np.concatenate([uv * 0.5 + 0.25, uv]), np.array([[0, 1, 2], [0, 2, 3], [4, 5, 6], [4, 6, 7]]), np.array([0, 0, 1, 1]),
                  np.zeros((n, 4), int), np.tile([1., 0, 0, 0], (n, 1)),
                  [Part("skin", tmp / "skin.png"), Part("hair", tmp / "hair.png", role="hair", alpha=True)])
    out = textures.merge(c)
    used = [out.parts[i] for i in out.face_part]
    check("one texture", len({p.image for p in used}) == 1, {p.image for p in used})
    check("roles kept", [p.role for p in used] == ["", "", "hair", "hair"], [p.role for p in used])
    sheet = np.asarray(Image.open(used[0].image).convert("RGBA"))
    def colour(quad_at, x, y):                                  # x, y in the quad, from its lower left
        a, b, _, d = out.uv[quad_at:quad_at + 4]
        u, v = a + x * (b - a) + y * (d - a)
        return tuple(int(k) for k in sheet[int(v * sheet.shape[0]), int(u * sheet.shape[1])])
    got = [colour(0, 0.1, 0.5), colour(0, 0.9, 0.5), colour(4, 0.5, 0.2), colour(4, 0.5, 0.8)[3]]
    check("colours in place", got == [(255, 0, 0, 255), (0, 255, 0, 255), (0, 0, 255, 255), 0], got)
    check("flat grey is no normal map", not textures.is_normal_map(tmp / "skin.png"))


def test_wrap():
    print("wrap")
    import wrap
    ball = trimesh.creation.icosphere(subdivisions=3, radius=1.0)
    far = trimesh.creation.icosphere(subdivisions=1, radius=0.1)
    far.apply_translation([5, 0, 0])
    verts, faces = np.concatenate([ball.vertices, far.vertices]), np.concatenate([ball.faces, far.faces + len(ball.vertices)])
    target = trimesh.creation.icosphere(subdivisions=4, radius=1.05)
    x = wrap.wrap(verts, faces, target, stiffness=(5, 1), steps=2, samples=20_000, max_dist=(0.2, 0.1), log=lambda *_: None)
    k = len(ball.vertices)
    expect("surface reached", np.abs(np.linalg.norm(x[:k], axis=1) - 1.05).max(), 0.01)
    expect("unmatched piece stays", np.abs(x[k:] - verts[k:]).max(), 1e-3)


def test_mpfb(tmp):
    print("mpfb")
    import mpfb
    units = np.load(mpfb.FACEUNITS)
    check("51 face shapes", len(units["names"]) == 51 and {"jawOpen", "eyeBlinkLeft"} <= set(units["names"].tolist()), len(units["names"]))
    write_glb(tmp / "norig.glb", np.eye(3), np.eye(3)[:, :2], np.array([[0, 1, 2]]))
    for label, path, want in (("missing file", tmp / "none.glb", "no such file"), ("no rig", tmp / "norig.glb", "no rig")):
        try:
            mpfb.check_export(path)
            said = "accepted"
        except SystemExit as e:
            said = str(e)
        check(label + " refused", want in said, said)

    import mhclo                                               # MPFB's "Default" rig is changed to the Mixamo one
    from character import Character, Part
    import mpfb_rig
    mesh = np.load(mhclo.BASEMESH)
    verts, pairs = mesh["verts"].astype(float), mesh["pairs"].astype(int)
    at = {v: i for i, v in enumerate(pairs[:, 0])}
    faces = np.array([[at[v] for v in f] for f in mesh["faces"].tolist()])
    n = len(pairs)
    c = Character(["head", "jaw", "eye.L", "eye.R"], np.array([-1, 0, 0, 0]), np.stack([np.eye(4)] * 4), verts[pairs[:, 0]],
                  np.tile([0., 0, 1], (n, 1)), mesh["uv"].astype(float), faces, np.zeros(len(faces), int),
                  np.zeros((n, 4), int), np.tile([1., 0, 0, 0], (n, 1)), [Part("body")])
    c = mpfb_rig.rerig(c)
    held = np.flatnonzero(np.abs(c.verts[:, 0]) > 0.05)                            # the mark on the ground is in the middle
    toe = held[c.verts[held][:, 1].argmin()]
    check("the Default rig is changed to Mixamo's", c.pos("Head")[1] > c.pos("Hips")[1] > c.pos("LeftFoot")[1] and c.pos("LeftFoot")[0] > 0
          and c.names[c.joints[toe, 0]][-4:] in ("Foot", "Toes") and np.allclose(c.weights.sum(1), 1), c.names[c.joints[toe, 0]])
    try:
        mpfb_rig.check({"pelvis", "spine_01"}, "game.glb")
        said = "accepted"
    except SystemExit as e:
        said = str(e)
    check("another rig is refused", "neither" in said, said)

    made, group = tmp / "made", tmp / "group"                  # --only skin
    uv, tri = np.eye(3)[:, :2], np.array([[0, 1, 2]])
    for folder in (made / "bodies/dark", group / "bodies/lyra", group / "bodies/other", made / "skins", group / "skins"):
        folder.mkdir(parents=True)
    write_glb(made / "bodies/dark/mesh.glb", np.eye(3), uv, tri)
    write_glb(group / "bodies/lyra/mesh.glb", np.eye(3), uv, tri)
    write_glb(group / "bodies/other/mesh.glb", np.eye(3), uv * 0.5, tri)
    (made / "skins/dark.png").write_bytes(b"new")
    (made / "skins/provenance.yaml").write_text("dark.png: {licence: CC0-1.0, changes: cropped}\n")
    (group / "skins/provenance.yaml").write_text("lyra.png: {licence: CC0-1.0, changes: cropped}\n")
    fits = mpfb.add_skin(made, group, "dark")
    recorded = (group / "skins/provenance.yaml").read_text()
    check("a skin is added for the body with its layout", fits == ["lyra"] and (group / "skins/dark.png").read_bytes() == b"new"
          and "lyra.png" in recorded and "dark.png" in recorded, (fits, recorded))
    (group / "skins/dark.png").unlink()
    write_glb(group / "bodies/lyra/mesh.glb", np.eye(3), uv * 0.9, tri)
    try:
        mpfb.add_skin(made, group, "dark")
        said = "accepted"
    except SystemExit as e:
        said = str(e)
    check("a skin that fits no body is refused", "fits none" in said and not (group / "skins/dark.png").exists(), said)


def test_neck_cut():
    print("human_group")
    import human_group as hg
    from character import Character, Part
    verts = np.array([[0, 0, 0], [1, 0, 0], [0, 4, 0]], float)
    c = Character(["Chest", "Neck"], np.array([-1, 0]), np.stack([np.eye(4)] * 2), verts, np.tile([0., 0, 1], (3, 1)), verts[:, :2],
                  np.array([[0, 1, 2]]), np.array([0]), np.array([[0, 1, 0, 0], [0, 1, 0, 0], [1, 0, 0, 0]]),
                  np.array([[1, 0, 0, 0], [1, 0, 0, 0], [0.8, 0.2, 0, 0]], float), [Part("skin")])
    out, _, _ = hg.cut(c, verts.copy(), 1.0)                      # a quarter of the way up, to a point 0.8 on Neck
    neck = (out.weights * (out.joints == 1)).sum(1)[3:]
    check("the cut edge keeps the weights around it", len(neck) == 2 and np.allclose(neck, 0.2), neck)


def test_paint_skin():
    print("paint_skin")
    import paint_skin
    from PIL import Image
    from character import Character, Part
    n = 41                                                    # a flat metre of skin, with half a metre of cloth 1 cm over it
    y, x = np.divmod(np.arange(n * n), n)
    at = np.c_[x, y] / (n - 1)
    q = np.array([[a, a + 1, a + n + 1, a, a + n + 1, a + n] for a in range(n * n) if a % n < n - 1 and a // n < n - 1]).reshape(-1, 3)
    flat = lambda side, z: Character(["Hips"], np.array([-1]), np.eye(4)[None], np.c_[(at - 0.5) * side, np.full(len(at), z)],
                                     np.tile([0., 0, 1], (n * n, 1)), np.c_[at[:, 0], 1 - at[:, 1]], q, np.zeros(len(q), int),
                                     np.zeros((n * n, 4), int), np.tile([1., 0, 0, 0], (n * n, 1)), [Part("a")])
    out = np.asarray(paint_skin.paint(Image.new("RGB", (256, 256), (200, 100, 50)), flat(1.0, 0), flat(0.5, 0.01), "#404040")).astype(int)
    cloth = np.abs(out - [64, 64, 64]).max(2) < 30
    check("cloth is painted where it covers", abs(cloth.mean() - 0.25) < 0.02 and cloth[128, 128], cloth.mean())
    check("bare skin keeps its picture", (out[8:40, 8:40] == [200, 100, 50]).all())


def test_mhclo(tmp):
    print("mhclo")
    import mhclo
    from character import Character, Part
    # a garment of one triangle: a point on the mesh, one between three, one lifted off it
    (tmp / "top.obj").write_text("v 0 0 0\nv 0 0 0\nv 0 0 0\nvt 0 0\nvt 1 0\nvt 0 0.25\nf 1/1 2/2 3/3\n")
    (tmp / "Top.PNG").touch()
    (tmp / "top.mhmat").write_text("diffuseTexture some/where/top.png\nbumpTexture missing.png\n")
    (tmp / "top.mhclo").write_text("# author Someone\n# license CC0\nbasemesh hm08\nobj_file top.obj\nmaterial top.mhmat\n"
                                   "x_scale 0 1 10.0\ny_scale 0 2 10.0\nz_scale 0 3 10.0\nverts 0\n1\n"
                                   "0 1 2 0.5 0.25 0.25 0 0 0\n0 1 2 1 0 0 0 0 1.0\ndelete_verts\n0 2 - 3\n")
    read = mhclo.read(tmp / "top.mhclo")
    (tmp / "sole_0.obj").touch()
    check("a file the site renamed is found", mhclo.find_file(tmp, "Sole.obj") == tmp / "sole_0.obj" and mhclo.find_file(tmp, "soles.obj") is None)
    check("an .mhclo is read", read["about"] == {"author": "Someone", "licence": "CC0"} and read["hides"] == [0, 2, 3], (read["about"], read["hides"]))
    points = np.array([[0, 0, 0], [2, 0, 0], [0, 1, 0], [0, 0, 1]], float)          # twice as wide as the garment was made for
    check("its points hang on the mesh, offsets grow with it",
          np.allclose(mhclo.hang(read, points), [[2, 0, 0], [0.5, 0.25, 0], [0, 0, 0.1]]), mhclo.hang(read, points))
    group = tmp / "bodies/lyra"
    f = Character(["Hips", "Head"], np.array([-1, 0]), np.stack([np.eye(4)] * 2), points, np.tile([0., 0, 1], (4, 1)), points[:, :2],
                  np.array([[0, 1, 2], [0, 2, 3]]), np.zeros(2, int), np.tile([0, 1, 0, 0], (4, 1)),
                  np.array([[1, 0, 0, 0], [0, 1, 0, 0], [1, 0, 0, 0], [1, 0, 0, 0]], float), [Part("makehuman")])
    mhclo.save_form(group, f)
    c, _, _ = mhclo.dress(tmp / "top.mhclo", group)
    head = (c.weights * (c.joints == 1)).sum(1)
    i = np.argsort(c.verts[:, 0])
    check("it takes the weights of what it hangs on, and its texture whatever the letter case",
          np.allclose(head[i], [0, 0.25, 1]) and c.parts[0].image.name == "Top.PNG", (head[i], c.parts[0].image))

    # the base mesh is found again in an export that renumbers its points
    mesh = np.load(mhclo.BASEMESH)
    rng = np.random.default_rng(0)
    shuffled = rng.permutation(len(mesh["pairs"]))
    person = mesh["verts"] * [1.1, 1.05, 0.9]
    order = mhclo.base_order(person[mesh["pairs"][shuffled, 0]], mesh["uv"][shuffled], mesh)
    off = np.inf if order is None else np.abs(person[mesh["pairs"][shuffled[order], 0]] - person).max()
    check("the base mesh's order is recovered", off < 1e-5, off)
    half = mesh["pairs"][shuffled, 0] < 13380                                           # the body, without the helpers
    check("an export without the helpers is told apart",
          mhclo.base_order(person[mesh["pairs"][shuffled, 0]][half], mesh["uv"][shuffled][half], mesh) is None, "accepted")


def test_garments(tmp):
    print("garments")
    import garment
    from character import Character, Part
    v = np.array([[0, 1, 0], [1, 1, 0], [1, 2, 0], [0, 2, 0]], float)
    c = garment.shorten(Character(["Hips"], np.array([-1]), np.eye(4)[None], v, np.tile([0., 0, 1], (4, 1)), v[:, :2], np.array([[0, 1, 2], [0, 2, 3]]),
                                  np.array([0, 0]), np.zeros((4, 4), int), np.tile([1., 0, 0, 0], (4, 1)), [Part("top")]), 0.25)
    e = c.verts[c.faces]
    area = np.linalg.norm(np.cross(e[:, 1] - e[:, 0], e[:, 2] - e[:, 0]), axis=1).sum() / 2
    check("a garment is shortened", np.isclose(c.verts[:, 1].min(), 1.25) and np.isclose(area, 0.75), (c.verts[:, 1].min(), area))
    from packcheck import check as packs, group_slots
    from types import SimpleNamespace

    def errors(want, label, **files):
        for name, text in files.items():
            (g / f"{name}.yaml").write_text(text)
        got = packs(tmp)
        check(label, (not got) if want is None else any(want in e for e in got), got)
    group = tmp / "packs/core/groups/elf"
    g = group / "garments/jeans"
    (g / "textures").mkdir(parents=True)
    (group / "skeleton").mkdir()
    (g / "textures/blue.png").touch()
    (g / "mesh.glb").touch()
    errors(None, "a good garment", garment="slots: [legs, thighs, waist]\n", blue="label: Blue\ntexture: blue.png\n")
    errors("no slot 'thigh'", "a slot the group lacks", garment="slots: [legs, thigh]\n")
    errors("no file textures/red.png", "a look without its texture", garment="slots: [legs]\n", red="texture: red.png\n")
    (group / "slots.yaml").write_text("- torso\n- tail\n")
    errors("no slot 'legs'", "a group's own slots replace the default ones")
    check("slots.yaml is read", group_slots(group) == ["torso", "tail"], group_slots(group))

    # a pipe of skin in a shorter pipe of cloth with a hole in it
    def pipe(radius, length, around=48):
        rows = round(length / 0.0125) + 1
        a, z = np.meshgrid(np.arange(around) * 2 * np.pi / around, np.linspace(-length / 2, length / 2, rows))
        k = np.arange(rows * around).reshape(rows, around)
        n = np.roll(k, -1, 1)
        quads = np.stack([k[:-1], n[:-1], n[1:], k[1:]], -1).reshape(-1, 4)
        return np.c_[radius * np.cos(a.ravel()), radius * np.sin(a.ravel()), z.ravel()], np.r_[quads[:, :3], quads[:, [0, 2, 3]]]

    at_hole = lambda p, r: (p[:, 0] > 0) & (np.hypot(p[:, 1], p[:, 2]) < r)
    skin, skin_faces = pipe(0.1, 1.0)
    cloth, cloth_faces = pipe(0.11, 0.5)
    cloth_faces = cloth_faces[~at_hole(cloth[cloth_faces].mean(1), 0.05)]
    out = lambda v: v * [1, 1, 0] / np.linalg.norm(v[:, :2], axis=1, keepdims=True)
    hidden, tuck, _ = garment.covered_skin(
        SimpleNamespace(verts=skin, faces=skin_faces), [("weight", 0.03 * out(skin), None)],          # fuller by 3 cm,
        SimpleNamespace(verts=cloth, faces=cloth_faces), [("weight", 0.015 * out(cloth), None)])      # the cloth by less
    at = skin[skin_faces].mean(1)
    inside = (np.abs(at[:, 2]) < 0.2) & (at[:, 0] < 0)
    hole = at_hole(at, 0.03)
    check("skin under the cloth is hidden", hidden[inside].mean() > 0.99, hidden[inside].mean())
    check("skin outside it and in a hole is not", not hidden[np.abs(at[:, 2]) > 0.25].any() and not hidden[hole].any(),
          (hidden[np.abs(at[:, 2]) > 0.25].sum(), hidden[hole].sum()))
    given = np.hypot(skin[:, 1], skin[:, 2]) < 0.06                      # the skin in the hole, hidden by the author
    hid, _, _ = garment.covered_skin(SimpleNamespace(verts=skin, faces=skin_faces), [], SimpleNamespace(verts=cloth, faces=cloth_faces), [],
                                     given & (skin[:, 0] > 0))
    check("skin the author hides is hidden", hid[hole].all(), hid[hole].mean())
    hem = tuck > 0
    check("skin at the hem is tucked below the cloth, at weight 1 too", hem.any() and tuck[hem].min() > 0.005, tuck[hem].min() if hem.any() else 0)


def test_physics():
    print("physics")
    import types
    from scipy.spatial import cKDTree
    import trimesh
    import garment
    import physics
    from character import Character, Part
    box = trimesh.creation.box((0.2, 0.4, 0.2))
    verts, faces = np.array(box.vertices) + [0, 0.5, 0], np.array(box.faces)
    n = len(verts)
    rest = np.stack([np.eye(4)] * 2)
    rest[0][:3, 3], rest[1][:3, 3] = [0, 0.3, 0], [0, 0.5, 0]
    joints = np.zeros((n, 4), int)
    joints[verts[:, 1] > 0.5, 0] = 1
    c = Character(["Hips", "Spine"], np.array([-1, 0]), rest, verts, verts * 0, np.zeros((n, 2)), faces,
                  np.zeros(len(faces), int), joints, np.tile([1., 0, 0, 0], (n, 1)), [Part("body")])
    wider = verts * [0.1, 0, 0]                                     # 10% wider
    p = physics.physics(c, [("weight", wider, None), ("nose_width", wider, None)], {"weight": 900})
    vol = sum(b["volume"] for b in p["bones"])
    check("the volume inside the skin", abs(vol - 0.016) < 1e-9, vol)
    check("a slider adds its volume, at its density", abs(sum(p["keys"]["weight"]["volume"]) - 0.0016) < 1e-9
          and p["keys"]["weight"]["density"] == 900 and "nose_width" not in p["keys"], p["keys"].keys())
    pts = physics.decode(p["bones"][0]["points"])
    check("shape points are skin points, to 0.1 mm", np.abs(cKDTree(verts).query(pts)[0]).max() < 1e-4, pts)

    y = np.linspace(0.6, 1.2, 61)                                   # cloth hangs below a bulge
    r = np.where(np.abs(y - 1.0) < 1e-6, 0.15, 0.1)
    torso_pts = np.c_[r, y, np.zeros_like(y)]
    torso = types.SimpleNamespace(mask=np.ones(len(y), bool), axis=np.zeros(2))
    reach = np.linalg.norm(garment.hang(torso_pts, torso, np.full(len(y), 0.06), torso_pts), axis=1)
    want = (0.15 - garment.HANG * (1.0 - y) - 0.1).clip(0, 0.06) * (y < 1.0 - 1e-6)
    check("cloth falls from a bulge, coming in slowly", np.allclose(reach, want, atol=1e-6), np.c_[y, reach, want][35:42])


def main():
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        test_uv_transfer(tmp)
        test_eye_remap(tmp)
    with tempfile.TemporaryDirectory() as t:
        test_packcheck(Path(t))
    with tempfile.TemporaryDirectory() as t:
        test_textures(Path(t))
    test_neck_cut()
    with tempfile.TemporaryDirectory() as t:
        test_mhclo(Path(t))
        test_paint_skin()
    with tempfile.TemporaryDirectory() as t:
        test_mpfb(Path(t))
    with tempfile.TemporaryDirectory() as t:
        test_garments(Path(t))
    test_physics()
    test_wrap()
    test_sketchfab()
    test_bone_names()
    print("FAILED: " + ", ".join(failures) if failures else "all passed")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
