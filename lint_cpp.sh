#!/bin/bash

BUILD_DIR="bill_ws"
HEADER_FILTER="^$(pwd)/(src|include|interfaces)/"

if ! command -v run-clang-tidy &> /dev/null; then
    echo "run-clang-tidy not found"
    exit 1
fi

if [ ! -f "$BUILD_DIR/compile_commands.json" ]; then
    echo "compile_commands.json not found"
    exit 1
fi

echo "===== LINTING C++ ====="

FILES=$(find bill_ws/src \
  -regex '.*\.\(cpp\|hpp\|h\)' \
  -not -path "*/openni2_camera/*" \
  -not -path "*/ros2_asus_xtion/*" \
  -not -path "*/octomap_mapping/*" \
  -not -path "*/octomap/*" \
  -not -path "*/lslidar_driver/*" \
  -not -path "*/lslidar_msgs/*" \
  -not -path "*/rf2o_laser_odometry/*" \
  -not -path "*/twist_stamper/*")

run-clang-tidy -p "$BUILD_DIR" \
               -j $(nproc) \
               -header-filter="$HEADER_FILTER" \
               -quiet \
               $FILES

EXIT_CODE=$?

if [ $EXIT_CODE -eq 0 ]; then
    echo "===== DONE LINTING (PASSED) ====="
else
    echo "===== DONE LINTING (FAILED) ====="
fi

exit $EXIT_CODE