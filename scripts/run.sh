#!/usr/bin/env bash
# Ein Durchlauf: neue Clips suchen, schneiden, ablegen. Log: data/clipper.log
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
if [ -f .env ]; then set -a; source .env; set +a; fi
mkdir -p data
.venv/bin/python -m clipper "${@:-run}" 2>&1 | tee -a data/clipper.log
