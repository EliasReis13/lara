"""Leitura e parsing de arquivos Markdown da RoboCup @Home (GPSR).

Este módulo concentra funções utilitárias para extrair listas estruturadas
(nomes, salas, locais, objetos e categorias) a partir dos arquivos Markdown
usados no pipeline de geração de dataset.

A implementação replica a lógica de parsing do gerador original, porém sem
dependências opcionais relacionadas ao CLI interativo e QR code (ex.: `PIL`,
`qrcode`), mantendo o uso leve para treino e preparação de dados.

Observações:
    - As regex são sensíveis ao formato das tabelas Markdown esperadas.
    - Mudanças no formato upstream podem exigir sincronização deste módulo.
"""
from __future__ import annotations

import re
import warnings


def read_data(file_path: str) -> str:
    """Lê o conteúdo textual completo de um arquivo.

    Args:
        file_path: Caminho absoluto ou relativo do arquivo Markdown.

    Returns:
        Conteúdo textual bruto do arquivo.

    Raises:
        FileNotFoundError: Se o arquivo não existir.
        UnicodeDecodeError: Se o conteúdo não estiver em UTF-8.
    """
    with open(file_path, "r", encoding="utf-8") as file:
        return file.read()


def parse_names(data: str) -> list[str]:
    """Extrai nomes próprios da tabela Markdown de `names.md`.

    A função espera uma tabela com uma coluna de nomes e remove a primeira
    ocorrência, correspondente ao cabeçalho da tabela.

    Args:
        data: Conteúdo Markdown completo de `names.md`.

    Returns:
        Lista de nomes sem o cabeçalho. Retorna lista vazia se não houver
        correspondências válidas.

    Warns:
        UserWarning: Quando nenhum nome é encontrado.
    """
    parsed_names = re.findall(r"\|\s*([A-Za-z]+)\s*\|", data, re.DOTALL)
    parsed_names = [name.strip() for name in parsed_names]

    if parsed_names:
        return parsed_names[1:]
    warnings.warn("List of names is empty. Check content of names markdown file")
    return []


def parse_locations(data: str) -> tuple[list[str], list[str]]:
    """Extrai localizações e subconjunto marcado como placement `(p)`.

    O formato esperado é uma tabela com índice numérico e nome da localização.
    Locais marcados com sufixo `(p)` são classificados também como
    `placement_locations`.

    Args:
        data: Conteúdo Markdown completo de `locations.md`.

    Returns:
        Tupla `(locations, placement_locations)`:
        - `locations`: todas as localizações normalizadas (sem `(p)`).
        - `placement_locations`: apenas localizações originalmente marcadas
          com `(p)`, também sem o marcador.

    Warns:
        UserWarning: Quando nenhuma localização é encontrada.
    """
    parsed_locations = re.findall(
        r"\|\s*([0-9]+)\s*\|\s*([A-Za-z,\s, \(,\)]+)\|", data, re.DOTALL
    )
    parsed_locations = [b for (a, b) in parsed_locations]
    parsed_locations = [location.strip() for location in parsed_locations]

    parsed_placement_locations = [
        location for location in parsed_locations if location.endswith("(p)")
    ]
    parsed_locations = [location.replace("(p)", "") for location in parsed_locations]
    parsed_placement_locations = [
        location.replace("(p)", "") for location in parsed_placement_locations
    ]
    parsed_placement_locations = [
        location.strip() for location in parsed_placement_locations
    ]
    parsed_locations = [location.strip() for location in parsed_locations]

    if parsed_locations:
        return parsed_locations, parsed_placement_locations
    warnings.warn(
        "List of locations is empty. Check content of location markdown file")
    return [], []


def parse_rooms(data: str) -> list[str]:
    """Extrai nomes de salas do arquivo Markdown de mapas.

    A função remove a primeira ocorrência, assumida como cabeçalho da tabela.

    Args:
        data: Conteúdo Markdown completo de `rooms.md` (ou arquivo equivalente).

    Returns:
        Lista de salas sem o cabeçalho. Retorna lista vazia se não houver
        correspondências válidas.

    Warns:
        UserWarning: Quando nenhuma sala é encontrada.
    """
    parsed_rooms = re.findall(r"\|\s*(\w+ \w*)\s*\|", data, re.DOTALL)
    parsed_rooms = [rooms.strip() for rooms in parsed_rooms]

    if parsed_rooms:
        return parsed_rooms[1:]
    warnings.warn("List of rooms is empty. Check content of room markdown file")
    return []


def parse_objects(data: str) -> tuple[list[str], list[str], list[str]]:
    """Extrai objetos e categorias (plural/singular) de `objects.md`.

    Espera:
        - tabela com nomes dos objetos;
        - seções `# Class ...` contendo pares plural/singular.

    Os termos com underscore são normalizados para espaço.

    Args:
        data: Conteúdo Markdown completo de `objects.md`.

    Returns:
        Tupla `(objects, categories_plural, categories_singular)`.
        Retorna três listas vazias se nenhum dado compatível for encontrado.

    Warns:
        UserWarning: Quando objetos e categorias não são encontrados.
    """
    parsed_objects = re.findall(r"\|\s*(\w+)\s*\|", data, re.DOTALL)
    parsed_objects = [o for o in parsed_objects if o != "Objectname"]
    parsed_objects = [o.replace("_", " ") for o in parsed_objects]
    parsed_objects = [o.strip() for o in parsed_objects]

    parsed_categories = re.findall(
        r"# Class \s*([\w,\s, \(,\)]+)\s*", data, re.DOTALL)
    parsed_categories = [category.strip() for category in parsed_categories]
    parsed_categories = [
        category.replace("(", "").replace(")", "").split()
        for category in parsed_categories
    ]
    parsed_categories_plural = [category[0] for category in parsed_categories]
    parsed_categories_plural = [
        category.replace("_", " ") for category in parsed_categories_plural
    ]
    parsed_categories_singular = [category[1] for category in parsed_categories]
    parsed_categories_singular = [
        category.replace("_", " ") for category in parsed_categories_singular
    ]

    if parsed_objects or parsed_categories:
        return parsed_objects, parsed_categories_plural, parsed_categories_singular
    warnings.warn(
        "List of objects or object categories is empty. "
        "Check content of object markdown file")
    return [], [], []
