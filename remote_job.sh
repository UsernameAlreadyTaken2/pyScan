#!/bin/bash
# NOTEBOOK side of the OCR offload: forced command for the Pi's key in ~/.ssh/authorized_keys
#   restrict,command="/home/bo/pyScan/remote_job.sh" ssh-ed25519 AAAA... pyscan@office
# scan_lib.sh on the Pi pipes the finished PDFs (tar) on stdin; SSH_ORIGINAL_COMMAND is the name of
# its tmp folder. Every PDF gets a text layer (ocrmypdf, German) and is PUSHED back to the Pi
# (receive_job.sh there) with the notebook's key ~/.ssh/pyscan_push, so paperless can skip its own
# slow OCR. Exit 0 = OCR'd files delivered; anything else and the Pi sends its files as they are.
set -euo pipefail
die() { echo "remote_job: $*" >&2; exit 2; }

job="${SSH_ORIGINAL_COMMAND:-}"
[[ "$job" =~ ^tmp\.[A-Za-z0-9]{6}$ ]] || die "bad job '$job'"
# push back to the Pi that called (its address as sshd saw it); PYSCAN_PUSH overrides for tests
push="${PYSCAN_PUSH:-pi@${SSH_CLIENT%% *}}"

mkdir -p "$HOME/.cache/pyscan-jobs"
w=$(mktemp -d "$HOME/.cache/pyscan-jobs/job.XXXXXX")
trap 'rm -rf "$w"' EXIT
mkdir "$w/in" "$w/out"
tar -C "$w/in" -xf - --no-same-owner --no-same-permissions --wildcards '*.pdf'
shopt -s nullglob
files=("$w"/in/*.pdf)
[ ${#files[@]} -gt 0 ] || die "no PDFs received"

t0=$SECONDS
for f in "${files[@]}"; do
  # plain PDF output (no ghostscript PDF/A pass): images stay exactly as pages.py wrote them;
  # --rotate-pages turns upside-down/sideways pages upright, as paperless's own OCR does (same threshold 12)
  ocrmypdf -q -l deu --skip-text --rotate-pages --rotate-pages-threshold 12 --output-type pdf --jobs "$(nproc)" "$f" "$w/out/$(basename "$f")" \
    || die "OCR failed for $(basename "$f")"
done
echo "notebook: OCR of ${#files[@]} file(s) in $((SECONDS - t0)) s, pushing to $push"

tar -C "$w" -cf - out | \
  ssh -F /dev/null -i "$HOME/.ssh/pyscan_push" -o IdentitiesOnly=yes -o BatchMode=yes \
      -o ConnectTimeout=5 -o ServerAliveInterval=5 -o ServerAliveCountMax=3 "$push" "$job"
