# syntax=docker/dockerfile:1.4
FROM osrf/ros:jazzy-desktop-full

SHELL ["/bin/bash", "-c"]

ENV POETRY_VIRTUALENVS_CREATE=false \
    POETRY_NO_INTERACTION=1 \
    POETRY_CACHE_DIR=/tmp/poetry_cache \
    PYTHONUNBUFFERED=1 \
    COQUI_TOS_AGREED=1 \
    OLLAMA_MODELS=/root/.ollama/models

ENV APT_PACKAGES="\
    tesseract-ocr \
    libtesseract-dev \
    build-essential \
    cmake \
    usbutils \
    libopencv-dev \
    libboost-all-dev \
    libopenblas-dev \
    liblapack-dev \
    libx11-dev \
    libgtk-3-dev \
    libstdc++6 \
    portaudio19-dev \
    mpg123 \
    gstreamer1.0-tools \
    gstreamer1.0-plugins-base \
    gstreamer1.0-plugins-good \
    gstreamer1.0-plugins-bad \
    gstreamer1.0-plugins-ugly \
    gstreamer1.0-libav \
    libgstreamer1.0-dev \
    libgstreamer-plugins-base1.0-dev \
    ffmpeg \
    libx264-dev \
    libsndfile1-dev \
    python3-pip \
    alsa-utils \
    pulseaudio \
    libasound2-plugins \
    python3-gi \
    libopenni2-dev \
    libudev-dev \
    piper \
    wget \
    libserial-dev \
    zstd \
    libpcl-dev \
    libpcap-dev \
    ros-jazzy-image-transport \
    ros-jazzy-xacro \
    ros-jazzy-ros-gz \
    ros-jazzy-ros-gz-bridge \
    ros-jazzy-ros-gz-sim \
    ros-jazzy-camera-info-manager \
    ros-jazzy-ros2-control \
    ros-jazzy-ros2-controllers \
    ros-jazzy-joint-state-publisher-gui \
    ros-jazzy-rviz2 \
    ros-jazzy-joint-state-publisher \
    ros-jazzy-moveit-configs-utils \
    ros-jazzy-moveit-ros-move-group \
    ros-jazzy-moveit-ros-planning \
    ros-jazzy-moveit-ros-planning-interface \
    ros-jazzy-moveit \
    ros-jazzy-moveit-planners-ompl \
    ros-jazzy-moveit-visual-tools \
    ros-jazzy-eigenpy \
    ros-jazzy-moveit-ros-control-interface \
    ros-jazzy-robot-state-publisher \
    ros-jazzy-joint-state-broadcaster \
    ros-jazzy-diagnostic-updater \
    ros-jazzy-pcl-conversions \
    ros-jazzy-rqt-graph \
    ros-jazzy-rqt \
    ros-jazzy-teleop-twist-keyboard \
    ros-jazzy-rqt-tf-tree \
    ros-jazzy-robot-localization \
    ros-jazzy-slam-toolbox \
    ros-jazzy-navigation2 \
    ros-jazzy-nav2-map-server \
    ros-jazzy-nav2-bringup \
    ros-jazzy-nav2-amcl \
    ros-jazzy-teleop-twist-joy \
    ros-jazzy-gz-ros2-control \
    ros-jazzy-octomap-msgs \
    ros-jazzy-octomap \
    ros-jazzy-octomap-server \
    ros-jazzy-py-binding-tools \
    ros-jazzy-moveit-task-constructor-core \
    ros-jazzy-moveit-task-constructor-visualization \
    ros-jazzy-moveit-task-constructor-capabilities \
    ros-jazzy-moveit-ros-perception \
    ros-jazzy-pointcloud-to-laserscan \
    "

RUN apt-get update && \
    DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    ${APT_PACKAGES} && \
    rm -rf /var/lib/apt/lists/*


RUN apt-get update && \
    apt-cache search ros-jazzy-moveit && \
    DEBIAN_FRONTEND=noninteractive apt-get install -y ros-jazzy-moveit-ros-perception


# 2. Instalação do Poetry e preparação do ambiente
RUN pip install --break-system-packages --ignore-installed poetry poetry-plugin-export

RUN rm -f /usr/lib/python3.12/EXTERNALLY-MANAGED

WORKDIR /bill
COPY pyproject.toml poetry.lock* /bill/

# Instalamos o poetry e exportador
RUN pip install --no-cache-dir --break-system-packages poetry poetry-plugin-export

# Processamento do arquivo de dependências e instalação
# set -e: poetry export NÃO pode falhar em silêncio (senão o unsloth/pip check
# encontra o ambiente vazio e o build só quebra no fim).
RUN set -euo pipefail && \
    sed -i 's/<3.12/<3.13/g' pyproject.toml && \
    sed -i 's/\^3.11/>=3.10/g' pyproject.toml && \
    rm -f poetry.lock && \
    poetry export -f requirements.txt --output requirements.txt --without-hashes && \
    # O uso do --ignore-installed resolve o conflito com o 'wheel' do Debian
    pip install --break-system-packages --no-cache-dir --ignore-installed -r requirements.txt && \
    # Removemos pacotes que conflitam com as bibliotecas nativas do ROS
    pip uninstall -y opencv-python opencv-contrib-python || true

RUN pip install --no-cache-dir --break-system-packages pathvalidate

RUN python3 -m pip install --no-cache-dir bleak

RUN apt-get update && apt-get install -y ${APT_PACKAGES}
RUN pip3 install bleak    

# BlueZ + Bluetooth development headers
RUN apt-get update && apt-get install -y \
    bluez \
    bluez-tools \
    libbluetooth-dev \
    && rm -rf /var/lib/apt/lists/*

# 4. Configurações de ambiente ROS
RUN echo 'source "/opt/ros/$ROS_DISTRO/setup.bash"' >> /root/.bashrc
RUN pip install poetry playsound

WORKDIR /app

# Copia os arquivos do Poetry
COPY pyproject.toml poetry.lock* /app/



# 5. Modelos e Ferramentas Extras (Piper e Ollama)
RUN mkdir -p /root/.local/share/piper && \
    wget "https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/ryan/high/en_US-ryan-high.onnx" -O /root/.local/share/piper/en_US-ryan-high.onnx && \
    wget "https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/ryan/high/en_US-ryan-high.onnx.json" -O /root/.local/share/piper/en_US-ryan-high.onnx.json

RUN mkdir -p /bill/bill_ws/install/speech/share/speech/

RUN ln -sf /root/.local/share/piper/en_US-ryan-high.onnx /bill/bill_ws/install/speech/share/speech/en_US-ryan-high.onnx && \
    ln -sf /root/.local/share/piper/en_US-ryan-high.onnx.json /bill/bill_ws/install/speech/share/speech/en_US-ryan-high.onnx.json

RUN curl -fsSL https://ollama.com/install.sh | sh

RUN pip install --no-cache-dir --break-system-packages pathvalidate piper-tts

RUN if [ -f /bill/bill_ws/src/openni2_camera/openni2_camera/include/openni2_camera/openni2_device_info.h ]; then \
    sed -i '35i #include <cstdint>' /bill/bill_ws/src/openni2_camera/openni2_camera/include/openni2_camera/openni2_device_info.h; \
    fi

# Download dos modelos Faster-Whisper (small.en e large-v3-turbo) durante o build para garantir que estejam no cache
RUN python3 -c "from faster_whisper import WhisperModel; WhisperModel('small.en', device='cpu', compute_type='int8'); WhisperModel('Zoont/faster-whisper-large-v3-turbo-int8-ct2', device='cpu', compute_type='int8')"

# Pull do modelo durante o build (opcional, mas poupa tempo depois)
RUN ollama serve & PID=$! && sleep 5 && \
    until curl -s http://127.0.0.1:11434 > /dev/null; do sleep 2; done && \
    ollama pull qwen2.5:0.5b && \
    ollama pull phi3.5 && \
    kill $PID

# 6. Dependências LARA (Unsloth + clones externos fora do bind-mount)
# Unsloth não exporta bem via Poetry extras; instala-se via pip após o torch 2.10.
# --no-deps evita que o pip re-resolva numpy/torch/transformers além dos pins
# do Poetry (dlib/cv-bridge/ultralytics exigem numpy 1.x).
# Não usamos `pip check` puro: o Dockerfile remove opencv-python de propósito
# (conflito com OpenCV do ROS), o que falharia o check de forma esperada.
RUN pip install --no-cache-dir --break-system-packages --no-deps \
    "unsloth[colab-new]==2026.3.4" && \
    python3 -c "import importlib.util, torch, trl, peft, datasets, bitsandbytes; \
assert importlib.util.find_spec('unsloth') is not None; \
assert importlib.util.find_spec('unsloth_zoo') is not None; \
print('LARA deps OK', 'torch', torch.__version__)"

# Clones externos do LARA (yasmin / CommandGenerator) — fora de /bill para
# sobreviver ao volume bind `.:/bill` do docker-compose. O script
# scripts/setup_lara_deps.sh (ou o entrypoint) faz symlink/copy para o
# workspace em runtime.
RUN mkdir -p /opt/lara_deps && \
    git clone --depth 1 https://github.com/uleroboticsgroup/yasmin.git \
        /opt/lara_deps/yasmin && \
    git clone --depth 1 https://github.com/RoboCupAtHomeLatinAmerica/CommandGenerator.git \
        /opt/lara_deps/CommandGenerator

ENV LARA_WORKSPACE=/bill/bill_ws/src/lara \
    LARA_GPU_MEM_FRACTION=0.32 \
    LARA_CPU_THREADS=3 \
    LARA_MAX_SEQ_LENGTH=1536 \
    LARA_LORA_R=8 \
    CPATH=/usr/local/lib/python3.12/dist-packages/numpy/core/include

# setup_lara_deps.sh é idempotente: liga yasmin/CommandGenerator e cria
# COLCON_IGNORE antes de qualquer colcon build no shell interativo.
CMD sh -c "/bill/scripts/setup_lara_deps.sh || true; ollama serve & sleep infinity"
