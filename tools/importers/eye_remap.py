"""Remap an eye texture from one iris layout to another.

Eye textures from Skyrim, MakeHuman, Sketchfab models and most games are a square image with a
round iris on the sclera. They differ in where the iris sits and how big it is. This tool finds
the source iris circle (or takes it as given), then moves and scales the image so the iris lands
on the target layout.

  ./run eye_remap IN OUT --target CX,CY,R [options]
  ./run eye_remap IN OUT --target-like an_existing_target_eye.png

Layouts are CX,CY,R in fractions of the image size, origin top-left: 0.5,0.5,0.25 is an iris
centred, with a diameter of half the image. "auto" detects the iris circle around the centre.

Iris-only textures with transparency, such as VRoid's, are put on a sclera colour first.
"""

import argparse

import numpy as np

from meshio import load_texture, save_texture


def luminance(img):
    return img[..., :3] @ np.array([0.2126, 0.7152, 0.0722], np.float32)


def detect_iris(img, centre=(0.5, 0.5)):
    """Iris circle (cx, cy, r): the radius where mean brightness rises most sharply outward."""
    h, w = img.shape[:2]
    lum = luminance(img)
    yy, xx = np.mgrid[0:h, 0:w]
    cx, cy = centre
    r = np.hypot((xx + 0.5) / w - cx, (yy + 0.5) / h - cy)
    bins = np.linspace(0.02, 0.49, 95)
    idx = np.digitize(r.ravel(), bins)
    prof = np.array([lum.ravel()[idx == i].mean() if np.any(idx == i) else np.nan for i in range(1, len(bins))])
    prof = np.convolve(np.nan_to_num(prof, nan=np.nanmean(prof)), np.ones(3) / 3, mode="same")
    rise = np.diff(prof)
    edge = int(np.argmax(rise[2:-2])) + 2
    radius = float(bins[edge + 1])
    return cx, cy, radius


def parse_layout(text, img):
    if text == "auto":
        return detect_iris(img)
    cx, cy, r = (float(v) for v in text.split(","))
    return cx, cy, r


def remap(img, src, dst, size):
    """Resample so the source iris circle maps onto the target one. Bilinear, clamped at edges."""
    h, w = img.shape[:2]
    ys, xs = np.mgrid[0:size, 0:size]
    u, v = (xs + 0.5) / size, (ys + 0.5) / size
    k = src[2] / dst[2]
    su, sv = src[0] + (u - dst[0]) * k, src[1] + (v - dst[1]) * k
    x = np.clip(su * w - 0.5, 0, w - 1)
    y = np.clip(sv * h - 0.5, 0, h - 1)
    x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
    x1, y1 = np.minimum(x0 + 1, w - 1), np.minimum(y0 + 1, h - 1)
    fx, fy = (x - x0)[..., None], (y - y0)[..., None]
    return (img[y0, x0] * (1 - fx) * (1 - fy) + img[y0, x1] * fx * (1 - fy)
            + img[y1, x0] * (1 - fx) * fy + img[y1, x1] * fx * fy)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input")
    ap.add_argument("output")
    ap.add_argument("--source", default="auto", help="source iris layout CX,CY,R, or auto (default)")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--target", help="target iris layout CX,CY,R")
    g.add_argument("--target-like", help="an eye texture already in the target layout; its iris is detected")
    ap.add_argument("--size", type=int, default=512)
    ap.add_argument("--sclera", default="0.92,0.90,0.86", help="R,G,B under transparent parts, 0..1")
    args = ap.parse_args(argv)

    img = load_texture(args.input)
    if img.shape[2] == 4:
        sclera = np.array([float(v) for v in args.sclera.split(",")], np.float32)
        a = img[..., 3:4]
        img = img[..., :3] * a + sclera * (1 - a)
    src = parse_layout(args.source, img)
    dst = detect_iris(load_texture(args.target_like)) if args.target_like else parse_layout(args.target, img)
    print(f"  source iris {np.round(src, 4).tolist()}, target iris {np.round(dst, 4).tolist()}")
    save_texture(args.output, remap(img, src, dst, args.size))
    print(f"  wrote {args.output}")


if __name__ == "__main__":
    main()
