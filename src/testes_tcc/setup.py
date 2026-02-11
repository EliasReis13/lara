from setuptools import find_packages, setup

package_name = 'testes_tcc'

setup(
    name=package_name,
    version='0.0.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages',
            ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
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
            'yasmin_test = testes_tcc.teste_yasmin:main',
            'bt_test = testes_tcc.teste_bt:main',
            'yasmin_llm = testes_tcc.yasmin_llm:main',
            'bt_json = testes_tcc.bt_json_loader:main',
        ],
    },
    
)
