import os
from glob import glob

from setuptools import find_packages, setup

package_name = "mission_control"

setup(
    name=package_name,
    version="0.0.0",
    packages=find_packages(exclude=["test"]),
    data_files=[
        ("share/ament_index/resource_index/packages", ["resource/" + package_name]),
        ("share/" + package_name, [package_name + "/context/bill.txt"]),
        ("share/" + package_name, [package_name + "/context/goiania.txt"]),
        ("share/" + package_name, [package_name + "/context/vitoria.txt"]),
        ("share/" + package_name, [package_name + "/context/joaopessoa.txt"]),
        ("share/" + package_name, ["package.xml"]),
        (
            os.path.join("share", package_name, "config"),
            glob("config/*.yaml"),
        ),
    ],
    install_requires=["setuptools", "PyYAML"],
    zip_safe=True,
    maintainer="alan",
    maintainer_email="alanvan3791@gmail.com",
    description="TODO: Package description",
    license="TODO: License declaration",
    entry_points={
        "console_scripts": [
            "mission_control=mission_control.mission_control_node:main",
            "calibrate_locations=mission_control.calibrate_locations:main",
        ],
    },
)
