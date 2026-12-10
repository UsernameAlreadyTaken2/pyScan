#!/bin/bash
# PI side of the OCR offload: forced command for the notebook's push key in ~/.ssh/authorized_keys
#   restrict,command="/home/<user>/pyScan/receive_job.sh" ssh-ed25519 AAAA... pyscan-push@notebook
# Takes the OCR'd PDFs (tar of out/) from remote_job.sh on stdin and unpacks them into
# <tmp>/remote/ of the waiting scan_lib.sh; the name of that tmp folder is the only argument.
set -euo pipefail
here="$(dirname "$(readlink -f "$0")")"
job="${SSH_ORIGINAL_COMMAND:-}"
[[ "$job" =~ ^tmp\.[A-Za-z0-9]{6}$ ]] && [ -d "$here/$job" ] || { echo "receive_job: bad job '$job'" >&2; exit 2; }
dest="$here/$job/remote"
rm -rf "$dest"
mkdir "$dest"
tar -C "$dest" -xf - --no-same-owner --no-same-permissions --wildcards 'out/*.pdf'
touch "$dest/.complete"
