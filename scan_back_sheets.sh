#!/bin/bash
# Like scan_back.sh (paper face UP, readable, simplex via "ADF Back", rotated 180 degrees),
# but every SHEET of the stack becomes its own PDF.
# Usage: scan_back_sheets.sh <name>  -> ${PYSCAN_OUT:-$HOME/Scans}/<name>_001.pdf, _002.pdf, ...
# Note: scanimage 1.1.1 writes ALL pages into one PDF even with %d in --batch, so the stack is
# scanned into one file and Ghostscript splits it (%03d output = one file per page) and rotates.
set -euo pipefail
dest="${PYSCAN_OUT:-$HOME/Scans}"; mkdir -p "$dest"
tmp=$(mktemp -d "$(dirname "$(readlink -f "$0")")/tmp.XXXXXX")
trap 'rm -rf "$tmp"' EXIT
scanimage --progress --format=pdf --source="ADF Back" --batch="$tmp/scan.pdf" \
  --page-width=210 --page-height=297 --resolution=300 --mode=Gray || true   # non-zero when the ADF runs empty
[ -s "$tmp/scan.pdf" ] || { echo "nothing scanned"; exit 1; }
mkdir "$tmp/out"
gs -q -o "$tmp/out/p%03d.pdf" -sDEVICE=pdfwrite -dAutoRotatePages=/None \
  -c "<</Orientation 2>> setpagedevice" -f "$tmp/scan.pdf"
n=0
for f in "$tmp"/out/p*.pdf; do
  n=$((n + 1))
  mv "$f" "$dest/$(printf '%s_%03d.pdf' "$1" "$n")"   # same filesystem: atomic for paperless
done
echo "saved $n file(s) as $1_NNN.pdf"
