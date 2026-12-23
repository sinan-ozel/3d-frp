"""Step 3 of a face from a photo (docs/agents/face_from_photo.md): MediaPipe Face Landmarker on a portrait.

  ./run face_landmarks created/test-face.x4.png [--out created/test-face.x4.landmarks]

Writes a folder (default: next to the image, <name>.landmarks/):

  landmarks.json  the image's size; the 478 points, in pixels (x right, y down) with a depth z in the
                  same units (smaller is nearer the camera); the face's measures (below); MediaPipe's 52
                  expression scores, the same ARKit names as our heads' shape keys (jawOpen,
                  eyeBlinkLeft, ...); and the head's turn (yaw, pitch, roll, in degrees) with its 4x4
                  transformation matrix (MediaPipe's canonical face, in centimetres, to the camera)
  mesh.png        the portrait, dimmed, with the face mesh: 478 points joined into triangles, and the
                  outlines of the face, eyes, brows, irises, lips and nose in colour
  points.png      the face alone, enlarged, with each point's number: find the number of a point to use
  scores.png      the 52 expression scores as bars
  measures.png    the points that the measures (and the sliders of step 4) are taken between, and each
                  eye's lids as fitted: green the upper, orange the lower

The measures are taken in the face's own frame (across the cheeks, and up), so a head turned a little in
the picture's plane measures the same, after the points are turned face-on by the head's pose (face_on), so
a head turned a degree or two measures the same too. Each is read in the picture and its mirror image,
sides swapped back, and averaged (both_ways). _left is the subject's left, _right the subject's right.
Lengths in the face's height from the mouth's middle up to the irises (face_frame); eye_tilt in degrees, the outer corner up;
each lid's edge, over the line between the eye's corners, fitted as bowl (1 - u^2) + skew u (1 - u^2) (u
from the inner corner, -1, to the outer, +1; in eye widths): lower_lid_curve is the lower lid's bowl
(how far its middle hangs, made positive), the lid tilts their skews (the outer half up).

The points 0-467 are the face mesh, 468-477 the irises (468 and 473 their centres). "Left" in MediaPipe's
names is the subject's left, on the right of the picture. The model is Google's face_landmarker.task
(Apache 2.0): a face detector, the 478-point mesh, and the scores.
"""

import argparse
import json
import os
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

MODEL = os.environ.get("MODEL", "/models/face_landmarker.task")

# Points the measures are taken between (MediaPipe's face mesh indices)
IRIS = (468, 473)            # the iris centres
MOUTH = (61, 291)            # the corners of the mouth
NOSE_WINGS = (129, 358)      # the outer sides of the nostrils, where the nose is widest
NASION = 168                 # the top of the nose, between the eyes
SUBNASALE = 2                # where the nose meets the upper lip
NOSE_TIP = 1
CHIN, FOREHEAD = 152, 10
LOWER_LIP_EDGE = 17          # the bottom of the lower lip, in the middle
CHIN_SIDES = (176, 400)      # either side of the chin, where the jaw turns up
JAW = {"right": 172, "left": 397}   # the jaw's sides at the mouth's height, towards its angle
CHEEKS = (234, 454)          # the sides of the face, at the cheekbones
# The face's outline, each side from the cheekbone down to the chin (the subject's right, then left), and each
# point's outward direction in the face frame (degrees from across, on the subject's left side; mirrored on
# the right): its measure is how far out along it the point is (outline_<side>_<n>; outline_chin, straight down)
OUTLINE = {"right": (234, 93, 132, 58, 172, 150, 149, 176, 148),
           "left": (454, 323, 361, 288, 397, 379, 378, 400, 377)}
OUTWARD = (-5, -10, -15, -20, -30, -50, -57, -65, -78)
# The temples: the outline above the cheekbone, at the eye's height and the brow's (temple_<side>_<n>), as OUTWARD
TEMPLES = {"right": (127, 162), "left": (356, 389)}
TEMPLE_OUTWARD = (5, 15)
# Each brow's middle line at its inner end, middle and outer end: the mean of its upper and lower edges' points
BROWS = {"right": {"inner": (107, 55), "middle": (105, 52), "outer": (63, 53)},
         "left": {"inner": (336, 285), "middle": (334, 282), "outer": (293, 283)}}
BROW_POINTS = (46, 53, 52, 65, 55, 70, 63, 105, 66, 107, 276, 283, 282, 295, 285, 300, 293, 334, 296, 336)
MOUTH_MIDDLE = (13, 14)      # the inner edges of the lips, in the middle: the mouth's middle between them
UPPER_LIP = {"right": (37, 82), "left": (267, 312)}   # each half of the upper lip: its outer edge and its inner
LOWER_LIP = (17, 14)         # the lower lip: its outer edge and its inner, in the middle
# Each eye: its outer and inner corners, and its upper and lower lids' edges from the outer corner in
EYES = {
    "right": {"outer": 33, "inner": 133, "upper": (246, 161, 160, 159, 158, 157, 173), "lower": (7, 163, 144, 145, 153, 154, 155)},
    "left": {"outer": 263, "inner": 362, "upper": (466, 388, 387, 386, 385, 384, 398), "lower": (249, 390, 373, 374, 380, 381, 382)},
}
SKEW = 3 * np.sqrt(3) / 2    # u (1 - u^2) times this is 1 at its most


def connections():
    """MediaPipe's named sets of edges between points: {name: [(a, b)]}."""
    from mediapipe.tasks.python.vision import FaceLandmarksConnections as C
    out = {}
    for name in dir(C):
        if name.startswith("FACE_LANDMARKS_"):
            out[name[len("FACE_LANDMARKS_"):].lower()] = [(c.start, c.end) for c in getattr(C, name)]
    return out


def detect(rgb):
    """The landmarker on an RGB array: (points (478, 3) in pixels, {score name: value}, 4x4 matrix), or
    None if no face is found."""
    import mediapipe as mp
    from mediapipe.tasks.python import BaseOptions, vision
    options = vision.FaceLandmarkerOptions(base_options=BaseOptions(model_asset_path=MODEL), num_faces=1,
                                           output_face_blendshapes=True, output_facial_transformation_matrixes=True)
    with vision.FaceLandmarker.create_from_options(options) as landmarker:
        result = landmarker.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb)))
    if not result.face_landmarks:
        return None
    h, w = rgb.shape[:2]
    pts = np.array([[p.x * w, p.y * h, p.z * w] for p in result.face_landmarks[0]])
    scores = {c.category_name: float(c.score) for c in result.face_blendshapes[0]} if result.face_blendshapes else {}
    matrix = np.asarray(result.facial_transformation_matrixes[0]) if result.facial_transformation_matrixes else np.eye(4)
    return pts, scores, matrix


def angles(m):
    """Yaw (to the subject's left), pitch (up) and roll, in degrees, of MediaPipe's head matrix."""
    r = m[:3, :3] / np.linalg.norm(m[:3, :3], axis=0)
    yaw = np.degrees(np.arcsin(-np.clip(r[2, 0], -1, 1)))
    pitch = np.degrees(np.arctan2(r[2, 1], r[2, 2]))
    roll = np.degrees(np.arctan2(r[1, 0], r[0, 0]))
    return {"yaw": round(float(yaw), 1), "pitch": round(float(pitch), 1), "roll": round(float(roll), 1)}


def eye_frame(p, eye):
    """An eye's frame in the picture (y up): its middle, its width, along it (inner to outer) and up."""
    o, i = p[eye["outer"]], p[eye["inner"]]
    w = float(np.linalg.norm(o - i))
    along = (o - i) / w
    up = np.array([-along[1], along[0]])
    if up[1] < 0:
        up = -up
    return (o + i) / 2, w, along, up


def lid_shape(p, eye, lid):
    """A lid's edge as (bowl, skew): its height over the line between the corners, in eye widths, fitted as
    bowl (1 - u^2) + skew u (1 - u^2) SKEW, u from the inner corner (-1) to the outer (+1)."""
    mid, w, along, up = eye_frame(p, eye)
    q = p[list(lid)] - mid
    u = 2 * (q @ along) / w
    h = (q @ up) / w
    basis = np.c_[1 - u * u, u * (1 - u * u) * SKEW]
    return np.linalg.lstsq(basis, h, rcond=None)[0]


def face_on(pts, matrix):
    """The points (x, y down, z away, as the landmarker gives them) turned to face the camera square on,
    by the inverse of the head's pose (MediaPipe's matrix: the face model into the camera's frame, x
    right, y up, z towards the camera). A face turned or tipped by a degree or two moves its front (the
    nose) against its sides (the jaw, the cheeks) by more than the sliders' smallest steps."""
    r = matrix[:3, :3] / np.linalg.norm(matrix[:3, :3], axis=0)
    p = np.c_[pts[:, 0], -pts[:, 1], -pts[:, 2]] @ r          # each row: r's transpose times the point
    return np.c_[p[:, 0], -p[:, 1], -p[:, 2]]


def face_frame(pts, frame=None):
    """The points (x, y) in the face's own frame: x along the irises' line (to the subject's left), y up,
    with x = 0 on the top of the nose (NASION) and y = 0 at the mouth (the upper lip's inner edge, in the
    middle); the unit is the height from there up to the irises' line. No slider moves either (the irises
    sit on the eyes, the mouth's line stays as the lips change; not the lower lip's edge, which a fuller
    lower lip takes down, opening the mouth), so every width, the face's own at the cheeks too, is a measure.
    frame: (across, up, origin, unit) to use instead, as this returns as its third: a head's, at rest, so
    that no key that touches the irises or the lip a little can grow the unit and shrink every measure."""
    p = pts[:, :2] * [1, -1]                                # y up
    if frame is None:
        right, left = p[IRIS[0]], p[IRIS[1]]
        across = (left - right) / np.linalg.norm(left - right)
        up = np.array([-across[1], across[0]])
        mouth = p[MOUTH_MIDDLE[0]]      # the upper lip's inner edge: the lower lip's sliders would open the mouth
        frame = (across, up, np.array([p[NASION] @ across, mouth @ up]), float(((right + left) / 2 - mouth) @ up))
    across, up, o, unit = frame
    return (np.c_[p @ across, p @ up] - o) / unit, unit, frame


def measures(pts, matrix=None, frame=None):
    """The face's proportions from the points seen from the front (face_frame): lengths in face widths,
    the eyes' tilts in degrees (the outer corner up), the lids' shapes in eye widths (lid_shape). The
    sliders that are one a side have a measure a side, _left the subject's left. frame: as face_frame's."""
    if matrix is not None:
        pts = face_on(pts, matrix)
    p, unit, _ = face_frame(pts, frame)
    d = lambda a, b: float(np.linalg.norm(p[a] - p[b]))
    out = {"unit_px": round(unit, 1),
           "nose_width": round(d(*NOSE_WINGS), 4)}
    # the nose's length from the eyes' line (their four corners: sharp in a drawing and a photo alike, where
    # the nose's top, between the brows, is only shading) down to where the nose meets the lip
    eye_line = np.mean([p[e[k]][1] for e in EYES.values() for k in ("outer", "inner")])
    out["nose_length"] = round(float(eye_line - p[SUBNASALE][1]), 4)
    out["cheeks"] = round(d(*CHEEKS), 4)                   # the face's width at the cheekbones (not a slider's)
    # the outline, each point out along its own direction (OUTLINE): the cheeks, the jaw, the chin
    for side, sign in (("right", -1), ("left", 1)):
        for n, (i, a) in enumerate(zip(OUTLINE[side], OUTWARD)):
            out[f"outline_{side}_{n}"] = round(float(p[i] @ [sign * np.cos(np.radians(a)), np.sin(np.radians(a))]), 4)
    out["outline_chin"] = round(float(-p[CHIN][1]), 4)
    for side, sign in (("right", -1), ("left", 1)):
        for n, (i, a) in enumerate(zip(TEMPLES[side], TEMPLE_OUTWARD)):
            out[f"temple_{side}_{n}"] = round(float(p[i] @ [sign * np.cos(np.radians(a)), np.sin(np.radians(a))]), 4)
    for side, k in (("right", 0), ("left", 1)):
        sign = -1 if side == "right" else 1
        corner = p[MOUTH[k]]
        out[f"mouth_width_{side}"] = round(float(sign * corner[0] - sign * p[list(MOUTH_MIDDLE)].mean(0)[0]), 4)
        out[f"mouth_corner_{side}"] = round(float(corner[1]), 4)
        a, b = UPPER_LIP[side]
        out[f"upper_lip_{side}"] = round(float(p[a][1] - p[b][1]), 4)
    out["lower_lip"] = round(float(p[LOWER_LIP[1]][1] - p[LOWER_LIP[0]][1]), 4)
    for side, eye in EYES.items():
        mid, w, along, up = eye_frame(p, eye)
        (up_bowl, up_skew), (low_bowl, low_skew) = lid_shape(p, eye, eye["upper"]), lid_shape(p, eye, eye["lower"])
        out[f"eye_width_{side}"] = round(w, 4)
        out[f"eye_height_{side}"] = round(float((up_bowl - low_bowl) * w), 4)
        out[f"eye_distance_{side}"] = round(float(abs(mid[0])), 4)
        out[f"eye_tilt_{side}"] = round(float(np.degrees(np.arctan2(along[1], abs(along[0])))), 3)
        out[f"upper_lid_tilt_{side}"] = round(float(up_skew), 4)
        out[f"lower_lid_tilt_{side}"] = round(float(low_skew), 4)
        out[f"lower_lid_curve_{side}"] = round(float(-low_bowl), 4)
        for part, (a, b) in BROWS[side].items():                 # each brow's parts' heights over the eye's corners
            out[f"brow_{part}_{side}"] = round(float((p[a][1] + p[b][1]) / 2 - mid[1]), 4)
    inner = [(p[a][0] + p[b][0]) / 2 for a, b in (BROWS["left"]["inner"], BROWS["right"]["inner"])]
    out["brow_distance"] = round(float(inner[0] - inner[1]), 4)
    out["chin_length"] = round(d(LOWER_LIP_EDGE, CHIN), 4)
    out["chin_width"] = round(d(*CHIN_SIDES), 4)
    for side, i in JAW.items():
        out[f"jaw_width_{side}"] = round(float(abs(p[i][0])), 4)      # out from the nose's top
    out["pupils"] = round(d(*IRIS), 4)
    out["iris_size"] = round((d(469, 471) + d(474, 476)) / 2, 4)        # each iris across, side to side
    out["face_height"] = round(d(FOREHEAD, CHIN), 4)
    return out


COLOURS = {"face_oval": (255, 255, 255), "lips": (255, 80, 110), "left_eye": (90, 200, 255), "right_eye": (90, 200, 255),
           "left_eyebrow": (255, 200, 60), "right_eyebrow": (255, 200, 60), "left_iris": (60, 255, 120),
           "right_iris": (60, 255, 120), "nose": (220, 120, 255)}


def font(size):
    for f in ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",):
        if Path(f).exists():
            return ImageFont.truetype(f, size)
    return ImageFont.load_default(size)


def draw_mesh(image, pts, conns):
    """The portrait, dimmed, with the mesh in grey and the named outlines in colour."""
    base = Image.fromarray((np.asarray(image, np.float32) * 0.55).astype(np.uint8))
    d = ImageDraw.Draw(base)
    line = max(1, round(image.width / 1400))
    for a, b in conns.get("tesselation", []):
        d.line([tuple(pts[a, :2]), tuple(pts[b, :2])], fill=(150, 150, 150), width=line)
    for name, colour in COLOURS.items():
        for a, b in conns.get(name, []):
            d.line([tuple(pts[a, :2]), tuple(pts[b, :2])], fill=colour, width=2 * line)
    return base


def crop_box(pts, size, margin=0.12):
    lo, hi = pts[:, :2].min(0), pts[:, :2].max(0)
    pad = (hi - lo).max() * margin
    lo, hi = np.maximum(lo - pad, 0), np.minimum(hi + pad, size)
    return [int(lo[0]), int(lo[1]), int(hi[0]), int(hi[1])]


def draw_points(image, pts, width=2600):
    """The face alone, enlarged to WIDTH pixels, with every point numbered."""
    box = crop_box(pts, np.array(image.size))
    face = image.crop(box)
    k = width / face.width
    face = face.resize((width, round(face.height * k)), Image.LANCZOS)
    face = Image.fromarray((np.asarray(face, np.float32) * 0.6).astype(np.uint8))
    d = ImageDraw.Draw(face)
    f = font(11)
    for i, (x, y, _) in enumerate(pts):
        x, y = (x - box[0]) * k, (y - box[1]) * k
        colour = (60, 255, 120) if i >= 468 else (255, 230, 80)
        d.ellipse([x - 2, y - 2, x + 2, y + 2], fill=colour)
        d.text((x + 3, y - 6), str(i), fill=(255, 255, 255), font=f)
    return face


def draw_scores(scores):
    names = sorted(scores, key=lambda n: -scores[n])
    row, w = 22, 900
    im = Image.new("RGB", (w, row * len(names) + 20), (30, 30, 30))
    d = ImageDraw.Draw(im)
    f = font(14)
    for i, n in enumerate(names):
        y = 10 + i * row
        d.text((10, y + 2), n, fill=(230, 230, 230), font=f)
        d.rectangle([260, y + 4, 260 + scores[n] * 560, y + row - 4], fill=(90, 200, 255))
        d.text((830, y + 2), f"{scores[n]:.2f}", fill=(230, 230, 230), font=f)
    return im


def draw_measures(image, pts):
    """The face, enlarged, with the points each measure is taken between, and the lids as fitted."""
    box = crop_box(pts, np.array(image.size))
    face = image.crop(box)
    k = 1400 / face.width
    face = face.resize((1400, round(face.height * k)), Image.LANCZOS)
    d = ImageDraw.Draw(face)
    f = font(20)
    q = lambda i: ((pts[i, 0] - box[0]) * k, (pts[i, 1] - box[1]) * k)
    m = measures(pts)
    lines = ((CHEEKS, (255, 255, 255), f"cheeks {m['cheeks']:.3f}"), (MOUTH, (255, 80, 110), "mouth corners"),
             (NOSE_WINGS, (220, 120, 255), f"nose_width {m['nose_width']:.3f}"),
             ((NASION, SUBNASALE), (255, 200, 60), f"nose_length {m['nose_length']:.3f}"),
             ((LOWER_LIP_EDGE, CHIN), (120, 220, 255), f"chin_length {m['chin_length']:.3f}"),
             (CHIN_SIDES, (90, 160, 255), f"chin_width {m['chin_width']:.3f}"),
             ((NASION, JAW["right"]), (160, 255, 200), f"jaw_width R {m['jaw_width_right']:.3f}"),
             ((NASION, JAW["left"]), (160, 255, 200), f"jaw_width L {m['jaw_width_left']:.3f}"))
    for (a, b), colour, label in lines:
        d.line([q(a), q(b)], fill=colour, width=3)
        for i in (a, b):
            x, y = q(i)
            d.ellipse([x - 5, y - 5, x + 5, y + 5], outline=colour, width=3)
        x, y = q(b)
        d.text((x + 10, y - 10), label, fill=colour, font=f)
    # the eyes: corners, the lids' points and their fitted curves (fitted in the picture, y up)
    p = pts[:, :2] * [1, -1]
    for name, eye in EYES.items():
        mid, w, along, up = eye_frame(p, eye)
        for lid, colour in (("upper", (60, 255, 120)), ("lower", (255, 160, 60))):
            bowl, skew = lid_shape(p, eye, eye[lid])
            u = np.linspace(-1, 1, 40)
            h = bowl * (1 - u * u) + skew * u * (1 - u * u) * SKEW
            curve = mid + np.outer(u * w / 2, along) + np.outer(h * w, up)
            d.line([((x - box[0]) * k, (-y - box[1]) * k) for x, y in curve], fill=colour, width=2)
            for i in eye[lid]:
                x, y = q(i)
                d.ellipse([x - 3, y - 3, x + 3, y + 3], fill=colour)
        for i in (eye["outer"], eye["inner"]):
            x, y = q(i)
            d.ellipse([x - 6, y - 6, x + 6, y + 6], outline=(255, 255, 255), width=2)
    for a, b in (*UPPER_LIP.values(), LOWER_LIP):
        d.line([q(a), q(b)], fill=(255, 140, 200), width=2)
    names = [n for n in m if n.endswith("_left")]
    text = [f"{n[:-5]:16s} L {m[n]:+.3f}  R {m[n[:-5] + '_right']:+.3f}" for n in names]
    text.append(f"lower_lip {m['lower_lip']:.3f}")
    for n, t in enumerate(text):
        d.text((20, 20 + 26 * n), t, fill=(255, 255, 255), font=f)
    return face


def swap_sides(m):
    """Measures with _left and _right swapped: a mirror image's, back on the face's own sides."""
    return {k.replace("_left", "_L").replace("_right", "_left").replace("_L", "_right"): v for k, v in m.items()}


def both_ways(rgb, pts, matrix):
    """The measures read in the picture and in its mirror image, sides swapped back, averaged: what the
    landmarker makes of a side because it is on the picture's left or right cancels, and the face's
    own differences between its sides stay. Also how far apart the two readings' lengths are, at most, and where."""
    found = detect(np.ascontiguousarray(rgb[:, ::-1]))
    a = measures(pts, matrix)
    if found is None:
        return a, None
    b = swap_sides(measures(found[0], found[2]))
    gap = max((abs(a[k] - b[k]), k) for k in a if k != "unit_px" and "tilt" not in k)
    return {k: round((a[k] + b[k]) / 2, 4) for k in a}, gap


def run(image_path, out):
    image = Image.open(image_path).convert("RGB")
    found = detect(np.asarray(image))
    if found is None:
        raise SystemExit(f"{image_path}: no face found")
    pts, scores, matrix = found
    measured, gap = both_ways(np.asarray(image), pts, matrix)
    if gap is not None:
        print(f"  measured in the picture and its mirror image: lengths differ by {gap[0]:.4f} at most ({gap[1]}); their mean kept")
    conns = connections()
    out.mkdir(parents=True, exist_ok=True)
    data = {
        "image": str(image_path), "width": image.width, "height": image.height,
        "measures": measured,
        "pose": angles(matrix),
        "points": [[round(float(v), 2) for v in p] for p in pts],
        "scores": {k: round(v, 4) for k, v in scores.items()},
        "matrix": [[round(float(v), 5) for v in r] for r in matrix],
    }
    (out / "landmarks.json").write_text(json.dumps(data, indent=1))
    draw_mesh(image, pts, conns).save(out / "mesh.png")
    draw_points(image, pts).save(out / "points.png")
    if scores:
        draw_scores(scores).save(out / "scores.png")
    draw_measures(image, pts).save(out / "measures.png")
    top = ", ".join(f"{k} {v:.2f}" for k, v in sorted(scores.items(), key=lambda kv: -kv[1])[:5] if k != "_neutral")
    print(f"{image_path}: 478 points; turned {data['pose']}; measures {data['measures']}")
    print(f"  strongest expressions: {top}")
    print(f"  wrote {out}/landmarks.json, mesh.png, points.png, scores.png, measures.png")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("image")
    ap.add_argument("--out", help="folder to write (default: <image without extension>.landmarks)")
    args = ap.parse_args(argv)
    image = Path(args.image)
    run(image, Path(args.out) if args.out else image.with_suffix(".landmarks"))


if __name__ == "__main__":
    main()
