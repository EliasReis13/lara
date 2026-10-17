#!/usr/bin/env bash

# Permite que o root dentro do container acesse o X Server (para GUI)
xhost +local:root

set -e

COMPOSE_FILE="docker-compose.yml"

# Permite forçar modo por argumento: ./container.sh --cpu ou ./container.sh --gpu
FORCE_MODE=""
if [ "$1" == "--cpu" ]; then
  FORCE_MODE="cpu"
elif [ "$1" == "--gpu" ]; then
  FORCE_MODE="gpu"
fi

# Detecta suporte a GPU no Docker
HAS_NVIDIA_SMI=false
HAS_DOCKER_GPU=false

if command -v nvidia-smi &> /dev/null; then
  HAS_NVIDIA_SMI=true
  # Verifica se o Docker realmente reconhece o runtime ou CDI da NVIDIA
  if docker info 2>/dev/null | grep -iqE "nvidia|cdi: nvidia.com"; then
    HAS_DOCKER_GPU=true
  fi
fi

if [ "$FORCE_MODE" == "cpu" ]; then
  echo "💻 Modo CPU forçado pelo usuário."
  PROFILE=""
  SERVICE="bill_b26fe"
elif [ "$FORCE_MODE" == "gpu" ] || [ "$HAS_DOCKER_GPU" = true ]; then
  echo "🚀 GPU detectada e suportada pelo Docker. Usando profile GPU."
  PROFILE="--profile gpu"
  SERVICE="bill-gpu"
elif [ "$HAS_NVIDIA_SMI" = true ]; then
  echo "⚠️  Placa NVIDIA detectada, mas o Docker não está configurado com NVIDIA Container Toolkit."
  echo "💡 Para habilitar GPU no Docker, execute o script de setup de GPU usando sudo."
  echo "🔄 Alternando automaticamente para o modo CPU..."
  PROFILE=""
  SERVICE="bill_b26fe"
else
  echo "💻 Nenhuma GPU detectada. Rodando em CPU."
  PROFILE=""
  SERVICE="bill_b26fe"
fi


# Função para corrigir permissões
function fix_permissions() {
  echo "Corrigindo permissões dos arquivos em /bill..."

  HOST_UID=$(id -u)
  HOST_GID=$(id -g)

  docker compose -f "$COMPOSE_FILE" $PROFILE exec "$SERVICE" \
    chown -R "$HOST_UID:$HOST_GID" /bill || true

  echo "Permissões corrigidas para $HOST_UID:$HOST_GID."
}

function do_run() {
  echo "🔹 Subindo serviço via docker-compose (GPU obrigatória)..."
  docker compose -f "$COMPOSE_FILE" $PROFILE up -d
  echo "🔹 Serviço '${SERVICE}' iniciado."

  docker compose -f "$COMPOSE_FILE" $PROFILE exec "$SERVICE" bash -c "cd bill_ws && exec bash -l"
  fix_permissions
}

function do_start() {
  echo "🔹 Iniciando serviço parado..."
  docker compose -f "$COMPOSE_FILE" $PROFILE start

  docker compose -f "$COMPOSE_FILE" $PROFILE exec "$SERVICE" bash -c "cd bill_ws && exec bash -l"
  fix_permissions
}

function do_exec() {
  echo "🔹 Conectando ao serviço em execução..."
  docker compose -f "$COMPOSE_FILE" $PROFILE exec "$SERVICE" bash -c "cd bill_ws && exec bash -l"
  fix_permissions
}

STATUS=$(docker compose -f "$COMPOSE_FILE" $PROFILE ps --services \
    --filter "status=running" | grep -w "$SERVICE" || true)

if [ -z "$STATUS" ]; then
  EXISTS=$(docker compose -f "$COMPOSE_FILE" $PROFILE ps -a --services \
      | grep -w "$SERVICE" || true)

  if [ -n "$EXISTS" ]; then
    do_start
  else
    do_run
  fi
else
  do_exec
fi
