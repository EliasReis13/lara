import os 
from ament_index_python import get_package_share_directory 
from launch import LaunchDescription
from launch.actions import IncludeLaunchDescription 
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch_xml.launch_description_sources import XMLLaunchDescriptionSource

def generate_launch_description():

    asus_launch = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(
                get_package_share_directory('asus_xtion'), 
                "launch", "asus_xtion.launch.py"
            )
        )
    )

    keepout_launch = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(
                get_package_share_directory('navi_bringup'),
                'launch', 'keepout_bringup.launch.py'
            )
        )
    )

    return LaunchDescription([
        asus_launch,
        keepout_launch
    ])