#!/bin/bash
set -eu
if [[ "$1" != "$SCENE" ]]; then
    echo "Expected a running $1 scene, got $SCENE" >&2
    exit 2
fi
case "$1" in
    aerostack) exec bash /lab/scenes/aerostack/mission.sh ;;
    team) exec flock --no-fork -n -E 75 /tmp/lab-pilot.lock bash /lab/scripts/trajectories/run_demo.sh ;;
    *) exit 2 ;;
esac
