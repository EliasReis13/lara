if [[ "${BASH_SOURCE[0]}" == "${0}" ]]; then
    echo "⚠️  Rode com: source ros2_build.sh"
    exit 1
fi

colcon build
source install/setup.bash
