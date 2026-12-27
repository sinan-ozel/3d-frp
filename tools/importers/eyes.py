"""An eye from a MakeHuman eye texture (docs/formats/eyes.md): its iris, cropped and measured.

  ./run eyes SHEET.png PACK --name brown [--label "Brown"] [--credits credits.yaml] [--size 2048] [--overwrite]

SHEET is one of MakeHuman's eye textures (makehuman system assets, CC0), best upscaled first: a sheet
of two eyeballs seen from the front, one lower left, one upper right, and a black disc. Upscale it with
Real-ESRGAN (docs/formats/eyes.md, Making one), ×4 for a 1024 sheet.

The lower-left eye is cropped to a square SIZE pixels wide round its pupil (a quarter of the sheet's
width), and measured there: the pupil's middle and radius (the dark disc round the middle) and the iris's
radius (where the brightness, going out from the middle, crosses half way from the iris to the white).
Written to PACK/eyes/<name>/:

  iris.png          the picture, RGB
  eye.yaml          label, centre, iris, pupil, closes, pupil_range
  provenance.yaml   from --credits (title, source, author, licence), or the sheet's folder's credits.yaml

The engine puts the picture on a head's own eyeballs and opens and closes the pupil with the light
(engine/adapter/EyeSurface.cs). How it closes, `closes:`, is circular for these: the iris narrows
evenly all round.
"""

import argparse
import datetime
import re
import sys
from pathlib import Path

import numpy as np
import yaml
from PIL import Image
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).parent))
import packcheck  # noqa: E402
from garment import LICENCES  # noqa: E402

EYE_AT = (0.29, 0.70)       # the lower-left eye's pupil on a MakeHuman sheet, as shares of its size
SEARCH = 0.1                # how far from EYE_AT its pupil may be, as a share of the sheet's width
CROP = 0.25                 # half the crop's width, as a share of the sheet's width
PUPIL_DARK = 0.07           # the pupil: no channel more than this above the darkest in the middle
PUPIL_RANGE = (0.2, 0.7)    # the pupil's radius over the iris's in the brightest and darkest light


def find_pupil(a, at, reach):
    """(x, y, radius) in pixels of the dark disc nearest AT within REACH, in the RGB array A (0-1)."""
    h, w, _ = a.shape
    x0, y0 = int(at[0]), int(at[1])
    window = a[max(0, y0 - reach):y0 + reach, max(0, x0 - reach):x0 + reach]
    top = window.max(2)
    dark = top < top.min() + PUPIL_DARK
    lab, k = ndimage.label(ndimage.binary_opening(dark, iterations=2))
    if k == 0:
        raise SystemExit("no pupil found: is this a MakeHuman eye sheet?")
    ids = np.arange(1, k + 1)
    area = np.atleast_1d(ndimage.sum(dark, lab, ids))
    best = ids[np.argmax(area)]
    cy, cx = ndimage.center_of_mass(lab == best)
    return cx + max(0, x0 - reach), cy + max(0, y0 - reach), float(np.sqrt((lab == best).sum() / np.pi))


def iris_radius(a, cx, cy, pupil):
    """The iris's radius in pixels: the outermost place where the mean brightness at a radius crosses half
    way between the iris (just outside the pupil) and the white (well outside the iris)."""
    h, w, _ = a.shape
    lum = a @ [0.2126, 0.7152, 0.0722]
    yy, xx = np.mgrid[0:h, 0:w]
    r = np.hypot(yy - cy, xx - cx).astype(int)
    top = int(min(h, w) / 2)
    profile = ndimage.gaussian_filter1d(ndimage.mean(lum, np.minimum(r, top), np.arange(top)), 3)
    iris = profile[int(pupil * 1.5):int(top * 0.39)].mean()
    white = profile[int(top * 0.61):int(top * 0.68)].mean()
    half = (iris + white) / 2
    for i in range(int(top * 0.59), int(pupil * 1.5), -1):
        if (profile[i] - half) * (white - iris) < 0:
            return float(i + 1)
    raise SystemExit("no iris edge found")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("sheet")
    ap.add_argument("pack", help="the pack's folder, such as packs/core")
    ap.add_argument("--name", required=True, help="the eye's name, such as brown")
    ap.add_argument("--label", help="what players see (default: made from --name)")
    ap.add_argument("--credits", help="a yaml with title, source, author and licence (default: credits.yaml beside the sheet)")
    ap.add_argument("--size", type=int, default=2048, help="the picture's width in pixels")
    ap.add_argument("--overwrite", action="store_true")
    args = ap.parse_args(argv)
    if not re.fullmatch(r"[a-z0-9_]+", args.name):
        raise SystemExit(f"--name {args.name}: use lowercase letters, digits and underscores")
    sheet = Path(args.sheet)
    credits_file = Path(args.credits) if args.credits else sheet.parent / "credits.yaml"
    if not credits_file.exists():
        raise SystemExit(f"{credits_file}: no credits; give --credits")
    credits = yaml.safe_load(credits_file.read_text(encoding="utf-8"))
    if credits["licence"] not in LICENCES:
        raise SystemExit(f"{sheet}: licence {credits['licence']}, which a shared pack cannot take")
    out = Path(args.pack) / "eyes" / args.name
    if (out / "eye.yaml").exists() and not args.overwrite:
        raise SystemExit(f"{out} exists: give another --name, or --overwrite")

    im = Image.open(sheet).convert("RGB")
    w, h = im.size
    a = np.asarray(im, float) / 255
    cx, cy, _ = find_pupil(a, (EYE_AT[0] * w, EYE_AT[1] * h), int(SEARCH * w))
    half = int(round(CROP * w))
    crop = im.crop((int(round(cx)) - half, int(round(cy)) - half, int(round(cx)) + half, int(round(cy)) + half))
    crop = crop.resize((args.size, args.size), Image.LANCZOS)
    c = np.asarray(crop, float) / 255
    px, py, pupil = find_pupil(c, (args.size / 2, args.size / 2), args.size // 8)
    iris = iris_radius(c, px, py, pupil)
    out.mkdir(parents=True, exist_ok=True)
    crop.save(out / "iris.png", optimize=True)
    spec = {
        "label": args.label or args.name.replace("_", " ").title(),
        "centre": [round(float(px) / args.size, 4), round(float(py) / args.size, 4)],
        "iris": round(float(iris) / args.size, 4),
        "pupil": round(float(pupil) / args.size, 4),
        "closes": "circular",
        "pupil_range": list(PUPIL_RANGE),
    }
    (out / "eye.yaml").write_text(
        "# docs/formats/eyes.md. centre: the pupil's middle in the picture (0-1, from its top left); iris and\n"
        "# pupil: their radii as shares of the picture's width; closes: how the pupil narrows; pupil_range: the\n"
        "# pupil's radius over the iris's in the brightest and the darkest light.\n"
        + yaml.safe_dump(spec, sort_keys=False, default_flow_style=None))
    prov = {"title": credits["title"], "source": credits["source"], "file": sheet.name,
            "author": credits["author"], "licence": credits["licence"],
            "fetched": str(credits.get("fetched", datetime.date.today().isoformat()))}
    entry = dict(prov, changes=f"upscaled ×4 with Real-ESRGAN; the lower-left eye cropped to {args.size} pixels round its "
                               f"pupil and measured (tools/importers/eyes.py)")
    (out / "provenance.yaml").write_text(yaml.safe_dump(entry, sort_keys=False, allow_unicode=True, width=120))
    print(f"{out}: pupil {pupil:.0f} px, iris {iris:.0f} px across {args.size} (pupil over iris {pupil / iris:.2f})")
    errors = packcheck.check()
    for e in errors:
        print("ERROR " + e)
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
