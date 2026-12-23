"""A new NPC whose sliders are the average of two or more NPCs' (docs/formats/sliders.md, Averaging NPCs).

  ./run npc_average A.yaml B.yaml [C.yaml ...] --out NEW.yaml [--weights 2,1,1] [--like 2]

All the NPCs must be of one group: groups have their own sliders. A slider an NPC leaves out counts as
0, as the engine takes it. --weights gives each NPC a share (default: equal); --like N takes everything
but the sliders (body, head, face, skin, hair, outfit, animation) from the N-th file, counted from 1
(default: the first). The face picture is that file's: averaging moves the shape, not the picture.

The sliders are written one to a line, in the order they first appear in the files.
"""

import argparse
import re
import sys
from pathlib import Path

import yaml

BLOCK = re.compile(r"^sliders:[ \t]*(\{[^\n]*\})?[ \t]*\n((?:[ \t]+[^\n]*\n)*)", re.M)


def sliders_text(values):
    """VALUES as a block, one slider to a line."""
    return "sliders:\n" + "".join(f"  {k}: {round(float(v), 2)}\n" for k, v in values.items())


def with_sliders(text, values):
    """The NPC file TEXT with its sliders replaced by VALUES (added at the end if it has none)."""
    if BLOCK.search(text):
        return BLOCK.sub(lambda _: sliders_text(values), text, count=1)
    return text.rstrip("\n") + "\n" + sliders_text(values)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("npcs", nargs="+", metavar="NPC.yaml")
    ap.add_argument("--out", required=True, help="the new NPC file")
    ap.add_argument("--weights", help="a share for each NPC, such as 2,1 (default: equal)")
    ap.add_argument("--like", type=int, default=1, help="take everything but the sliders from this file, from 1")
    ap.add_argument("--overwrite", action="store_true")
    args = ap.parse_args(argv)
    paths = [Path(p) for p in args.npcs]
    if len(paths) < 2:
        raise SystemExit("give two or more NPC files")
    weights = [float(w) for w in args.weights.split(",")] if args.weights else [1.0] * len(paths)
    if len(weights) != len(paths) or any(w < 0 for w in weights) or sum(weights) <= 0:
        raise SystemExit(f"--weights: give {len(paths)} shares, none below 0")
    if not 1 <= args.like <= len(paths):
        raise SystemExit(f"--like: a number from 1 to {len(paths)}")
    out = Path(args.out)
    if out.exists() and not args.overwrite:
        raise SystemExit(f"{out} exists: give another --out, or add --overwrite")
    npcs = []
    for p in paths:
        data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
        if not isinstance(data.get("sliders", {}), dict):
            raise SystemExit(f"{p}: sliders is not a list of names and values")
        npcs.append(data)
    groups = {n.get("group") for n in npcs}
    if len(groups) != 1:
        raise SystemExit(f"the NPCs are of different groups ({', '.join(map(str, sorted(groups, key=str)))}): "
                         f"each group has its own sliders")
    names = list(dict.fromkeys(k for n in npcs for k in (n.get("sliders") or {})))
    total = sum(weights)
    mean = {k: sum(w * float((n.get("sliders") or {}).get(k, 0)) for n, w in zip(npcs, weights)) / total
            for k in names}
    text = with_sliders(paths[args.like - 1].read_text(encoding="utf-8"), mean)
    shares = "" if not args.weights else f" (shares {args.weights})"
    text = (f"# the sliders averaged from {', '.join(p.stem for p in paths)}{shares}; the rest as {paths[args.like - 1].stem}"
            f" (tools/importers/npc_average.py)\n" + text)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(f"wrote {out}: {len(mean)} sliders from {len(paths)} NPCs of {groups.pop()}")


if __name__ == "__main__":
    main(sys.argv[1:])
