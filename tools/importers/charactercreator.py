"""Convert a Reallusion Character Creator (CC3, CC4) character for your own use, into a local pack.

  ./run charactercreator SOURCE --group female_medium_humanoid_m --name NAME [--only head|body] [--scale S]

SOURCE is the character as glTF (.gltf or .glb) with its textures: a Sketchfab download, or a CC
export brought through Blender (import the FBX, then File > Export > glTF 2.0, glTF Binary, with
Skinning on). Its bones are named CC_Base_*.

Character Creator's licences forbid redistributing its characters, base mesh and rig
(docs/asset_sources.md, Reallusion Character Creator). So this writes only to packs/local/, which
git ignores: the head and body into packs/local/groups/<group>/, a pack that extends the group, and
an NPC file packs/local/npc/<name>.yaml. Place it in a room with npc: local/npc/<name>. Keep it
out of anything you share.

The head and body go through human_group (docs/agents/recover_head.md) with the charactercreator
bone map: fitted to the group's neck contract, the body put on the group's skeleton. A source that
is not 1.2 to 2.3 m tall is scaled to the height of the group's reference body, unless --scale is
given.
"""

import argparse
import sys
from pathlib import Path

import numpy as np

import human_group as hg
import packcheck
from character import load_character

LOCAL = packcheck.ROOT / "packs" / "local"
BONEMAP = "charactercreator"
PACK_YAML = """version: 0.1.0
depends: [core@0.1]
# Local assets that may not be redistributed (Character Creator conversions and the like).
# git ignores packs/local/: never copy these into a committed pack.
"""


def defining_group(name):
    """The folder of the group NAME in whichever pack defines it."""
    for pack in packcheck.pack_folders(packcheck.ROOT):
        g = pack / "groups" / name
        if any((g / d).is_dir() for d in packcheck.DEFINES):
            return g
    raise SystemExit(f"no pack defines the group '{name}'")


def auto_scale(source, group):
    """A scale for a source exported at the wrong size, or None if it is a plausible height."""
    height = np.ptp(load_character(source, BONEMAP).verts[:, 1])
    if 1.2 <= height <= 2.3:
        print(f"{source}: {height:.2f} m tall")
        return None
    ref = np.ptp(hg.load_group_skeleton(group).verts[:, 1])
    print(f"{source}: {height:.2f} m tall; scaled by {ref / height:.4g} to the group's reference height, {ref:.2f} m")
    return ref / height


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source")
    ap.add_argument("--group", required=True, help="the group to join, such as female_medium_humanoid_m or male_medium_humanoid_m")
    ap.add_argument("--name", required=True, help="a short lowercase name for the head, body and NPC")
    ap.add_argument("--only", choices=("head", "body"), help="convert just one of the two")
    ap.add_argument("--scale", type=float, help="scale the source by this (default: automatic)")
    args = ap.parse_args(argv)

    group = defining_group(args.group)
    out = LOCAL / "groups" / args.group
    LOCAL.mkdir(parents=True, exist_ok=True)
    if not (LOCAL / "pack.yaml").exists():
        (LOCAL / "pack.yaml").write_text(PACK_YAML)
    scale = args.scale or auto_scale(args.source, group)

    done = {}
    for what in ("head", "body"):
        if args.only and args.only != what:
            continue
        cmd = [what, args.source, "--bonemap", BONEMAP, "--name", args.name,
               "--group", str(group), "--out", str(out)]
        if scale:
            cmd += ["--scale", repr(scale)]
        try:
            hg.main(cmd)
            done[what] = True
        except SystemExit as e:
            done[what] = e.code in (0, None)
            if isinstance(e.code, str):
                print(e.code)

    npc = LOCAL / "npc" / f"{args.name}.yaml"
    if all(done.get(w) for w in ("head", "body")) and not npc.exists():
        npc.parent.mkdir(exist_ok=True)
        npc.write_text(f"# Character Creator conversion, local only: not for redistribution.\n"
                       f"group: {args.group}\nbody: {args.name}\nskin: {args.name}\n"
                       f"head: {args.name}\nface: {args.name}\n")
        print(f"wrote {npc.relative_to(packcheck.ROOT)}; place it in a room with  npc: local/npc/{args.name}")
    errors = packcheck.check()
    for e in errors:
        print("ERROR " + e)
    ok = all(done.values()) and not errors
    print("passed" if ok else "FAILED")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
