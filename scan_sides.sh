#!/bin/bash
# Bulk DUPLEX scan (color or gray) of a stack; every SIDE becomes its own PDF (default) or all go into one PDF ('single').
# Paper loaded face UP (readable, facing the operator) like scan_back.sh, so both sides arrive
# upside down -> rotated 180 degrees. In "ADF Duplex" the fi-6130 delivers the front-sensor side
# (= the sheet's REVERSE side here) first, so each pair is swapped to give reading order:
# <name>_001 = sheet 1 front, _002 = sheet 1 back, _003 = sheet 2 front, ...
# Nearly blank sides (under 1% clearly dark pixels: empty backs, bare address sheets) go to
# ${PYSCAN_BLANK_OUT:-~/Scans-blank}/<name>_sideNNN.pdf (NNN = position in the scanned stack)
# instead of the main folder; set PYSCAN_KEEP_BLANK=1 to treat every side as normal.
# Usage: scan_sides.sh <name> [dpi=200] [jpeg-quality=70] [sides|sheets|single|single-reverse] [Color|Gray]
#   'sheets': one PDF per SHEET (front + back), <name>_NNN.pdf; a blank back is left out (1-page PDF)
#   -> ${PYSCAN_OUT:-~/Scans}/<name>_NNN.pdf, or with 'single' all kept sides in one <name>.pdf
#   'single-reverse': one PDF, stack loaded with page 1 at the BOTTOM (scanned last): the whole
#   scanned side sequence is reversed, so the last ADF-back side becomes page 1.
set -euo pipefail
dest="${PYSCAN_OUT:-$HOME/Scans}"; mkdir -p "$dest"
blankdest="${PYSCAN_BLANK_OUT:-$HOME/Scans-blank}"; mkdir -p "$blankdest"
dpi="${2:-200}"; quality="${3:-70}"; layout="${4:-sides}"; mode="${5:-Color}"
tmp=$(mktemp -d "$(dirname "$(readlink -f "$0")")/tmp.XXXXXX")
trap 'rm -rf "$tmp"' EXIT
scanimage --progress --format=pnm --source="ADF Duplex" --batch="$tmp/p%03d.pnm" \
  --page-width=210 --page-height=297 --resolution="$dpi" --mode="$mode" || true   # non-zero when the ADF runs empty
ls "$tmp"/p*.pnm >/dev/null 2>&1 || { echo "nothing scanned"; exit 1; }
python3 - "$tmp" "$dest" "$1" "$dpi" "$quality" "${PYSCAN_KEEP_BLANK:-0}" "$blankdest" "$layout" "$mode" <<'PY'
import sys, glob, os, shutil
from PIL import Image, ImageOps
tmp, dest, name, dpi, q, keep_blank = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5]), sys.argv[6] == "1"
blankdest = sys.argv[7]
single = sys.argv[8] in ("single", "single-reverse")
sheets = sys.argv[8] == "sheets"
sheet_pages = {}   # sheet number -> kept images
reverse = sys.argv[8] == "single-reverse"
color = "L" if sys.argv[9] == "Gray" else "RGB"
kept = []
files = sorted(glob.glob(tmp + "/p*.pnm"))
order = []
if reverse:                                 # page 1 was scanned last: reverse the whole sequence
    order = files[::-1]
else:
    for i in range(0, len(files), 2):       # swap each (reverse, front) pair -> (front, reverse)
        order += files[i:i + 2][::-1]

def blank(im):
    # ignore a 5% border (shadows/edges); blank = under 1% clearly dark pixels
    # (real text pages measured 4.7-16.5%, a bare address sheet 0.37%)
    w, h = im.size
    g = ImageOps.grayscale(im).crop((w // 20, h // 20, w - w // 20, h - h // 20))
    hist = g.histogram()
    return sum(hist[:160]) / (g.width * g.height) < 0.01

n = skipped = 0
for pos, f in enumerate(order, 1):
    im = Image.open(f).convert(color)
    if not keep_blank and blank(im):
        skipped += 1
        part = f"{tmp}/blank_{pos:03d}.pdf"
        im.rotate(180).save(part, resolution=dpi, quality=q)
        shutil.move(part, f"{blankdest}/{name}_side{pos:03d}.pdf")   # atomic on the same filesystem, copy otherwise
        continue
    n += 1
    if sheets:
        sheet_pages.setdefault((pos + 1) // 2, []).append(im.rotate(180))
        continue
    if single:
        kept.append(im.rotate(180))
        continue
    part = f"{tmp}/{name}_{n:03d}.pdf"
    im.rotate(180).save(part, resolution=dpi, quality=q)
    shutil.move(part, f"{dest}/{name}_{n:03d}.pdf")   # same filesystem: atomic
if sheets:
    for k, sheet in enumerate(sheet_pages[s] for s in sorted(sheet_pages)):
        part = f"{tmp}/{name}_{k + 1:03d}.pdf"
        sheet[0].save(part, save_all=True, append_images=sheet[1:], resolution=dpi, quality=q)
        shutil.move(part, f"{dest}/{name}_{k + 1:03d}.pdf")
    print(f"saved {len(sheet_pages)} sheet(s) as {name}_NNN.pdf ({n} side(s)), {skipped} blank side(s) to {blankdest}")
elif single:
    if kept:
        part = f"{tmp}/{name}.pdf"
        kept[0].save(part, save_all=True, append_images=kept[1:], resolution=dpi, quality=q)
        shutil.move(part, f"{dest}/{name}.pdf")
    print(f"saved {n} side(s) in {name}.pdf, {skipped} blank side(s) to {blankdest}")
else:
    print(f"saved {n} side(s) as {name}_NNN.pdf, {skipped} blank side(s) to {blankdest}")
PY
