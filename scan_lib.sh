# Shared part of scan_docs.sh and scan_images.sh (sourced, not run directly).
# The calling script sets DEFAULT_DPI, DEFAULT_QUALITY, DEFAULT_LAYOUT, DEFAULT_MODE, DEFAULT_FORMAT,
# DEFAULT_CROP (yes|no), DEFAULT_OUT and USAGE.
# Scans the whole ADF stack duplex (both sides always; blank sides are sorted out afterwards)
# and hands the raw pages to pages.py.
set -euo pipefail
here="$(dirname "$(readlink -f "$0")")"

die() { echo "$(basename "$0"): $*" >&2; echo "$USAGE" >&2; exit 2; }

name="" dpi="$DEFAULT_DPI" quality="$DEFAULT_QUALITY" layout="$DEFAULT_LAYOUT" mode="$DEFAULT_MODE"
fmt="$DEFAULT_FORMAT" out="$DEFAULT_OUT" keep_blank="" crop="$DEFAULT_CROP"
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
    -h|--help)    echo "$USAGE"; exit 0 ;;
    -*)           die "unknown option $1" ;;
    *)            [ -z "$name" ] || die "only one name allowed (got '$name' and '$1')"; name="$1"; shift ;;
  esac
done
[ -n "$name" ]                                        || die "name missing"
[[ "$dpi" =~ ^[0-9]+$ ]] && [ "$dpi" -ge 50 ] && [ "$dpi" -le 600 ] || die "--dpi must be 50..600"
[[ "$quality" =~ ^[0-9]+$ ]] && [ "$quality" -ge 1 ] && [ "$quality" -le 100 ] || die "--quality must be 1..100"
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
python3 "$here/pages.py" --in "$tmp" --name "$name" --out "$out" --blank-out "$blank_out" \
  --layout "$layout" --mode "$mode" --dpi "$dpi" --quality "$quality" --format "$fmt" $keep_blank $([ "$crop" = yes ] && echo --crop)
