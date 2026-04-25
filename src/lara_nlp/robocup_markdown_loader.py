"""Leitura e parsing dos Markdown de dados GPSR (RoboCup @Home).

Lógica equivalente à de ``robocupathome_generator.generator`` **sem** importar
``qrcode``/``PIL`` (só necessários ao CLI interativo e QR codes do gerador
original). Usado por ``gerar_dataset.py`` para montar o ``CommandGenerator``.

Note:
    Mantido alinhado ao upstream em ``CommandGenerator``; ao atualizar o
    gerador, verifique se as regex precisam ser sincronizadas.
"""
from __future__ import annotations

import re
import warnings


def read_data(file_path: str) -> str:
    """Lê o conteúdo textual de um arquivo de dados.

    Args:
        file_path: Caminho absoluto ou relativo ao arquivo Markdown.

    Returns:
        Conteúdo do arquivo como string.
    """
    with open(file_path, "r", encoding="utf-8") as file:
        return file.read()


def parse_names(data: str) -> list[str]:
    """Extrai nomes próprios da tabela Markdown ``names.md``."""
    parsed_names = re.findall(r"\|\s*([A-Za-z]+)\s*\|", data, re.DOTALL)
    parsed_names = [name.strip() for name in parsed_names]

    if parsed_names:
        return parsed_names[1:]
    warnings.warn("List of names is empty. Check content of names markdown file")
    return []


def parse_locations(data: str) -> tuple[list[str], list[str]]:
    """Extrai localizações e subconjunto marcado como placement ``(p)``."""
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
    """Extrai nomes de salas do Markdown de mapas."""
    parsed_rooms = re.findall(r"\|\s*(\w+ \w*)\s*\|", data, re.DOTALL)
    parsed_rooms = [rooms.strip() for rooms in parsed_rooms]

    if parsed_rooms:
        return parsed_rooms[1:]
    warnings.warn("List of rooms is empty. Check content of room markdown file")
    return []


def parse_objects(data: str) -> tuple[list[str], list[str], list[str]]:
    """Extrai objetos e categorias (singular/plural) do Markdown ``objects.md``."""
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
