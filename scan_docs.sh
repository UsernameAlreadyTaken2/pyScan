#!/bin/bash
# Scan DOCUMENTS from the ADF: duplex, blank sides sorted out, PDFs to $PYSCAN_OUT
# (on the office Pi: paperless consume; default ~/Scans).
# Load the stack face up (readable), page 1 on top.
USAGE='usage: scan_docs.sh <name> [--dpi 300] [--quality 85] [--layout single|sheets|sides]
                   [--mode color|gray] [--format pdf|jpg|png] [--out DIR] [--keep-blank] [--crop] [--share] [--no-ocr] [--gamma 1.0]
  single = one PDF, sheets = one PDF per sheet, sides = one file per side (jpg/png: sides only)'
DEFAULT_DPI=300 DEFAULT_QUALITY=85 DEFAULT_LAYOUT=single DEFAULT_MODE=color DEFAULT_FORMAT=pdf DEFAULT_GAMMA=1.0 DEFAULT_OCR=yes DEFAULT_CROP=no
DEFAULT_OUT="${PYSCAN_OUT:-$HOME/Scans}"
source "$(dirname "$(readlink -f "$0")")/scan_lib.sh"
