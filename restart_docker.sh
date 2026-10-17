#!/usr/bin/env bash

echo "Limpando o Docker..."

echo "Removendo bill_b26fe"
docker rm -f bill_b26fe >/dev/null 2>&1 || echo "bill_b26fe não encontrado, você provavelmente já limpou o Docker"
echo "Removendo bill-gpu"
docker rm -f bill-gpu >/dev/null 2>&1 || echo "bill-gpu não encontrado, você provavelmente já limpou o Docker"
echo "Docker limpo com sucesso."

echo "Removendo cache do HuggingFace..."
# Usa um container temporário do próprio Docker para apagar os locks (já que ele é root por padrão e não pede senha do host)
docker run --rm -v ~/.cache/huggingface:/root/.cache/huggingface ubuntu bash -c "find /root/.cache/huggingface/hub -type f -name '*.lock' -delete 2>/dev/null || true; rm -rf /root/.cache/huggingface/hub/.locks 2>/dev/null || true" 2>/dev/null || true

echo "Inicializando..."
sleep 1

./container.sh