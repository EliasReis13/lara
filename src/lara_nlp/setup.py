from setuptools import setup
import os
from glob import glob

package_name = 'lara_nlp'

setup(
    name=package_name,
    version='0.0.1',
    packages=[package_name],
    data_files=[
        ('share/ament_index/resource_index/packages',
            ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='Elias Reis',
    maintainer_email='elias@uneb.br',
    description='Nó de Interpretação e Avaliador LARA (TCC UNEB)',
    license='Apache License 2.0',
    tests_require=['pytest'],
    entry_points={
        'console_scripts': [
            'interpretation_node = lara_nlp.lara_interpretation_node:main',
            'evaluator_node = lara_nlp.evaluator_lara:main',
        ],
    },
)
