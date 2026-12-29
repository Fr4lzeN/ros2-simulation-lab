#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
exec python3 -m scenes.ground.worlds "${1:?missing scene}" "${2:?missing world}"
