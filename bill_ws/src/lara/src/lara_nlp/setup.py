"""Metadados e entry points do pacote ROS 2 ``lara_nlp`` (setuptools/ament).

Define console scripts para interpretação, avaliação e orquestração, e inclui
``package.xml``, recurso de índice e arquivos ``data/*.jsonl`` no install space.
"""
from glob import glob

from setuptools import setup, find_packages

package_name = 'lara_nlp'

setup(
    name=package_name,
    version='0.0.1',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages',
         ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        ('share/' + package_name + '/data', glob('data/*.jsonl')),
        ('share/' + package_name + '/launch', glob('launch/*.launch.py')),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='Elias Reis',
    maintainer_email='eliasreis1704@gmail.com',
    description='Nó de Interpretação Semântica LARA',
    license='Apache License 2.0',
    entry_points={
        'console_scripts': [
            'interpretation_node = lara_nlp.lara_interpretation_node:main',
            'evaluator_node = lara_nlp.evaluator_lara:main',
            'orchestrator_node = lara_nlp.yasmin_orchestrator_node:main',
            'yasmin_orchestrator_node = lara_nlp.yasmin_orchestrator_node:main',
            'pipeline_trace_echo = lara_nlp.pipeline_trace_echo:main',
            'behavior_tree_executor = lara_nlp.core.agente_bt:main',
            'validation_runner = lara_nlp.validation_runner:main',
            'metrics_collector = lara_nlp.metrics_collector:main',
            'metrics_report = lara_nlp.metrics_report:main',
            'sim_gateway = lara_nlp.sim_gateway:main',
        ],
    },
)
