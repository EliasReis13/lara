from setuptools import find_packages, setup
import os
from glob import glob

package_name = 'testes_tcc'

setup(
    name=package_name,
    version='0.0.0',
    packages=[package_name, f'{package_name}.robocupathome_generator'],
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        # Garante a instalação dos arquivos de dados para o gerador
        (os.path.join('lib', package_name, 'data/names'), glob('testes_tcc/data/names/*.md')),
        (os.path.join('lib', package_name, 'data/maps'), glob('testes_tcc/data/maps/*.md')),
        (os.path.join('lib', package_name, 'data/objects'), glob('testes_tcc/data/objects/*.md')),
    ],
    install_requires=['setuptools', 'qrcode', 'pillow'],
    zip_safe=True,
    maintainer='Elias',
    description='Benchmark RoboCup para o BILL',
    license='TODO: License declaration',
    extras_require={
        'test': ['pytest'],
    },
    entry_points={
        'console_scripts': [
            'yasmin_test = testes_tcc.teste_yasmin:main',
            'bt_test = testes_tcc.teste_bt:main',
            'yasmin_llm = testes_tcc.yasmin_llm:main',
            'bt_json = testes_tcc.bt_json_loader:main',
            'yasmin_json = testes_tcc.yasmin_json_loader:main',
            'agente_yasmin = testes_tcc.agente_yasmin:main',
            'agente_bt = testes_tcc.agente_bt:main',
            'benchmark = testes_tcc.benchmarking_llm:main',
            'benchmark_robocup = testes_tcc.benchmarking_llm_CommandGenerator:main',
            'gerar_dataset = testes_tcc.gerar_dataset_treino:main',
            'validar_amostra = testes_tcc.validar_amostra:testar_amostra',
        ],
    },
)