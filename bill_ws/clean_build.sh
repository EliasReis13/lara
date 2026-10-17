if [[ "${BASH_SOURCE[0]}" == "${0}" ]]; then
    echo "⚠️  Rode com: source clean_build.sh"
    exit 1
fi

rm -rf build/ install/ log/
colcon build
source install/setup.bash
