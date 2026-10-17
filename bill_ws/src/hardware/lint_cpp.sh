#!/bin/bash

# Resolve paths relative to this script's location (repo root = hardware/)
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HOST_BUILD_DIR="$(realpath "$SCRIPT_DIR/../../build")"

DOCKER_CONTAINER="bill_b26fe"

# ── Check pre-requisites ─────────────────────────────────────────────────────

if ! command -v docker &> /dev/null; then
    echo "docker not found — skipping clang-tidy"
    exit 0
fi

if ! docker inspect "$DOCKER_CONTAINER" --format '{{.State.Running}}' 2>/dev/null | grep -q "true"; then
    echo "Container '$DOCKER_CONTAINER' is not running — skipping clang-tidy"
    echo "Start it first: docker start $DOCKER_CONTAINER"
    exit 0
fi

# ── Resolve container-side paths ─────────────────────────────────────────────

# Read the workspace root from compile_commands.json (as recorded inside Docker)
HOST_COMPILE_COMMANDS="$HOST_BUILD_DIR/compile_commands.json"

if [ ! -f "$HOST_COMPILE_COMMANDS" ]; then
    echo "compile_commands.json not found — skipping clang-tidy"
    echo "Run inside Docker: colcon build --cmake-args -DCMAKE_EXPORT_COMPILE_COMMANDS=ON"
    exit 0
fi

# The container's workspace root is the prefix before /src or /build in compile_commands.json
CONTAINER_WS_ROOT=$(python3 -c "
import json
with open('$HOST_COMPILE_COMMANDS') as f:
    db = json.load(f)
if db:
    p = db[0].get('file', '')
    # strip everything from /src/ onwards
    import re
    m = re.match(r'(.*?/bill_ws)', p)
    if m:
        print(m.group(1))
" 2>/dev/null)

if [ -z "$CONTAINER_WS_ROOT" ]; then
    echo "Could not determine container workspace root from compile_commands.json"
    exit 1
fi

# The container's repo root (hardware/) = workspace_root/src/hardware
CONTAINER_REPO_ROOT="${CONTAINER_WS_ROOT}/src/hardware"
CONTAINER_BUILD_DIR="${CONTAINER_WS_ROOT}/build"
CONTAINER_HEADER_FILTER="^${CONTAINER_REPO_ROOT}/"

echo "Container workspace: $CONTAINER_WS_ROOT"

# ── Build file list (using host paths, then translate to container paths) ─────

HOST_FILES=$(find "$SCRIPT_DIR" \
  -regex '.*\.\(cpp\|hpp\|h\)' \
  -not -path "*/openni2_camera/*" \
  -not -path "*/ros2_asus_xtion/*" \
  -not -path "*/octomap_mapping/*" \
  -not -path "*/octomap/*" \
  -not -path "*/lslidar_driver/*" \
  -not -path "*/lslidar_msgs/*" \
  -not -path "*/rf2o_laser_odometry/*" \
  -not -path "*/twist_stamper/*")

# Translate host paths → container paths, and convert to space-separated for bash -c
CONTAINER_FILES=$(echo "$HOST_FILES" | sed "s|${SCRIPT_DIR}|${CONTAINER_REPO_ROOT}|g" | tr '\n' ' ')

echo "===== LINTING C++ ====="

docker exec "$DOCKER_CONTAINER" bash -c "
    # Procura qualquer binário run-clang-tidy, ordena pela versão e seleciona o mais alto
    CLANG_TIDY_BIN=\$(ls /usr/bin/run-clang-tidy* /usr/local/bin/run-clang-tidy* 2>/dev/null | sort -rV | head -n 1)
    
    if [ -z \"\$CLANG_TIDY_BIN\" ]; then
        echo 'Erro: run-clang-tidy não encontrado dentro do container.'
        exit 127
    fi
    
    echo \"Usando binário: \$CLANG_TIDY_BIN\"
    
    \$CLANG_TIDY_BIN -p='${CONTAINER_BUILD_DIR}' -j\$(nproc) -header-filter='${CONTAINER_HEADER_FILTER}' -quiet ${CONTAINER_FILES}
"

EXIT_CODE=$?

if [ $EXIT_CODE -eq 0 ]; then
    echo "===== DONE LINTING (PASSED) ====="
else
    echo "===== DONE LINTING (FAILED) ====="
fi

exit $EXIT_CODE