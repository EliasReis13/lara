"""Modulo setup.

Este modulo faz parte da implementacao do projeto LARA.
"""
from setuptools import setup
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
        ('share/' + package_name + '/data', glob('data/*.jsonl')),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='Elias Reis',
    maintainer_email='eliasreis1704@gmail.com',
    description='Nó de Interpretação Semântica LARA (TCC UNEB)',
    license='Apache License 2.0',
    entry_points={
        'console_scripts': [
            # 1. O Cérebro (Interpretador LLM)
            'interpretation_node = lara_nlp.lara_interpretation_node:main',
            
            # 2. O Avaliador (Bateria de 52 testes)
            'evaluator_node = lara_nlp.evaluator_lara:main',
            
            # 3. O Orquestrador (Ponte para o YASMIN)
            'orchestrator_node = lara_nlp.yasmin_orchestrator_node:main',
        ],
    },
)