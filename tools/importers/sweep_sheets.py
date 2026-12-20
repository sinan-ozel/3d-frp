"""Contact sheets of a viewer sweep: one picture per NPC, its shots at every slider setting.

  ./run viewer --interior=testbed/interiors/wardrobe --sweep=build/sweep/wardrobe
  ./run sweep_sheets build/sweep/wardrobe

The viewer writes FOLDER/<npc>/<setting>_front.png and _back.png. This writes FOLDER/<npc>.png: a
column per setting, the front above the back, each cut to the middle of the picture, where the NPC
stands, and labelled.
"""

import argparse
from pathlib import Path

from PIL import Image, ImageDraw

KEEP = (0.36, 0.0, 0.64, 1.0)     # the part of each shot kept: left, top, right, bottom, as shares
TILE = 360                        # pixels high per shot on the sheet
ORDER = ["rest", "height+1", "height-1", "weight+1", "weight-1", "tone+1", "tone-1", "breasts+1", "breasts-1", "belly+1", "belly-1",
         "hips_thighs+1", "all+1", "all-1"]


def tile(path):
    im = Image.open(path).convert("RGB")
    w, h = im.size
    im = im.crop((int(KEEP[0] * w), int(KEEP[1] * h), int(KEEP[2] * w), int(KEEP[3] * h)))
    return im.resize((round(im.width * TILE / im.height), TILE), Image.LANCZOS)


def sheet(folder):
    names = sorted({p.stem.rsplit("_", 1)[0] for p in folder.glob("*.png")}, key=lambda n: (ORDER + [n]).index(n))
    tiles = [[tile(folder / f"{n}_{side}.png") for side in ("front", "back")] for n in names]
    w = tiles[0][0].width
    out = Image.new("RGB", (w * len(names), TILE * 2 + 24), "white")
    draw = ImageDraw.Draw(out)
    for i, (n, (front, back)) in enumerate(zip(names, tiles)):
        draw.text((i * w + 6, 5), n, fill="black")
        out.paste(front, (i * w, 24))
        out.paste(back, (i * w, 24 + TILE))
    path = folder.with_suffix(".png")
    out.save(path, optimize=True)
    return path


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", help="the --sweep folder")
    args = ap.parse_args()
    for npc in sorted(p for p in Path(args.folder).iterdir() if p.is_dir()):
        print(f"wrote {sheet(npc)}")


if __name__ == "__main__":
    main()
