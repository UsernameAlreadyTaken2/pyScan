# Shared part of scan_docs.sh and scan_images.sh (sourced, not run directly).
# The calling script sets DEFAULT_DPI, DEFAULT_QUALITY, DEFAULT_LAYOUT, DEFAULT_MODE, DEFAULT_FORMAT,
# DEFAULT_CROP (yes|no), DEFAULT_OUT and USAGE (optional: DEFAULT_GAMMA, DEFAULT_OCR).
# Scans the whole ADF stack duplex (both sides always; blank sides are sorted out afterwards)
# and hands the raw pages to pages.py.
# OCR offload: with PYSCAN_REMOTE (user@notebook) set and the notebook answering a ping, the finished
# PDFs go there for OCR (remote_job.sh) and come back with a text layer (receive_job.sh), so paperless
# skips its slow OCR. Notebook off/asleep/failing -> the PDFs go on unchanged, paperless OCRs them.
# Only for PDFs and only where the calling script sets DEFAULT_OCR=yes (documents, not photos).
# --share additionally copies the result to ${PYSCAN_SHARE_DIR:-~/Scans-share}/<name>/ and, when
# PYSCAN_NTFY_URL is set, pushes a link (${PYSCAN_SHARE_URL}/<name>/...) via ntfy.
set -euo pipefail
here="$(dirname "$(readlink -f "$0")")"

die() { echo "$(basename "$0"): $*" >&2; echo "$USAGE" >&2; exit 2; }

name="" dpi="$DEFAULT_DPI" quality="$DEFAULT_QUALITY" layout="$DEFAULT_LAYOUT" mode="$DEFAULT_MODE"
fmt="$DEFAULT_FORMAT" out="$DEFAULT_OUT" keep_blank="" crop="$DEFAULT_CROP" share="" ocr="${DEFAULT_OCR:-no}" gamma="${DEFAULT_GAMMA:-1.0}"
while [ $# -gt 0 ]; do
  case "$1" in
    --dpi)        dpi="${2:?}"; shift 2 ;;
    --quality)    quality="${2:?}"; shift 2 ;;
    --layout)     layout="${2:?}"; shift 2 ;;
    --mode)       mode="${2:?}"; shift 2 ;;
    --format)     fmt="${2:?}"; shift 2 ;;
    --out)        out="${2:?}"; shift 2 ;;
    --keep-blank) keep_blank="--keep-blank"; shift ;;
    --crop)       crop=yes; shift ;;
    --no-crop)    crop=no; shift ;;
    --share)      share=yes; shift ;;
    --gamma)      gamma="${2:?}"; shift 2 ;;
    --ocr)        ocr=yes; shift ;;
    --no-ocr)     ocr=no; shift ;;
    -h|--help)    echo "$USAGE"; exit 0 ;;
    -*)           die "unknown option $1" ;;
    *)            [ -z "$name" ] || die "only one name allowed (got '$name' and '$1')"; name="$1"; shift ;;
  esac
done
[ -n "$name" ]                                        || die "name missing"
[[ "$dpi" =~ ^[0-9]+$ ]] && [ "$dpi" -ge 50 ] && [ "$dpi" -le 600 ] || die "--dpi must be 50..600"
[[ "$quality" =~ ^[0-9]+$ ]] && [ "$quality" -ge 1 ] && [ "$quality" -le 100 ] || die "--quality must be 1..100"
[[ "$gamma" =~ ^[0-9](\.[0-9]+)?$ ]] && awk -v g="$gamma" 'BEGIN{exit !(g>=0.5 && g<=3)}' || die "--gamma must be 0.5..3 (1 = unchanged)"
case "$layout" in single|sheets|sides) ;; *) die "--layout must be single, sheets or sides" ;; esac
case "$fmt" in pdf) ;; jpg|png) [ "$layout" = sides ] || die "--format $fmt holds one page per file: needs --layout sides" ;;
  *) die "--format must be pdf, jpg or png" ;; esac
case "$mode" in color) sane_mode=Color ;; gray) sane_mode=Gray ;; *) die "--mode must be color or gray" ;; esac

blank_out="${PYSCAN_BLANK_OUT:-$HOME/Scans-blank}"
mkdir -p "$out" "$blank_out"
tmp=$(mktemp -d "$here/tmp.XXXXXX")
trap 'rm -rf "$tmp"' EXIT

# scanimage 1.2.x's own PDF writer garbles pages, so scan to PNM and let pages.py build the PDFs
scanimage --progress --format=pnm --source="ADF Duplex" --batch="$tmp/p%03d.pnm" \
  --page-width=210 --page-height=297 --resolution="$dpi" --mode="$sane_mode" || true   # non-zero when the ADF runs empty

# The feed is done. Everything after this (pages.py, notebook OCR, moving the files) runs in the
# background: main.py waits for this script, and it must poll the buttons again for the next batch.
# The background part owns $tmp now and removes it itself; its output still goes to the journal.
# (pyscan.service has KillMode=process, so switching the scanner off does not kill it either.)
trap - EXIT
(
trap 'rm -rf "$tmp"' EXIT
# pages.py writes into $tmp/out first: the share copy is made before the result reaches $out
# (paperless grabs files from its consume folder within seconds). Same filesystem -> mv is atomic.
mkdir "$tmp/out"
python3 "$here/pages.py" --in "$tmp" --name "$name" --out "$tmp/out" --blank-out "$blank_out" \
  --layout "$layout" --mode "$mode" --dpi "$dpi" --quality "$quality" --format "$fmt" --gamma "$gamma" $keep_blank \
  $([ "$crop" = yes ] && echo --crop)
shopt -s nullglob
files=("$tmp"/out/*)
[ ${#files[@]} -gt 0 ] || { echo "nothing kept (all sides blank)"; exit 0; }

remote="${PYSCAN_REMOTE:-}"
if [ "$ocr" = yes ] && [ "$fmt" = pdf ] && [ -n "$remote" ] && ping -c1 -W1 "${remote#*@}" >/dev/null 2>&1; then
  echo "notebook ${remote#*@} answers: OCR there"
  # the notebook pushes the OCR'd files into $tmp/remote/out (receive_job.sh) before this ssh returns
  if (cd "$tmp/out" && tar -cf - -- *.pdf) | \
       timeout 900 ssh -i "${PYSCAN_REMOTE_KEY:-$HOME/.ssh/pyscan_notebook}" -o IdentitiesOnly=yes \
         -o BatchMode=yes -o ConnectTimeout=3 -o ServerAliveInterval=5 -o ServerAliveCountMax=3 \
         "$remote" "$(basename "$tmp")" \
     && [ -e "$tmp/remote/.complete" ] \
     && [ "$(ls "$tmp"/remote/out/*.pdf 2>/dev/null | wc -l)" -eq ${#files[@]} ]; then
    mv -f "$tmp"/remote/out/*.pdf "$tmp/out/"
    echo "OCR'd ${#files[@]} file(s) on the notebook"
  else
    echo "notebook OCR failed: sending the files without text, paperless does the OCR" >&2
  fi
fi

if [ -n "$share" ]; then
  share_dir="${PYSCAN_SHARE_DIR:-$HOME/Scans-share}/$name"
  mkdir -p "$share_dir"
  cp "${files[@]}" "$share_dir/"
  echo "shared ${#files[@]} file(s) in $share_dir"
fi
for f in "${files[@]}"; do mv "$f" "$out/"; done
echo "moved ${#files[@]} file(s) to $out"

if [ -n "$share" ] && [ -n "${PYSCAN_NTFY_URL:-}" ]; then
  # the push opens the FIRST file directly; with several files a second button opens the folder
  base="${PYSCAN_SHARE_URL:-}/$name/"
  link="$base$(basename "${files[0]}")"
  actions="view, Anzeigen, $link"
  [ ${#files[@]} -gt 1 ] && actions="$actions; view, Alle ${#files[@]} Dateien, $base"
  curl -fsS -m 10 -o /dev/null \
    -H "Title: Scan $name" -H "Tags: page_facing_up" -H "Click: $link" \
    -H "Actions: $actions" \
    -d "${#files[@]} Datei(en) bereit: $link" "$PYSCAN_NTFY_URL" \
    && echo "ntfy sent: $link" || echo "ntfy failed (scan is saved anyway)" >&2
fi
) </dev/null &
