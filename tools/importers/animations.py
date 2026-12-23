"""Convert body animations onto a group's skeleton (docs/formats/group_skeleton.md, Animations).

  ./run animations SOURCE.glb --bonemap quaternius --group packs/core/groups/male_medium_humanoid_m [--clips Idle_Loop,Walk_Loop] [--neutral GLB]

Writes one GLB per clip to <group>/animations/<clip in lowercase>.glb: the group's skeleton, a
placeholder triangle (so engines import a skeleton) and the clip, sampled at FPS.

Retargeting copies directions for the limbs and turns for the torso. Both skeletons get canonical
bone frames from their rest poses (Y towards the main child, Z to the front;
human_group.canonicalize). Then, frame by frame:

- a limb bone (arms, hands, fingers, legs, feet) takes the world orientation of the source bone of
  the same standard name. So a T-pose source plays correctly on an A-pose group: an arm points
  where the source's arm points.
- a torso bone (TORSO: hips, spine, neck, head) turns from the group's rest as the source bone
  turns from the source's rest. The two skeletons' torso bones point different ways at rest
  (where each puts its joints), and copying the direction would force the group's pelvis and
  spine into the source's shape: a hips bone turned 45 degrees, the spine bent back to make up.
- a collarbone (SHOULDERS) turns from the group's rest as the source's turns from where it is in
  the source's standing idle (NEUTRAL). The group's rest has the arms down and the collarbones
  relaxed; the source's rest is a T-pose, whose collarbones come forward as the arms come down,
  so counting from it would hunch the group's shoulders in every clip with the arms down.

Bones the source lacks (twist bones, jaw, eyes, eyelids) keep their rest relative to their
parent, and get no track, so a head's own jaw and eyes are left alone. The hips move as the
source's do, scaled by the ratio of hip heights.
"""

import argparse
import re
from pathlib import Path

import numpy as np

from character import Character, load_bonemap, standard_names, write_glb
from gltfio import Gltf, quat_matrix, matrix_quat, trs_matrix
import human_group as hg

FPS = 30
SKIP = {"A_TPose"}
TORSO = {"Hips", "Spine", "Chest", "UpperChest", "Neck", "Head"}   # turn from the source's rest
SHOULDERS = {"LeftShoulder", "RightShoulder"}                     # turn from the source's standing idle
NEUTRAL = "Idle_Loop"                                             # the source's standing idle


def sample(g, sampler, times):
    """A glTF animation sampler evaluated at times: (len(times), width)."""
    t = g.accessor(sampler["input"]).ravel().astype(float)
    v = g.accessor(sampler["output"]).astype(float)
    mode = sampler.get("interpolation", "LINEAR")
    if mode == "CUBICSPLINE":
        v = v.reshape(len(t), 3, -1)[:, 1]
    i = np.clip(np.searchsorted(t, times, side="right") - 1, 0, len(t) - 1)
    j = np.minimum(i + 1, len(t) - 1)
    if mode == "STEP" or len(t) == 1:
        return v[i]
    f = np.clip((times - t[i]) / np.maximum(t[j] - t[i], 1e-9), 0, 1)[:, None]
    a, b = v[i], v[j]
    if v.shape[1] == 4:                                   # quaternions: shortest way, normalised lerp
        b = np.where((np.sum(a * b, 1) < 0)[:, None], -b, b)
        q = a * (1 - f) + b * f
        return q / np.linalg.norm(q, axis=1, keepdims=True)
    return a * (1 - f) + b * f


def clip_globals(g, anim, joints, times, turn):
    """World matrices (frames, joints, 4, 4) of the given joint nodes through the clip."""
    n = len(times)
    local = {i: np.repeat(trs_matrix(node)[None], n, 0) for i, node in enumerate(g.nodes)}
    tracks = {}
    for ch in anim["channels"]:
        tracks.setdefault(ch["target"]["node"], {})[ch["target"]["path"]] = sample(g, anim["samplers"][ch["sampler"]], times)
    for i, tr in tracks.items():
        node = g.nodes[i]
        t = tr.get("translation", np.repeat([node.get("translation", [0, 0, 0])], n, 0))
        r = tr.get("rotation", np.repeat([node.get("rotation", [0, 0, 0, 1])], n, 0))
        s = tr.get("scale", np.repeat([node.get("scale", [1, 1, 1])], n, 0))
        m = np.repeat(np.eye(4)[None], n, 0)
        m[:, :3, :3] = np.array([quat_matrix(q) for q in r]) * s[:, None, :]
        m[:, :3, 3] = t
        local[i] = m
    cache = {}

    def world(i):
        if i not in cache:
            cache[i] = world(g.parent[i]) @ local[i] if i in g.parent else turn @ local[i]
        return cache[i]
    return np.stack([world(j) for j in joints], 1)


def rest_skeleton(g, joints, names, turn):
    """The source's rest (its nodes' own transforms) as a Character skeleton with canonical frames."""
    world = np.array([turn @ g.world(j) for j in joints])
    rest = world.copy()
    scale = np.linalg.norm(world[:, :3, :3], axis=1)                   # per column
    rest[:, :3, :3] = world[:, :3, :3] / scale[:, None, :]
    index = {j: k for k, j in enumerate(joints)}
    parents = np.array([index.get(g.parent.get(j), -1) for j in joints])
    empty = np.zeros((0, 3))
    c = Character(list(names), parents, rest, empty, empty, np.zeros((0, 2)), np.zeros((0, 3), int),
                  np.zeros(0, int), np.zeros((0, 4), int), np.zeros((0, 4)))
    raw = rest.copy()
    hg.canonicalize(c)
    return c, raw


def facing_turn(g, joints, names):
    """A 180 degree turn about Y if the source faces -Z (toes behind the ankles)."""
    w = {n: g.world(j)[:3, 3] for n, j in zip(names, joints)}
    z = sum(w[f"{s}Toes"][2] - w[f"{s}Foot"][2] for s in ("Left", "Right") if f"{s}Toes" in w and f"{s}Foot" in w)
    turn = np.eye(4)
    if z < 0:
        turn[0, 0] = turn[2, 2] = -1
    return turn


def canonical_clip(g, anim, joints, src, src_raw, times, turn):
    """The source's world matrices through a clip, unscaled, and their canonical orientations."""
    world = clip_globals(g, anim, joints, times, turn)
    world[:, :, :3, :3] /= np.linalg.norm(world[:, :, :3, :3], axis=2)[:, :, None, :]
    offset = np.linalg.inv(src_raw[:, :3, :3]) @ src.rest[:, :3, :3]   # raw bone frame -> canonical
    return world, world[:, :, :3, :3] @ offset[None]


def neutral_pose(path, bonemap, names):
    """The canonical orientation (bones, 3, 3) of each bone of a source's skeleton, averaged over its
    standing idle (NEUTRAL) in the glTF at path: the source's skeleton is checked to be the same."""
    g = Gltf(path)
    joints = g.json["skins"][0]["joints"]
    if standard_names([g.nodes[j]["name"] for j in joints], load_bonemap(bonemap)) != names:
        raise SystemExit(f"{path}: its skeleton is not the source's")
    anim = next((a for a in g.json.get("animations", []) if a.get("name") == NEUTRAL), None)
    if anim is None:
        raise SystemExit(f"{path} has no clip {NEUTRAL}: give --neutral a glTF with the source's standing idle")
    turn = facing_turn(g, joints, names)
    src, src_raw = rest_skeleton(g, joints, names, turn)
    end = max(float(g.accessor(s["input"]).max()) for s in anim["samplers"])
    _, canon = canonical_clip(g, anim, joints, src, src_raw, np.linspace(0, end, 31), turn)
    u, _, vt = np.linalg.svd(canon.mean(0))
    return u @ vt


def retarget(g, anim, joints, src, src_raw, ref, times, turn, neutral):
    """Group-skeleton local transforms (frames, bones, 4, 4) for one clip. neutral: neutral_pose."""
    world, canon = canonical_clip(g, anim, joints, src, src_raw, times, turn)
    s_of = {n: k for k, n in enumerate(src.names)}
    hs, ht = src.pos("Hips"), ref.pos("Hips")
    ratio = ht[1] / hs[1]
    n, nb = len(times), len(ref.names)
    g_t = np.zeros((n, nb, 4, 4))
    order = sorted(range(nb), key=lambda b: len(list(ref.ancestors(b))))
    for b in order:
        name, p = ref.names[b], ref.parents[b]
        rest_local = ref.rest[b] if p < 0 else np.linalg.inv(ref.rest[p]) @ ref.rest[b]
        base = np.repeat(rest_local[None], n, 0) if p < 0 else g_t[:, p] @ rest_local
        if name in s_of and name != "Root":
            s = s_of[name]
            m = base.copy()
            if name in TORSO:
                m[:, :3, :3] = canon[:, s] @ np.linalg.inv(src.rest[s, :3, :3]) @ ref.rest[b, :3, :3]
            elif name in SHOULDERS:
                m[:, :3, :3] = canon[:, s] @ neutral[s].T @ ref.rest[b, :3, :3]
            else:
                m[:, :3, :3] = canon[:, s]
            if name == "Hips":
                m[:, :3, 3] = ht + (world[:, s, :3, 3] - hs) * ratio
            g_t[:, b] = m
        else:
            g_t[:, b] = base
    local = g_t.copy()
    for b in range(nb):
        p = ref.parents[b]
        if p >= 0:
            local[:, b] = np.linalg.inv(g_t[:, p]) @ g_t[:, b]
    return local


def provenance(source):
    """A licence file next to the source or up to two folders above it (any case). CC0 only for
    now: animation packs come with a plain licence text rather than Sketchfab's."""
    for folder in list(Path(source).resolve().parents)[:3]:
        for f in folder.iterdir():
            if f.is_file() and f.name.lower() == "license.txt":
                text = f.read_text(errors="replace")
                if "CC0" not in text:
                    raise SystemExit(f"{f}: only CC0 animation sources are taken for now")
                by = re.search(r"(?:Models|Animations) by (@?\S+)", text)
                return {"source": Path(source).name, "title": Path(source).parent.parent.name,
                        "author": by[1] if by else "unknown", "licence": "CC0-1.0",
                        "licence_url": "https://creativecommons.org/publicdomain/zero/1.0/",
                        "attribution": None, "fetched": __import__("datetime").date.today().isoformat()}
    raise SystemExit(f"no license.txt next to {source} or above it")


def convert(source, bonemap, group, clips=None, animated_only=False, neutral=None):
    """Every clip of a glTF (or those named in clips) onto group's skeleton, one file per clip.
    animated_only: give tracks only to bones the clip moves, not to every bone the source has (for
    another group's clips, whose skeleton has bones the clip leaves alone). neutral: a glTF with the
    source's standing idle (NEUTRAL), for the collarbones; by default the source itself if it has one,
    else the source's rest (another group's clips: a group's rest already has the arms down).
    Returns [(clip, seconds)]."""
    group = Path(group)
    ref = hg.load_group_skeleton(group)
    g = Gltf(source)
    joints = g.json["skins"][0]["joints"]
    names = standard_names([g.nodes[j]["name"] for j in joints], load_bonemap(bonemap))
    missing = [b for b in hg.REQUIRED if b not in names]
    if missing:
        raise SystemExit(f"the source's skeleton lacks {missing} after renaming with '{bonemap}'")
    turn = facing_turn(g, joints, names)
    src, src_raw = rest_skeleton(g, joints, names, turn)
    out_dir = group / "animations"
    out_dir.mkdir(parents=True, exist_ok=True)
    if neutral is None and any(a.get("name") == NEUTRAL for a in g.json.get("animations", [])):
        neutral = source
    neutral_rot = neutral_pose(neutral, bonemap, names) if neutral else src.rest[:, :3, :3]
    tiny = Character(ref.names, ref.parents, ref.rest, ref.rest[[0, 0, 0], :3, 3] + np.eye(3) * 0.001,
                     np.tile([0.0, 0.0, 1.0], (3, 1)), np.zeros((3, 2)), np.array([[0, 1, 2]]), np.zeros(1, int),
                     np.zeros((3, 4), int), np.tile([1.0, 0, 0, 0], (3, 1)))
    if not animated_only:
        print(f"Animations from {source} onto {group}'s skeleton ({len(ref.names)} bones; hips "
              f"{ref.pos('Hips')[1]:.2f} m up, the source's {src.pos('Hips')[1]:.2f} m)"
              + ("; the source faces -Z, turned" if turn[0, 0] < 0 else ""))
    done = []
    for anim in g.json.get("animations", []):
        name = anim.get("name", "clip")
        if name in SKIP or (clips and name not in clips):
            continue
        end = max(float(g.accessor(s["input"]).max()) for s in anim["samplers"])
        times = np.linspace(0, end, max(2, int(round(end * FPS)) + 1))
        local = retarget(g, anim, joints, src, src_raw, ref, times, turn, neutral_rot)
        tracks = {}
        driven = set(src.names) - {"Root"}
        if animated_only:
            moved = {ch["target"]["node"] for ch in anim["channels"]}
            driven &= {n for n, j in zip(names, joints) if j in moved}
        for b in (b for b in range(len(ref.names)) if ref.names[b] in driven):
            rot = np.array([matrix_quat(m[:3, :3]) for m in local[:, b]])
            rot = np.where((np.cumsum(np.r_[0, (np.sum(rot[1:] * rot[:-1], 1) < 0)]) % 2 == 1)[:, None], -rot, rot)
            tracks[b] = {"rotation": rot}
            if ref.names[b] == "Hips":
                tracks[b]["translation"] = local[:, b, :3, 3]
        file = re.sub(r"[^a-z0-9_]+", "_", name.lower()).strip("_")
        write_glb(out_dir / f"{file}.glb", tiny, name="placeholder",
                  animations=[(file, times, tracks)], extras={"animation_of": str(group)})
        done.append((file, end))
    return done


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source")
    ap.add_argument("--bonemap", required=True)
    ap.add_argument("--group", default=str(hg.GROUP))
    ap.add_argument("--clips", help="comma-separated clip names (default: all)")
    ap.add_argument("--neutral", help=f"a glTF with the source's standing idle ({NEUTRAL}), if the source has none")
    args = ap.parse_args(argv)
    prov = provenance(args.source)
    done = convert(args.source, args.bonemap, args.group, set(args.clips.split(",")) if args.clips else None,
                   neutral=args.neutral)
    out_dir = Path(args.group) / "animations"
    hg.write_provenance(out_dir, prov, f"retargeted onto the group's skeleton (limb directions copied, torso and collarbone turns copied, "
                        f"hips scaled by hip height) from {Path(args.source).name}",
                        filename=f"{Path(args.source).stem}.provenance.yaml")
    print(f"  wrote {len(done)} clips to {out_dir}: " + ", ".join(f"{f} ({t:.1f}s)" for f, t in done))


if __name__ == "__main__":
    main()
