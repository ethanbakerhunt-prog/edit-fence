#!/bin/zsh
set -e
set -o pipefail
cd "${0:A:h}"
log=$(mktemp "${TMPDIR:-/tmp}/edit-fence-run.XXXXXX")
echo "Local test log: $log"
{
  python3 verify.py &&
  python3 preview.py --background &&
  python3 preview.py
} 2>&1 | tee "$log"
