#!/bin/bash

# Configurações de caminhos
RAIZ_TCC="$HOME/tcc_ws/src/lara_nlp"
DIR_GERADOR="$RAIZ_TCC/CommandGenerator"
ARQUIVO_TXT="$RAIZ_TCC/comandos_robocup.txt"
QNT=${1:-50} # Se você não passar um número, ele gera 50 por padrão

echo "🚀 Iniciando geração de $QNT comandos da RoboCup..."

# Limpa o arquivo antigo
> "$ARQUIVO_TXT"

# Entra na pasta e roda o loop
cd "$DIR_GERADOR" || exit
for i in $(seq 1 "$QNT"); do
    PYTHONPATH=src python3 -c "from robocupathome_generator.generator import main; main()" -d data >> "$ARQUIVO_TXT"
done

echo "✅ Finalizado! $QNT comandos salvos em: $ARQUIVO_TXT"