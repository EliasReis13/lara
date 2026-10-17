#!/usr/bin/env bash
# Static + runtime checks for sim_lara_nav stack.
# Usage (inside the bill container, after sourcing install/setup.bash):
#   ./scripts/validate_sim_lara_nav.sh           # static only
#   ./scripts/validate_sim_lara_nav.sh --runtime # also probe topics (sim must be up)

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
STATIC_ONLY=1
if [[ "${1:-}" == "--runtime" ]]; then
  STATIC_ONLY=0
fi

echo "== Static file checks =="
need=(
  "$ROOT/bill_ws/src/bill_bringup/bill_bringup/launch/sim_lara_nav.launch.py"
  "$ROOT/bill_ws/src/hardware/simulation/simulation_bringup/launch/simulate_bill.launch.py"
  "$ROOT/bill_ws/src/hardware/simulation/simulation_bringup/launch/gazebo.launch.py"
  "$ROOT/bill_ws/src/hardware/simulation/simulation_description/urdf/bill.gazebo"
  "$ROOT/bill_ws/src/hardware/navi_hardware/navi_bringup/config/mec_controllers.yaml"
  "$ROOT/bill_ws/src/mission_control/mission_control/locations.py"
)
for f in "${need[@]}"; do
  [[ -f "$f" ]] || { echo "MISSING: $f"; exit 1; }
  echo "OK $f"
done

# Configuração que faz o robô ANDAR: plugins Gazebo + bridges /cmd_vel+/odom
if ! grep -q 'gz-sim-mecanum-drive-system' \
  "$ROOT/bill_ws/src/hardware/simulation/simulation_description/urdf/bill.gazebo"; then
  echo "FAIL: bill.gazebo missing gz-sim-mecanum-drive-system (drive path)"
  exit 1
fi
echo "OK bill.gazebo has Gazebo mecanum drive plugin"

if ! grep -qE "'/cmd_vel@|\"/cmd_vel@" \
  "$ROOT/bill_ws/src/hardware/simulation/simulation_bringup/launch/gazebo.launch.py"; then
  echo "FAIL: gazebo.launch.py missing /cmd_vel bridge"
  exit 1
fi
if ! grep -qE "'/odom@|\"/odom@" \
  "$ROOT/bill_ws/src/hardware/simulation/simulation_bringup/launch/gazebo.launch.py"; then
  echo "FAIL: gazebo.launch.py missing /odom bridge"
  exit 1
fi
echo "OK gazebo bridge includes /cmd_vel and /odom"

if ! grep -q '~/tf_odometry:=/tf' \
  "$ROOT/bill_ws/src/hardware/simulation/simulation_bringup/launch/bill.launch.py"; then
  echo "FAIL: bill.launch.py missing ~/tf_odometry:=/tf remap (odom TF)"
  exit 1
fi
echo "OK bill.launch.py remaps ~/tf_odometry to /tf"

ROOT="$ROOT" python3 - <<'PY'
import os
import pathlib
import re
import sys

root = pathlib.Path(os.environ["ROOT"])
loc_src = (root / "bill_ws/src/mission_control/mission_control/locations.py").read_text()
alias_src = (
    root / "bill_ws/src/mission_control/mission_control/missions/lara_support.py"
).read_text()

keys = set()
# Formato antigo: 'name': Pose(...)
for line in loc_src.splitlines():
    line = line.strip()
    if line.startswith("'") and "': Pose(" in line:
        keys.add(line.split("'")[1])
# Formato atual: "name": (x, y, yaw, status) dentro de _SIM_DEFAULTS
in_defaults = False
for line in loc_src.splitlines():
    if "_SIM_DEFAULTS" in line and "=" in line:
        in_defaults = True
        continue
    if in_defaults:
        if line.strip().startswith("}"):
            break
        m = re.search(r'["\']([^"\']+)["\']\s*:', line)
        if m:
            keys.add(m.group(1))

start = alias_src.find("LOCATION_ALIASES")
block = alias_src[start : alias_src.find("}", start) + 1]
targets = set()
for line in block.splitlines():
    if ":" not in line or "'" not in line:
        continue
    left, right = line.split(":", 1)
    val = right.strip().rstrip(",").strip().strip("'\"")
    if val and not val.startswith("#"):
        targets.add(val)

missing = sorted(t for t in targets if t not in keys)
print("location keys:", sorted(keys))
print("alias targets:", sorted(targets))
if missing:
    print("FAIL missing location keys for aliases:", missing)
    sys.exit(1)
print("OK all LOCATION_ALIASES targets exist in locations.py")
PY

if [[ "$STATIC_ONLY" -eq 1 ]]; then
  echo
  echo "Static checks passed."
  echo "For runtime: start sim_lara_nav, then re-run with --runtime"
  exit 0
fi

echo
echo "== Runtime topic/TF checks (sim must already be running) =="
command -v ros2 >/dev/null || { echo "ros2 not on PATH; source install/setup.bash"; exit 1; }

ros2 topic list | grep -qx /clock || { echo "FAIL: /clock missing"; exit 1; }
ros2 topic list | grep -qx /scan || { echo "FAIL: /scan missing"; exit 1; }
echo "OK /clock and /scan present"

ros2 node list --no-daemon --spin-time 3 | grep -qx /go_to_location_node \
  || { echo "FAIL: go_to_location_node not running (check launch log for crash)"; exit 1; }
echo "OK go_to_location_node running"

timeout 8 ros2 run tf2_ros tf2_echo map base_footprint 2>&1 | head -20 \
  || { echo "FAIL: no TF map -> base_footprint"; exit 1; }
echo "OK tf map -> base_footprint"

echo "Runtime checks passed."
