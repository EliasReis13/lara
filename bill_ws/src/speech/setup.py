from setuptools import find_packages, setup

package_name = "speech"

setup(
    name=package_name,
    version="0.0.0",
    packages=find_packages(exclude=["test"]),
    data_files=[
        ("share/ament_index/resource_index/packages", ["resource/" + package_name]),
        ("share/" + package_name, ["package.xml"]),
        (f"share/{package_name}/audios", [f"{package_name}/audios/reference_audio.wav"]),
        (f"share/{package_name}/models", [f"{package_name}/models/en_US-ryan-high.onnx"]),
        (f"share/{package_name}/models", [f"{package_name}/models/en_US-ryan-high.onnx.json"]),
        (f"share/{package_name}/models", [f"{package_name}/models/pt-br-edresson-low.onnx"]),
        (f"share/{package_name}/models", [f"{package_name}/models/pt-br-edresson-low.onnx.json"]),
        (f"share/{package_name}/models", [f"{package_name}/models/pt-BR-razo-medium.onnx"]),
        (f"share/{package_name}/models", [f"{package_name}/models/pt-BR-razo-medium.onnx.json"]),
    ],
    install_requires=["setuptools"],
    zip_safe=True,
    maintainer="bahiart",
    maintainer_email="bahiartathome@gmail.com",
    description="TODO: Package description",
    license="TODO: License declaration",
    # tests_require=['pytest'],
    entry_points={
        "console_scripts": [
            "speech=speech.speech:main",
            "sim_speech=speech.sim_speech:main",
            # Tests
            "speech_test=speech.test.speech_test:main",
        ],
    },
)
