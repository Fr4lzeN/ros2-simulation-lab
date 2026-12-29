#!/usr/bin/env bash
# Start only trajectory drivers; the existing Gazebo scene stays running.
set -o pipefail
TEAM_SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
driver_pids=()

cleanup() {
  trap - EXIT INT TERM
  for driver_pid in "${driver_pids[@]}"; do
    # Background Python can inherit SIGINT=ignore before its handlers are ready.
    # SIGTERM stops it during startup, and uses graceful cleanup after startup.
    kill -TERM "$driver_pid" 2>/dev/null || true
  done
  for driver_pid in "${driver_pids[@]}"; do
    wait "$driver_pid" 2>/dev/null || true
  done
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

python3 "$TEAM_SCRIPT_DIR/trajectory_driver.py" \
  --robot rosbot --pattern rectangle --size 0.9 --laps 0 &
driver_pids+=("$!")
python3 "$TEAM_SCRIPT_DIR/trajectory_driver.py" \
  --robot leo --pattern figure8 --size 0.7 --laps 0 &
driver_pids+=("$!")
python3 "$TEAM_SCRIPT_DIR/trajectory_driver.py" \
  --robot x4 --pattern orbit3d --size 0.8 --height 1.2 --laps 0 &
driver_pids+=("$!")

for robot in andino x3; do
  python3 "$TEAM_SCRIPT_DIR/trajectory_driver.py" --robot "$robot" --laps 0 &
  driver_pids+=("$!")
done

echo "Ctrl+C остановит все пять маршрутов. Дроны останутся в воздухе."
# All routes are infinite: any unexpected child exit stops its companions.
# Polling also works with the older Bash used for offline tests on macOS.
while true; do
  for driver_pid in "${driver_pids[@]}"; do
    if ! kill -0 "$driver_pid" 2>/dev/null; then
      wait "$driver_pid"
      exit "$?"
    fi
  done
  sleep 0.1
done
