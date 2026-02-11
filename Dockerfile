FROM ros:humble

# Instala ferramentas básicas
RUN apt-get update && apt-get install -y \
    python3-pip \
    git \
    && rm -rf /var/lib/apt/lists/*

# Configura o Workspace
WORKDIR /root/tcc_ws/src

# Clona o YASMIN (Versão do seu grupo)
RUN git clone https://github.com/uleroboticsgroup/yasmin.git

# Instala dependências e compila
WORKDIR /root/tcc_ws
RUN apt-get update && rosdep update && \
    rosdep install --from-paths src --ignore-src -r -y

RUN . /opt/ros/humble/setup.sh && colcon build

# Entrypoint
COPY ./entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh
ENTRYPOINT ["/entrypoint.sh"]
CMD ["bash"]
