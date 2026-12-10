#!/usr/bin/env python3
"""Turn the raw duplex scan of a stack (PNM files from scanimage --batch) into PDFs (or JPG/PNG images).

Shared by scan_docs.sh and scan_images.sh. The stack is loaded the normal way: face UP
(readable), page 1 on top. The fi-6130 pulls the BOTTOM sheet first and delivers per sheet
(reverse side, front side), all upside down. Reversing the whole sequence and rotating 180
degrees gives reading order: sheet 1 front, sheet 1 back, sheet 2 front, ...

Nearly blank sides (under 1% clearly dark pixels: empty backs, bare address sheets) go to
--blank-out as <name>_sideNNN.<ext> (NNN = position in reading order) unless --keep-blank.

Layouts:
  single  all kept sides in one <out>/<name>.pdf
  sheets  one PDF per SHEET (front + back), <name>_NNN.pdf; a blank back is left out
  sides   one file per kept side, <name>_NNN.<ext>

--format pdf (default), jpg or png; jpg/png hold one page each, so they need --layout sides.
--gamma brightens dark and mid tones of each kept side (> 1 brighter, 1 = unchanged) while white
stays white; scan_images.sh uses 1.3 so dark photos are not murky. Blank sides are never changed.
--crop trims each kept side to the paper (photos on the grey scanner backing); blank
sides are never cropped. Blank detection only looks at the paper, not at the backing.
"""
import argparse
import glob
import shutil
import sys

from PIL import Image, ImageChops, ImageFilter, ImageOps, ImageStat


def is_blank(im):
    # ignore a 5% border (shadows/edges); blank = under 1% clearly dark pixels
    # (real text pages measured 4.7-16.5%, a bare address sheet 0.37%)
    w, h = im.size
    g = ImageOps.grayscale(im).crop((w // 20, h // 20, w - w // 20, h - h // 20))
    return sum(g.histogram()[:160]) / (g.width * g.height) < 0.01


def find_paper(im):
    """Locate the sheet/photo on the scanner backing. The fi-6130 backing is GREY (~155), and the
    first ~25 rows are white padding. The backing colour is measured on the left/right edges;
    everything clearly different from it (darker photo or whiter paper) is paper. Works on a 1/8
    thumbnail with a median filter against dust. Returns the paper box in full-size pixels, or
    None when no backing is visible (paper fills the whole width, e.g. A4) or nothing is found."""
    f = 8
    small = im.convert("RGB").reduce(f)
    W, H = small.size
    sw = max(1, W // 50)
    edges = [small.crop((0, H // 10, sw, H * 9 // 10)), small.crop((W - sw, H // 10, W, H * 9 // 10))]
    meds = [ImageStat.Stat(e).median for e in edges]
    bg = tuple(round((a + b) / 2) for a, b in zip(*meds))
    if min(bg) >= 220:  # edges are white: paper covers the full width, no backing to compare with
        return None
    diff = ImageChops.difference(small, Image.new("RGB", small.size, bg))
    r, g, b = diff.split()
    mask = ImageChops.lighter(ImageChops.lighter(r, g), b).point(lambda v: 255 if v > 28 else 0)
    # white padding rows: the edge there is white instead of backing grey -> not paper
    edge_col = ImageOps.grayscale(small.crop((0, 0, sw, H))).resize((1, H))
    pad_rows = [y for y, v in enumerate(edge_col.getdata()) if v >= 235]
    if pad_rows:
        px = mask.load()
        for y in pad_rows:
            for x in range(W):
                px[x, y] = 0
    mask = mask.filter(ImageFilter.MedianFilter(5))
    box = mask.getbbox()
    if not box or (box[2] - box[0]) * (box[3] - box[1]) < 0.01 * W * H:
        return None
    x0, y0, x1, y1 = box
    return (x0 * f, y0 * f, min(im.width, x1 * f), min(im.height, y1 * f))


def crop_to_content(im, dpi):
    """Fallback when no backing is visible (find_paper() gave None): trim white around dark
    content (< 225) on a 1/8 thumbnail, median-filtered against dust."""
    f = 8
    small = ImageOps.grayscale(im).reduce(f)
    mask = small.point(lambda v: 255 if v < 225 else 0).filter(ImageFilter.MedianFilter(5))
    box = mask.getbbox()
    if not box:
        return im
    x0, y0, x1, y1 = box
    if (x1 - x0) * (y1 - y0) < 0.01 * small.width * small.height:
        return im
    m = max(1, round(dpi / 25.4))  # ~1 mm
    return im.crop((max(0, x0 * f - m), max(0, y0 * f - m),
                    min(im.width, x1 * f + m), min(im.height, y1 * f + m)))


def apply_gamma(im, gamma):
    """Lift dark/mid tones: out = 255 * (in/255) ** (1/gamma). Black and white stay put."""
    if gamma == 1.0:
        return im
    lut = [round(255 * (v / 255) ** (1 / gamma)) for v in range(256)]
    return im.point(lut * len(im.getbands()))


def save_pdf(images, tmp, target, dpi, quality):
    # write in the temp dir first, then move: the consume folder never sees half a file
    part = f"{tmp}/part.pdf"
    images[0].save(part, save_all=True, append_images=images[1:], resolution=dpi, quality=quality)
    shutil.move(part, target)


def save_page(im, tmp, target_base, fmt, dpi, quality):
    """One page as <target_base>.<fmt>."""
    if fmt == "pdf":
        return save_pdf([im], tmp, f"{target_base}.pdf", dpi, quality)
    part = f"{tmp}/part.{fmt}"
    if fmt == "jpg":
        im.save(part, "JPEG", quality=quality, dpi=(dpi, dpi), subsampling=0 if quality >= 90 else -1)
    else:
        im.save(part, "PNG", dpi=(dpi, dpi), optimize=True)
    shutil.move(part, f"{target_base}.{fmt}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--in", dest="tmp", required=True, help="folder with p*.pnm from scanimage")
    ap.add_argument("--name", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--blank-out", required=True)
    ap.add_argument("--layout", choices=["single", "sheets", "sides"], required=True)
    ap.add_argument("--mode", choices=["color", "gray"], required=True)
    ap.add_argument("--dpi", type=int, required=True)
    ap.add_argument("--quality", type=int, required=True)
    ap.add_argument("--format", choices=["pdf", "jpg", "png"], default="pdf")
    ap.add_argument("--keep-blank", action="store_true")
    ap.add_argument("--crop", action="store_true", help="trim each kept side to its content")
    ap.add_argument("--gamma", type=float, default=1.0, help="> 1 brightens dark/mid tones (photos: 1.3)")
    a = ap.parse_args()
    if a.format != "pdf" and a.layout != "sides":
        ap.error(f"--format {a.format} holds one page per file: needs --layout sides")

    files = sorted(glob.glob(a.tmp + "/p*.pnm"))
    if not files:
        sys.exit("nothing scanned")
    order = files[::-1]  # bottom sheet came first: back to front
    pil_mode = "L" if a.mode == "gray" else "RGB"

    kept, sheets, skipped = [], {}, 0
    for pos, f in enumerate(order, 1):
        im = Image.open(f).convert(pil_mode).rotate(180)
        paper = find_paper(im)  # None: no grey backing visible (paper fills the width)
        if not a.keep_blank and is_blank(im.crop(paper) if paper else im):
            skipped += 1
            save_page(im, a.tmp, f"{a.blank_out}/{a.name}_side{pos:03d}", a.format, a.dpi, a.quality)
            continue
        if a.crop:
            im = im.crop(paper) if paper else crop_to_content(im, a.dpi)
        im = apply_gamma(im, a.gamma)
        if a.layout == "sides":  # write right away: keeps memory low at high dpi
            kept.append(None)
            save_page(im, a.tmp, f"{a.out}/{a.name}_{len(kept):03d}", a.format, a.dpi, a.quality)
        elif a.layout == "sheets":
            sheets.setdefault((pos + 1) // 2, []).append(im)
        else:
            kept.append(im)

    if a.layout == "sheets":
        for k, s in enumerate(sorted(sheets), 1):
            save_pdf(sheets[s], a.tmp, f"{a.out}/{a.name}_{k:03d}.pdf", a.dpi, a.quality)
        print(f"saved {len(sheets)} sheet(s) as {a.name}_NNN.pdf in {a.out}, {skipped} blank side(s) to {a.blank_out}")
    elif a.layout == "single":
        if kept:
            save_pdf(kept, a.tmp, f"{a.out}/{a.name}.pdf", a.dpi, a.quality)
        print(f"saved {len(kept)} side(s) in {a.out}/{a.name}.pdf, {skipped} blank side(s) to {a.blank_out}")
    else:
        print(f"saved {len(kept)} side(s) as {a.name}_NNN.{a.format} in {a.out}, {skipped} blank side(s) to {a.blank_out}")


if __name__ == "__main__":
    main()
