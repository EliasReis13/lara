#!/usr/bin/env bash
# Liga clones externos do LARA (yasmin / CommandGenerator) ao workspace
# bill_ws. Preferencialmente usa /opt/lara_deps (imagem Docker); senão clona.
set -euo pipefail

LARA_ROOT="${LARA_WORKSPACE:-/bill/bill_ws/src/lara}"
DEPS_ROOT="${LARA_DEPS_ROOT:-/opt/lara_deps}"

link_or_clone() {
    local name="$1"
    local url="$2"
    local dest="$3"
    local src_opt="${DEPS_ROOT}/${name}"

    if [ -e "${dest}" ] || [ -L "${dest}" ]; then
        echo "[setup_lara_deps] ${dest} já existe — ok"
        return 0
    fi

    mkdir -p "$(dirname "${dest}")"
    if [ -d "${src_opt}" ]; then
        echo "[setup_lara_deps] symlink ${src_opt} -> ${dest}"
        ln -sfn "${src_opt}" "${dest}"
    else
        echo "[setup_lara_deps] clonando ${url} -> ${dest}"
        git clone --depth 1 "${url}" "${dest}"
    fi
}

link_or_clone "yasmin" \
    "https://github.com/uleroboticsgroup/yasmin.git" \
    "${LARA_ROOT}/src/yasmin"

# yasmin é opcional para o pipeline embarcado (orchestrator próprio); evita
# que o colcon do bill_ws compile a árvore inteira do YASMIN.
if [ -d "${LARA_ROOT}/src/yasmin" ] && [ ! -f "${LARA_ROOT}/src/yasmin/COLCON_IGNORE" ]; then
    touch "${LARA_ROOT}/src/yasmin/COLCON_IGNORE"
    echo "[setup_lara_deps] COLCON_IGNORE em src/yasmin"
fi

link_or_clone "CommandGenerator" \
    "https://github.com/RoboCupAtHomeLatinAmerica/CommandGenerator.git" \
    "${LARA_ROOT}/src/lara_nlp/CommandGenerator"

# Garante diretório de pesos LoRA (gitignored; montar volume se necessário).
# Se existir um symlink quebrado (ex.: apontando para path do host não
# montado no container), remove-o antes do mkdir -p. Não toca em mounts
# ou diretórios já populados.
lora_dir="${LARA_ROOT}/models/lara_lora_v2"
if [ -L "${lora_dir}" ] && [ ! -e "${lora_dir}" ]; then
    echo "[setup_lara_deps] removendo symlink quebrado ${lora_dir}"
    rm -f "${lora_dir}"
fi
if [ ! -e "${lora_dir}" ]; then
    mkdir -p "${lora_dir}"
elif [ -d "${lora_dir}" ] && [ -z "$(ls -A "${lora_dir}" 2>/dev/null || true)" ]; then
    echo "[setup_lara_deps] ${lora_dir} existe mas está vazio — monte os pesos LoRA (docker volume LARA_LORA_HOST_PATH)"
fi

echo "[setup_lara_deps] LARA_WORKSPACE=${LARA_ROOT}"
echo "[setup_lara_deps] pronto."
