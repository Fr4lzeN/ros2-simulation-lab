#!/usr/bin/env bash
set -euo pipefail

case "${WORLD:-default}" in
  default) export WORLD=drone_valley ;;
  empty|drone_valley) ;;
  *) echo "Unsupported Aerostack2 world: $WORLD" >&2; exit 2 ;;
esac
case "$MODE" in
  web|native|headless) ;;
  *) echo "Unsupported display mode: $MODE" >&2; exit 2 ;;
esac

dir="$(dirname "$0")"
assets="$(ros2 pkg prefix --share as2_gazebo_assets)"
export IGN_GAZEBO_RESOURCE_PATH="$assets/models${IGN_GAZEBO_RESOURCE_PATH:+:$IGN_GAZEBO_RESOURCE_PATH}"
export GZ_SIM_RESOURCE_PATH="$assets/models${GZ_SIM_RESOURCE_PATH:+:$GZ_SIM_RESOURCE_PATH}"

python3 "$assets/scripts/jinja_gen.py" \
  "$assets/models/quadrotor_base/quadrotor_base.sdf.jinja" "$assets/models" \
  --namespace drone0 --enable_velocity_control --output-file /tmp/as2-model.sdf
python3 "$dir/prepare_world.py" "/lab/worlds/$WORLD.sdf" /tmp/as2-model.sdf /tmp/as2-world.sdf
exec python3 "$dir/scene.launch.py" "$@"
