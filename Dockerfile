FROM ros:humble

# 1. Instala ferramentas básicas e dependências de sistema para o Unsloth
RUN apt-get update && apt-get install -y \
    python3-pip \
    python3-dev \
    git \
    && rm -rf /var/lib/apt/lists/*

# 2. Instala a stack de IA da LARA (PyTorch + Unsloth)
# Usamos o pip diretamente para garantir a versão estável 2026.3.4
RUN pip install --no-cache-dir \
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
    gradio

# 3. Configura o Workspace do ROS 2
WORKDIR /root/tcc_ws/src

# Clona o YASMIN (Versão do seu grupo BahiaRT)
RUN git clone https://github.com/uleroboticsgroup/yasmin.git 

# 4. Instala dependências do ROS e compila o workspace
WORKDIR /root/tcc_ws
RUN apt-get update && rosdep update && \
    rosdep install --from-paths src --ignore-src -r -y 

# Compila o workspace garantindo que o setup do ROS esteja ativo
RUN /bin/bash -c "source /opt/ros/humble/setup.bash && colcon build" 

# 5. Configura o Entrypoint
COPY ./entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh
ENTRYPOINT ["/entrypoint.sh"]
CMD ["bash"]