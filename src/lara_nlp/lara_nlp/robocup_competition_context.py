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
from pathlib import Path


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


def build_competition_context(
    names_file: str,
    rooms_file: str,
    locations_file: str,
    objects_file: str,
) -> dict[str, object]:
    """Monta um contexto estruturado da competição para consumo por LLM.

    Esta função lê os arquivos Markdown necessários e consolida as listas
    extraídas em um único dicionário com metadados de contagem.

    Args:
        names_file: Caminho para `names.md`.
        rooms_file: Caminho para o markdown de salas/cômodos.
        locations_file: Caminho para `locations.md`.
        objects_file: Caminho para `objects.md`.

    Returns:
        Dicionário com:
        - `names`, `rooms`, `locations`, `placement_locations`, `objects`
        - `categories_plural`, `categories_singular`
        - `counts` com totais de cada grupo.
    
    Observações:
        - O dicionário retornado é um dicionário com as seguintes chaves:
            - `source_files`: um dicionário com os caminhos dos arquivos de origem
            - `names`: uma lista de nomes
            - `rooms`: uma lista de salas
            - `locations`: uma lista de localizações (table, sofa, sink, etc.)
            - `placement_locations`: uma lista de localizações de placement (table (p), sofa (p), sink (p), etc.)
            - `objects`: uma lista de objetos (apple, banana, etc.)
            - `categories_plural`: uma lista de categorias plural (fruit, drink, etc.)
            - `categories_singular`: uma lista de categorias singular (fruit, drink, etc.)
            - `counts`: um dicionário com os totais de cada grupo
    """
    names = parse_names(read_data(names_file))
    rooms = parse_rooms(read_data(rooms_file))
    locations, placement_locations = parse_locations(read_data(locations_file))
    objects, categories_plural, categories_singular = parse_objects(
        read_data(objects_file)
    )

    return {
        "source_files": {
            "names": str(Path(names_file)),
            "rooms": str(Path(rooms_file)),
            "locations": str(Path(locations_file)),
            "objects": str(Path(objects_file)),
        },
        "names": names,
        "rooms": rooms,
        "locations": locations,
        "placement_locations": placement_locations,
        "objects": objects,
        "categories_plural": categories_plural,
        "categories_singular": categories_singular,
        "counts": {
            "names": len(names),
            "rooms": len(rooms),
            "locations": len(locations),
            "placement_locations": len(placement_locations),
            "objects": len(objects),
            "categories": min(len(categories_plural), len(categories_singular)),
        },
    }


def build_llm_world_context_text(context: dict[str, object]) -> str:
    """Gera texto de contexto da arena para prompt de sistema da LLM.

    Args:
        context: Estrutura retornada por `build_competition_context`.

    Returns:
        Texto formatado para ser anexado ao prompt da LLM.
    """
    counts = context.get("counts", {})
    rooms = context.get("rooms", [])
    locations = context.get("locations", [])
    placement_locations = context.get("placement_locations", [])
    objects = context.get("objects", [])
    categories_plural = context.get("categories_plural", [])
    categories_singular = context.get("categories_singular", [])

    category_pairs = [
        f"{plural}/{singular}"
        for plural, singular in zip(categories_plural, categories_singular)
    ]

    return (
        "Competition world model (RoboCup @Home GPSR)\n"
        f"- Rooms ({counts.get('rooms', len(rooms))}): {', '.join(rooms)}\n"
        f"- Locations ({counts.get('locations', len(locations))}): "
        f"{', '.join(locations)}\n"
        f"- Placement locations "
        f"({counts.get('placement_locations', len(placement_locations))}): "
        f"{', '.join(placement_locations)}\n"
        f"- Objects ({counts.get('objects', len(objects))}): "
        f"{', '.join(objects)}\n"
        f"- Categories ({counts.get('categories', len(category_pairs))}): "
        f"{', '.join(category_pairs)}\n"
        "\n"
        "Constraints:\n"
        "- Only use entities listed above when interpreting user commands.\n"
        "- If a room/location/object is not listed, ask for clarification.\n"
    )
