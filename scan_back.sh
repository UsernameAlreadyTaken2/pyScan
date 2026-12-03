#!/bin/bash
# Simplex scan for paper loaded face UP (readable, facing the operator):
# the printed side then passes the BACK sensor and enters bottom edge first,
# so scan "ADF Back" and rotate the pages 180 degrees.
# scanimage 1.2.x's built-in PDF writer garbles pages (image repeated side by side),
# so scan to PNM files and let Pillow build the PDF (JPEG-compressed).
# Usage: scan_back.sh <name> [dpi=300] [jpeg-quality=85] [Color|Gray] [single|sheets]
#   single (default): all pages in ${PYSCAN_OUT:-~/Scans}/<name>.pdf
#   sheets:           every sheet its own PDF, <name>_001.pdf, <name>_002.pdf, ...
set -euo pipefail
dest="${PYSCAN_OUT:-$HOME/Scans}"; mkdir -p "$dest"
dpi="${2:-300}"; quality="${3:-85}"; mode="${4:-Color}"; layout="${5:-single}"
tmp=$(mktemp -d "$(dirname "$(readlink -f "$0")")/tmp.XXXXXX")
trap 'rm -rf "$tmp"' EXIT
scanimage --progress --format=pnm --source="ADF Back" --batch="$tmp/p%03d.pnm" \
  --page-width=210 --page-height=297 --resolution="$dpi" --mode="$mode" || true   # non-zero when the ADF runs empty
ls "$tmp"/p*.pnm >/dev/null 2>&1 || { echo "nothing scanned"; exit 1; }
python3 - "$tmp" "$dest" "$1" "$dpi" "$quality" "$mode" "$layout" <<'PY'
import sys, glob, os, shutil
from PIL import Image
tmp, dest, name, dpi, q, mode, layout = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5]), sys.argv[6], sys.argv[7]
pages = [Image.open(f).convert("L" if mode == "Gray" else "RGB").rotate(180)
         for f in sorted(glob.glob(tmp + "/p*.pnm"))]
if layout == "sheets":
    for n, im in enumerate(pages, 1):
        part = f"{tmp}/{name}_{n:03d}.pdf"
        im.save(part, resolution=dpi, quality=q)
        shutil.move(part, f"{dest}/{name}_{n:03d}.pdf")   # same filesystem: atomic
    print(f"saved {len(pages)} file(s) as {name}_NNN.pdf")
else:
    part = f"{tmp}/{name}.pdf"
    pages[0].save(part, save_all=True, append_images=pages[1:], resolution=dpi, quality=q)
    shutil.move(part, f"{dest}/{name}.pdf")
    print(f"saved {dest}/{name}.pdf ({len(pages)} page(s))")
PY
