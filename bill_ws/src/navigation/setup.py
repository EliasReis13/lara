from setuptools import find_packages, setup
import os
from glob import glob

package_name = 'navigation'

setup(
    name=package_name,
    version='0.0.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages',
            ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        (os.path.join('share', package_name, 'config'), glob('config/*.xml')),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='kaique',
    maintainer_email='kaiquewilliamsilva@gmail.com',
    description='TODO: Package description',
    license='TODO: License declaration',
    # tests_require=['pytest'],
    entry_points={
        'console_scripts': [
            'execute_spin = navigation.spin.execute_spin:main',
            'go_to_location = navigation.go_to_location.go_to_location:main',
            'oracle_nav = navigation.oracle_nav.oracle_nav:main',
            'spin_navigator = navigation.spin.spin_navigator:main',
            'execute_follow_person = navigation.follow_person.execute_follow_person:main',
            'test_follow_person = navigation.follow_person.test_follow_person:main',
            'go_to_person = navigation.go_to_person.go_to_person:main'
        ],
    },
)
