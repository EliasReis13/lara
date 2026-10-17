#!/usr/bin/env bash
set -euo pipefail

echo "🔧 Configurando suporte a GPU no Docker (NVIDIA Container Toolkit)..."

# Verifica se está rodando como root/sudo
if [ "$EUID" -ne 0 ]; then
  echo "❌ Este script precisa ser executado com sudo."
  echo ""
  echo "Execute novamente com:"
  echo "  sudo ./setup_gpu.sh"
  exit 1
fi

# Função para tratamento de erros
handle_error() {
  echo "❌ Erro na linha $1"
  exit 1
}
trap 'handle_error $LINENO' ERR

# Verifica GPU
if ! command -v nvidia-smi &> /dev/null; then
  echo "❌ Nenhuma GPU NVIDIA detectada no sistema."
  exit 1
fi

# Instala NVIDIA Container Toolkit
if ! command -v nvidia-ctk &> /dev/null; then
  echo "📦 nvidia-container-toolkit não encontrado. Instalando..."

  # Baixa chave GPG
  if [ ! -f /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg ]; then
    echo "🔑 Baixando chave GPG..."
    curl -fsSL --connect-timeout 30 --max-time 120 \
      https://nvidia.github.io/libnvidia-container/gpgkey | \
      gpg --dearmor --yes -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg || \
      { echo "❌ Falha ao baixar chave GPG"; exit 1; }
  fi

  # Adiciona repositório
  if [ ! -f /etc/apt/sources.list.d/nvidia-container-toolkit.list ]; then
    echo "📋 Adicionando repositório APT..."
    curl -fsSL --connect-timeout 30 --max-time 120 \
      https://nvidia.github.io/libnvidia-container/stable/deb/nvidia-container-toolkit.list | \
      sed 's|deb https://|deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://|g' | \
      tee /etc/apt/sources.list.d/nvidia-container-toolkit.list > /dev/null || \
      { echo "❌ Falha ao adicionar repositório"; exit 1; }
  fi

  # Atualiza e instala
  echo "📥 Atualizando repositórios..."
  apt-get update -o Acquire::http::Timeout="30" || \
    { echo "❌ Falha ao atualizar apt"; exit 1; }
  
  echo "📦 Instalando NVIDIA Container Toolkit..."
  apt-get install -y nvidia-container-toolkit || \
    { echo "❌ Falha ao instalar toolkit"; exit 1; }
else
  echo "✅ NVIDIA Container Toolkit já está instalado."
fi

# Configura Docker com aviso
echo ""
echo "⚙️  Configurando runtime do Docker e CDI..."
echo "⚠️  Docker será reiniciado. Containers em execução serão parados."
read -p "Deseja continuar? (s/n) " -n 1 -r
echo ""
if [[ ! $REPLY =~ ^[Ss]$ ]]; then
  echo "❌ Operação cancelada."
  exit 0
fi

echo ""
echo "🔧 Configurando Docker..."
nvidia-ctk runtime configure --runtime=docker || \
  { echo "❌ Falha ao configurar runtime"; exit 1; }

echo "📋 Gerando especificações CDI..."
nvidia-ctk cdi generate --output=/etc/cdi/nvidia.yaml || \
  { echo "❌ Falha ao gerar especificações CDI"; exit 1; }

echo "🔄 Reiniciando Docker..."
systemctl restart docker
sleep 2

# Verifica se tudo funcionou
echo ""
if docker ps &> /dev/null; then
  echo "✅ Suporte a GPU configurado com sucesso!"
  echo ""
  echo "📝 Para testar, execute:"
  echo "   docker run --rm --gpus all nvidia/cuda:12.0.0-runtime-ubuntu22.04 nvidia-smi"
else
  echo "❌ Docker falhou ao reiniciar. Verifique com:"
  echo "   sudo systemctl status docker"
  exit 1
fi