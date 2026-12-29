#!/usr/bin/env bash
set -euo pipefail

if [[ ${SCENE:-} != aerostack ]]; then
  echo "Start the aerostack scene before running its flight mission." >&2
  exit 2
fi
# AS2 service and action clients can wait indefinitely if the simulator stops.
exec flock --no-fork -n -E 75 /tmp/lab-pilot.lock timeout --signal=INT --kill-after=5s 120s python3 -u "$(dirname "$0")/mission.py"
