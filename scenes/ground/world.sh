#!/usr/bin/env bash
set -euo pipefail
exec python3 "$(dirname "$0")/worlds.py" "${1:?missing scene}" "${2:?missing world}"
