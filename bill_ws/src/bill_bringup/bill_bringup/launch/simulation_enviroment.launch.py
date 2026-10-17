import os

from ament_index_python import get_package_share_directory
from launch import LaunchDescription
from launch.actions import IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch_xml.launch_description_sources import XMLLaunchDescriptionSource


def generate_launch_description():
    # 1. Configuração do use_sim_time
    # Isso garante que todos os nós usem o relógio do Gazebo
    # use_sim_time = {"use_sim_time": True}

    # 2. Octomap Launch
    octomap_launch = IncludeLaunchDescription(
        XMLLaunchDescriptionSource(os.path.join(get_package_share_directory("octomap_server"), "launch", "octomap_mapping.launch.xml")), launch_arguments={"is_gazebo": "true"}.items()
    )

    # 3. Simulation Launch
    simulation_launch = IncludeLaunchDescription(PythonLaunchDescriptionSource(os.path.join(get_package_share_directory("simulation_bringup"), "launch", "simulate_bill.launch.py")))

    # 4. RViz Launch
    rviz_launch = IncludeLaunchDescription(PythonLaunchDescriptionSource(os.path.join(get_package_share_directory("simulation_bringup"), "launch", "rviz_visualize_sim.launch.py")))

    # Retorna a descrição do launch com todos os processos
    return LaunchDescription([simulation_launch, rviz_launch, octomap_launch])
