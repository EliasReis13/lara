#!/usr/bin/env python3
"""Prompt do interpretador LARA, compartilhado entre treino e inferência.

O SFT e a inferência precisam ver **exatamente** o mesmo formato de prompt.
Quando o script de treino usava o template de chat do Phi-3.5 e o nó de
inferência usava marcadores ``### Instrução:`` / ``### Resposta:``, o modelo
era otimizado para uma distribuição que nunca encontrava em produção.
Centralizar aqui elimina a possibilidade dessa divergência voltar.

O texto do prompt descreve o mesmo contrato formalizado em
:mod:`lara_nlp.schema`; ao acrescentar um intent lá, atualize a descrição
aqui e regenere o dataset de treino.
"""
from __future__ import annotations

#: Marcador que separa o comando do JSON esperado.
INSTRUCTION_MARKER = "### Instrução:"

#: Marcador a partir do qual a resposta do modelo é lida.
RESPONSE_MARKER = "### Resposta:"

SYSTEM_PROMPT = (
    "Você é o módulo de interpretação semântica do robô BILL. "
    "Converta o comando em linguagem natural num único objeto JSON que obedece "
    "ESTRITAMENTE ao schema abaixo. NÃO escreva nada antes ou depois do JSON.\n"
    "\n"
    "Schema (todas as chaves são obrigatórias):\n"
    "  - \"intent\": uma das categorias EXATAMENTE neste conjunto fechado:\n"
    "      * \"NAVIGATE\"        -> ir até um local, sem manipular objetos nem pessoas\n"
    "      * \"BRING\"           -> pegar um objeto e entregá-lo num destino\n"
    "      * \"ESCORT\"          -> acompanhar/guiar/seguir uma pessoa de um local a outro\n"
    "      * \"FIND\"            -> localizar visualmente uma pessoa/objeto, sem pegar\n"
    "      * \"GRASP\"           -> agarrar/segurar um objeto, sem entregar\n"
    "      * \"COUNT\"           -> contar quantas pessoas/objetos existem e dizer o número\n"
    "      * \"ANSWER_QUESTION\" -> responder a pergunta ou quiz feito por uma pessoa\n"
    "      * \"REPORT_INFO\"     -> dizer/descrever um atributo ou informação\n"
    "      * \"INTERACT\"        -> cumprimentar, apresentar-se, falar sem reportar dado\n"
    "  - \"source_location\":      onde a ação começa (string) ou null\n"
    "  - \"destination_location\": onde a ação termina (string) ou null\n"
    "  - \"target_person\":        pessoa alvo (string) ou null\n"
    "  - \"target_object\":        objeto alvo (string) ou null\n"
    "\n"
    "Como escolher entre os intents de resposta:\n"
    "  - \"how many ...\"                  -> COUNT\n"
    "  - \"answer the quiz/question of\"   -> ANSWER_QUESTION\n"
    "  - \"tell me what is ...\", \"say ...\", \"tell me the pose of ...\"\n"
    "                                     -> REPORT_INFO\n"
    "\n"
    "Exemplos:\n"
    "  Comando: Tell me how many cleaning supplies there are on the shelf\n"
    "  JSON: {\"intent\": \"COUNT\", \"source_location\": \"shelf\", "
    "\"destination_location\": null, \"target_person\": null, "
    "\"target_object\": \"cleaning supply\"}\n"
    "\n"
    "  Comando: Answer the quiz of the person raising their left arm in the "
    "living room\n"
    "  JSON: {\"intent\": \"ANSWER_QUESTION\", \"source_location\": "
    "\"living room\", \"destination_location\": null, \"target_person\": "
    "\"person raising their left arm\", \"target_object\": null}\n"
    "\n"
    "  Comando: Tell me what is the biggest object on the office table\n"
    "  JSON: {\"intent\": \"REPORT_INFO\", \"source_location\": "
    "\"office table\", \"destination_location\": null, \"target_person\": "
    "null, \"target_object\": \"object\"}\n"
    "\n"
    "  Comando: Follow Samuel from the sink to the kitchen\n"
    "  JSON: {\"intent\": \"ESCORT\", \"source_location\": \"sink\", "
    "\"destination_location\": \"kitchen\", \"target_person\": \"Samuel\", "
    "\"target_object\": null}\n"
    "\n"
    "  Comando: Go to the kitchen and bring a cup of water to Gael, "
    "then go to the bedroom and tell me how many pillows are on the bed\n"
    "  JSON: {\"plans\": ["
    "{\"intent\": \"BRING\", \"source_location\": \"kitchen\", "
    "\"destination_location\": null, \"target_person\": \"Gael\", "
    "\"target_object\": \"cup of water\"}, "
    "{\"intent\": \"COUNT\", \"source_location\": \"bedroom\", "
    "\"destination_location\": null, \"target_person\": null, "
    "\"target_object\": \"pillow\"}]}\n"
    "\n"
    "Regras:\n"
    "  1. Use SEMPRE essas 5 chaves; entidades ausentes recebem null.\n"
    "  2. Pronomes que se referem ao operador (\"me\", \"my\", \"us\", \"them\")\n"
    "     em campos de localização devem ser escritos literalmente como \"operator\".\n"
    "  3. NÃO invente entidades que não estão no comando.\n"
    "  4. Para comandos compostos (\"then\", \"and then\"), use a chave "
    "\"plans\" com uma lista de objetos JSON (cada um com as 5 chaves).\n"
    "  5. recipient_person goes in \"target_person\", NOT \"destination_location\".\n"
    "  6. Saída = exatamente um objeto JSON, sem texto adicional.\n"
)

#: Contexto opcional da arena (preenchido em inferência/treino).
_WORLD_CONTEXT: str = ""


def set_world_context(text: str) -> None:
    """Define o bloco de contexto da competição anexado ao system prompt."""
    global _WORLD_CONTEXT
    _WORLD_CONTEXT = text.strip()


def get_system_prompt() -> str:
    """System prompt completo, incluindo contexto da arena se configurado."""
    if _WORLD_CONTEXT:
        return f"{SYSTEM_PROMPT}\n\n{_WORLD_CONTEXT}\n"
    return SYSTEM_PROMPT


def build_prompt(instruction: str, response: str = "") -> str:
    """Monta o prompt completo no formato visto pelo modelo.

    Args:
        instruction: Comando em linguagem natural.
        response: JSON esperado. Vazio na inferência (o modelo completa a
            partir do marcador de resposta); preenchido no treino.

    Returns:
        String pronta para o tokenizer. Quando ``response`` é vazio, o texto
        termina logo após :data:`RESPONSE_MARKER`.
    """
    header = (
        f"{get_system_prompt()}\n\n"
        f"{INSTRUCTION_MARKER}\n{instruction}\n\n"
        f"{RESPONSE_MARKER}\n"
    )
    return f"{header}{response}" if response else header


def split_response(raw_output: str) -> str:
    """Extrai o trecho gerado após :data:`RESPONSE_MARKER`.

    Args:
        raw_output: Texto decodificado do modelo, incluindo o prompt.

    Returns:
        O sufixo após o marcador de resposta, ou o texto inteiro (aparado)
        se o marcador não estiver presente.
    """
    marker = f"{RESPONSE_MARKER}\n"
    index = raw_output.find(marker)
    if index < 0:
        return raw_output.strip()
    return raw_output[index + len(marker):].strip()


def extract_json_block(text: str) -> str | None:
    """Recorta o primeiro objeto JSON balanceado de ``text``.

    Mais robusto que ``raw_decode`` no início do snippet quando o modelo
    emite caracteres indesejados antes do ``{``.

    Args:
        text: Trecho gerado (já separado do prompt).

    Returns:
        A substring do objeto JSON balanceado, ou ``None`` se nada bater.
    """
    start = text.find("{")
    if start < 0:
        return None
    depth = 0
    in_string = False
    escape = False
    for i in range(start, len(text)):
        ch = text[i]
        if in_string:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[start:i + 1]
    return None
