from setuptools import find_packages, setup

package_name = 'hri'

setup(
    name='hri',
    version='0.0.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages',
            ['resource/' + 'hri']),
        ('share/' + 'hri', ['package.xml']),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='root',
    maintainer_email='root@todo.todo',
    description='TODO: Package description',
    license='TODO: License declaration',
    extras_require={
        'test': [
            'pytest',
        ],
    },
    entry_points={
        'console_scripts': [
            'mouth_node = hri:main',
            'camera_base_node = hri.camera_base.camera_base:main',
            'test_camera_base = hri.camera_base.test_camera_base:main',
        ],
    },
)
