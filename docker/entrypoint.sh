#!/bin/bash
set -eo pipefail
source /lab/docker/env.sh
if [[ "$#" -gt 0 ]]; then exec "$@"; fi
exec python3 -u /lab/scripts/start.py
