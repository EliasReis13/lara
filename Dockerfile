FROM ros:jazzy

# 1. Instala ferramentas básicas, compiladores e dependências gráficas atualizadas
RUN apt-get update && apt-get install -y \
    python3-pip \
    python3-dev \
    git \
    build-essential \
    cmake \
    ninja-build \
    libgl1 \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

# Ubuntu host usa render=110; o runtime NVIDIA injeta esse GID no container.
RUN groupadd -g 110 render-gpu 2>/dev/null || true
    
# 2. Instala a stack de IA da LARA (PyTorch + Unsloth)
RUN pip install --no-cache-dir --break-system-packages --ignore-installed \
    torch==2.10.0 \
    torchvision \
    torchaudio \
    "unsloth[colab-new]==2026.3.4" \
    xformers \
    trl \
    peft \
    accelerate \
    bitsandbytes \
    pandas \
    matplotlib \
    seaborn \
    gradio \
    qrcode \
    pillow \
    py_trees

# 3. Configura o Workspace do ROS 2
WORKDIR /root/lara/src

# Clona o YASMIN (Versão do seu grupo BahiaRT)
RUN git clone https://github.com/uleroboticsgroup/yasmin.git

# Clona o CommandGenerator (necessario para os testes)
RUN mkdir -p /root/lara/src/lara_nlp && \
    git clone https://github.com/RoboCupAtHomeLatinAmerica/CommandGenerator.git /root/lara/src/lara_nlp/CommandGenerator

# 4. Instala dependências do ROS e compila o workspace
WORKDIR /root/lara
RUN apt-get update && rosdep update && \
    rosdep install --from-paths src --ignore-src -r -y

# Compila o workspace garantindo que o setup do ROS Jazzy esteja ativo
RUN /bin/bash -c "source /opt/ros/jazzy/setup.bash && colcon build"

# 5. Configura o Entrypoint
COPY ./entrypoint.sh /entrypoint.sh 
RUN chmod +x /entrypoint.sh 
ENTRYPOINT ["/entrypoint.sh"] 
CMD ["bash"]