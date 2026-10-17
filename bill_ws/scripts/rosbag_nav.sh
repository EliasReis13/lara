#!/bin/bash

# Define o nome da pasta com a data e hora exata do teste para evitar sobrescrever dados
NOME_PASTA="teste_navegacao_$(date +%Y_%m_%d_%H_%M_%S)"

echo "Iniciando gravação de dados da navegação para debuggar..."
echo "Salvando na pasta: $NOME_PASTA"

# Executa a gravação apenas dos tópicos necessários
ros2 bag record -o $NOME_PASTA /scan /odom /tf /tf_static /cmd_vel