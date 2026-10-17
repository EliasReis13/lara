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

O system prompt é deliberadamente curto (~600–700 tokens com o world
context) para caber em ``LARA_MAX_SEQ_LENGTH=1024`` na RTX 3050 4 GB,
deixando margem para o comando e ``max_new_tokens``.
"""
from __future__ import annotations

from typing import Any, Mapping

#: Marcador que separa o comando do JSON esperado.
INSTRUCTION_MARKER = "### Instrução:"

#: Marcador a partir do qual a resposta do modelo é lida.
RESPONSE_MARKER = "### Resposta:"

# System prompt compacto: schema + regras + 3 few-shots (inclui FIND/NAVIGATE).
# Evita truncar a instrução do utilizador em max_seq_length=1024.
SYSTEM_PROMPT = (
    "Você é o interpretador semântico do robô BILL. "
    "Responda APENAS com um objeto JSON (sem texto extra) com as chaves:\n"
    "  intent, source_location, destination_location, target_person, target_object\n"
    "Entidades ausentes = null. Intent ∈ "
    "{NAVIGATE, BRING, ESCORT, FIND, GRASP, COUNT, ANSWER_QUESTION, "
    "REPORT_INFO, INTERACT}.\n"
    "\n"
    "Guia rápido:\n"
    "  go/navigate to PLACE              -> NAVIGATE (destination_location)\n"
    "  find/look for X                   -> FIND\n"
    "  bring/get OBJECT to PERSON/PLACE  -> BRING\n"
    "  follow/escort PERSON from A to B  -> ESCORT\n"
    "  how many ...                      -> COUNT\n"
    "  answer the quiz/question          -> ANSWER_QUESTION\n"
    "  tell me what/say ...              -> REPORT_INFO\n"
    "  greet/introduce                   -> INTERACT\n"
    "Compostos (then / and then): use \"plans\": [ {...}, {...} ].\n"
    "Pronomes me/my/us em localização -> \"operator\". "
    "Destinatário vai em target_person, NÃO em destination_location.\n"
    "\n"
    "Exemplos:\n"
    "  Comando: Go to the kitchen and find a person\n"
    "  JSON: {\"intent\": \"FIND\", \"source_location\": null, "
    "\"destination_location\": \"kitchen\", \"target_person\": \"person\", "
    "\"target_object\": null}\n"
    "\n"
    "  Comando: Follow Samuel from the sink to the kitchen\n"
    "  JSON: {\"intent\": \"ESCORT\", \"source_location\": \"sink\", "
    "\"destination_location\": \"kitchen\", \"target_person\": \"Samuel\", "
    "\"target_object\": null}\n"
    "\n"
    "  Comando: Tell me how many cleaning supplies there are on the shelf\n"
    "  JSON: {\"intent\": \"COUNT\", \"source_location\": \"shelf\", "
    "\"destination_location\": null, \"target_person\": null, "
    "\"target_object\": \"cleaning supply\"}\n"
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


def truncate_inputs_keep_suffix(
    inputs: Mapping[str, Any],
    max_input_tokens: int,
) -> dict[str, Any]:
    """Trunca tensores de input pelo **início**, preservando o sufixo.

    O Unsloth, ao exceder ``max_seq_length``, costuma cortar o fim do
    prompt — exatamente onde estão ``### Instrução`` / ``### Resposta``.
    Isso faz o modelo continuar few-shots antigos em vez de responder ao
    comando. Cortar o prefixo (system) mantém a instrução do utilizador.

    Args:
        inputs: Saída de ``tokenizer(..., return_tensors="pt")``.
        max_input_tokens: Orçamento de tokens de prompt (ex.:
            ``MAX_SEQ_LENGTH - max_new_tokens``).

    Returns:
        Novo dict com as mesmas chaves, truncadas se necessário.
    """
    if max_input_tokens <= 0:
        raise ValueError("max_input_tokens must be positive")
    input_ids = inputs["input_ids"]
    length = int(input_ids.shape[-1])
    if length <= max_input_tokens:
        return dict(inputs)

    start = length - max_input_tokens
    out: dict[str, Any] = {}
    for key, value in inputs.items():
        if hasattr(value, "shape") and len(value.shape) >= 2:
            out[key] = value[:, start:].contiguous()
        else:
            out[key] = value
    return out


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
