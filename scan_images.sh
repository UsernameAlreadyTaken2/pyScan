#!/bin/bash
# Scan PHOTOS / images from the ADF in high quality: duplex, blank backs sorted out,
# one JPG per side by default (--format png for lossless, pdf for PDFs), each trimmed to the
# photo itself (white scanner backing cut away; --no-crop keeps the full page).
# Deliberately ignores $PYSCAN_OUT (that is paperless consume on the office Pi):
# output goes to $PYSCAN_PHOTO_OUT, default ~/Scans-Fotos.
USAGE='usage: scan_images.sh <name> [--dpi 600] [--quality 95] [--layout sides|single|sheets]
                     [--mode color|gray] [--format jpg|png|pdf] [--out DIR] [--keep-blank] [--no-crop] [--share] [--gamma 1.3]
  sides = one file per side (default; also keeps memory low at 600 dpi); jpg/png need sides'
DEFAULT_DPI=600 DEFAULT_QUALITY=95 DEFAULT_LAYOUT=sides DEFAULT_MODE=color DEFAULT_FORMAT=jpg DEFAULT_GAMMA=1.3 DEFAULT_OCR=no DEFAULT_CROP=yes
DEFAULT_OUT="${PYSCAN_PHOTO_OUT:-$HOME/Scans-Fotos}"
source "$(dirname "$(readlink -f "$0")")/scan_lib.sh"
