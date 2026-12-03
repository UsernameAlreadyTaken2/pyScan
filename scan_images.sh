#!/bin/bash
# Scan PHOTOS / images from the ADF in high quality: duplex, blank backs sorted out.
# Deliberately ignores $PYSCAN_OUT (that is paperless consume on the office Pi):
# output goes to $PYSCAN_PHOTO_OUT, default ~/Scans-Fotos.
USAGE='usage: scan_images.sh <name> [--dpi 600] [--quality 95] [--layout sides|single|sheets]
                     [--mode color|gray] [--out DIR] [--keep-blank]
  sides = one PDF per side (default; also keeps memory low at 600 dpi)'
DEFAULT_DPI=600 DEFAULT_QUALITY=95 DEFAULT_LAYOUT=sides DEFAULT_MODE=color
DEFAULT_OUT="${PYSCAN_PHOTO_OUT:-$HOME/Scans-Fotos}"
source "$(dirname "$(readlink -f "$0")")/scan_lib.sh"
