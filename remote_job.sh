#!/bin/bash
# NOTEBOOK side of the OCR offload: forced command for the Pi's key in ~/.ssh/authorized_keys
#   restrict,command="/home/<user>/pyScan/remote_job.sh" ssh-ed25519 AAAA... pyscan@pi
# scan_lib.sh on the Pi pipes the finished PDFs (tar) on stdin; SSH_ORIGINAL_COMMAND is the name of
# its tmp folder. Every PDF gets a text layer (ocrmypdf, German) and is PUSHED back to the Pi
# (receive_job.sh there) with the notebook's key ~/.ssh/pyscan_push, so paperless can skip its own
# slow OCR. Exit 0 = OCR'd files delivered; anything else and the Pi sends its files as they are.
set -euo pipefail
die() { echo "remote_job: $*" >&2; exit 2; }

# desktop notification for the logged-in user (sshd sessions have no D-Bus address of their own)
notify() {
  DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$(id -u)/bus" \
    timeout 5 notify-send -a pyScan -i scanner "$@" >/dev/null 2>&1 || true
}
avail_gb() { awk '/^MemAvailable:/ {printf "%.1f", $2/1048576}' /proc/meminfo; }

job="${SSH_ORIGINAL_COMMAND:-}"
# "prepare": the Pi saw the scanner appear - announce it and warn early if RAM is short
# (ocrmypdf on all cores wants ~2-3 GB; a running VM can eat that)
if [ "$job" = prepare ]; then
  ram=$(avail_gb)
  if awk -v r="$ram" 'BEGIN { exit !(r < 3) }'; then
    notify -u critical "Scanner ist an" "OCR-Notebook bereit, aber nur ${ram} GB RAM frei - VM/Programme schliessen?"
    echo "notebook ready, low RAM: ${ram} GB free"
  else
    notify "Scanner ist an" "OCR-Notebook bereit (${ram} GB RAM frei)"
    echo "notebook ready: ${ram} GB free"
  fi
  exit 0
fi
[[ "$job" =~ ^tmp\.[A-Za-z0-9]{6}$ ]] || die "bad job '$job'"
# push back to the Pi that called (its address as sshd saw it; user PYSCAN_PUSH_USER, default pi);
# PYSCAN_PUSH (user@host) overrides both, e.g. for tests
push="${PYSCAN_PUSH:-${PYSCAN_PUSH_USER:-pi}@${SSH_CLIENT%% *}}"

mkdir -p "$HOME/.cache/pyscan-jobs"
w=$(mktemp -d "$HOME/.cache/pyscan-jobs/job.XXXXXX")
trap 'rm -rf "$w"' EXIT
mkdir "$w/in" "$w/out"
tar -C "$w/in" -xf - --no-same-owner --no-same-permissions --wildcards '*.pdf'
shopt -s nullglob
files=("$w"/in/*.pdf)
[ ${#files[@]} -gt 0 ] || die "no PDFs received"

t0=$SECONDS
notify "Scan-OCR läuft" "${#files[@]} Dokument(e) vom Pi"
for f in "${files[@]}"; do
  # plain PDF output (no ghostscript PDF/A pass): images stay exactly as pages.py wrote them;
  # --rotate-pages turns upside-down/sideways pages upright, as paperless's own OCR does (same threshold 12)
  ocrmypdf -q -l deu --skip-text --rotate-pages --rotate-pages-threshold 12 --output-type pdf --jobs "$(nproc)" "$f" "$w/out/$(basename "$f")" \
    || { notify -u critical "Scan-OCR fehlgeschlagen" "$(basename "$f") - der Pi schickt die Datei ohne Notebook-OCR"; die "OCR failed for $(basename "$f")"; }
done
echo "notebook: OCR of ${#files[@]} file(s) in $((SECONDS - t0)) s, pushing to $push"
notify "Scan-OCR fertig" "${#files[@]} Dokument(e) in $((SECONDS - t0)) s, zurück an den Pi"

tar -C "$w" -cf - out | \
  ssh -F /dev/null -i "$HOME/.ssh/pyscan_push" -o IdentitiesOnly=yes -o BatchMode=yes \
      -o ConnectTimeout=5 -o ServerAliveInterval=5 -o ServerAliveCountMax=3 "$push" "$job"
