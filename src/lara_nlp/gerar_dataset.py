"""Gera comandos RoboCup (GPSR) e converte para JSONL no diretório ``data/``.

Usa o pacote ``robocupathome_generator`` dentro de ``CommandGenerator/src`` de
forma **direta** (instância de ``CommandGenerator`` e
``generate_command_start``). Isso evita o subprocesso que chamava ``main()``:
aquele fluxo é interativo, imprime um menu onde **todas** as linhas contêm
``':'`` (filtradas pela heurística antiga) e, em alguns ambientes, o stdout
via pipe pode chegar vazio mesmo com sucesso aparente.

Por omissão (``--spatial-scope rooms``), ``{loc}`` / ``{plcmtLoc}`` usam só
os cômodos de ``room_names.md`` (arena BILL), sem móveis de
``location_names.md``. Use ``--spatial-scope full`` para o vocabulário GPSR
completo.

Uso típico a partir da raiz do workspace::

    python3 src/lara_nlp/gerar_dataset.py
    python3 src/lara_nlp/gerar_dataset.py -n 30 --txt comandos_validacao.txt \\
        --jsonl dataset_validacao.jsonl
    python3 src/lara_nlp/gerar_dataset.py -n 20 --spatial-scope full --so-txt

Environment:
    Nenhuma obrigatória; caminhos são relativos a este arquivo.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, Literal, Tuple

# Garante imports locais (módulos ao lado deste script).
_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

# Quantidade padrão de comandos (sobrescrita por ``-n`` / ``--num``).
NUM_COMANDOS = 100

BASE_DIR = _SCRIPT_DIR
DATA_DIR = BASE_DIR / "data"
DIR_GERADOR = BASE_DIR / "CommandGenerator"
DIR_GERADOR_SRC = DIR_GERADOR / "src"

DEFAULT_TXT_NAME = "comandos_validacao.txt"
DEFAULT_JSONL_NAME = "dataset_validacao.jsonl"

SpatialScope = Literal["rooms", "full"]
DEFAULT_SPATIAL_SCOPE: SpatialScope = "rooms"

_SUBPROCESS_TIMEOUT_S = 120


def _resolve_data_paths(txt_name: str, jsonl_name: str) -> tuple[Path, Path]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    return DATA_DIR / txt_name, DATA_DIR / jsonl_name


def _insert_generator_path(generator_src: Path | None = None) -> None:
    s = str(generator_src or DIR_GERADOR_SRC)
    if s not in sys.path:
        sys.path.insert(0, s)


def build_command_generator(
    spatial_scope: SpatialScope = DEFAULT_SPATIAL_SCOPE,
    *,
    data_dir: Path | None = None,
    generator_src: Path | None = None,
) -> Tuple[Any, Dict[str, Any]]:
    """Instancia ``CommandGenerator`` a partir dos Markdown GPSR.

    Args:
        spatial_scope: ``rooms`` restringe locs/plcmts aos cômodos de
            ``room_names.md`` (mapa BILL). ``full`` usa ``location_names.md``.
        data_dir: Pasta ``CommandGenerator/data`` (default junto a este script).
        generator_src: Pasta ``CommandGenerator/src`` para o import.

    Returns:
        Tupla ``(generator, meta)`` com ``spatial_scope``, ``n_locs``,
        ``n_plcmts``, ``rooms``.
    """
    _insert_generator_path(generator_src)
    from lara_nlp import robocup_competition_context as md
    from robocupathome_generator.gpsr_commands import CommandGenerator

    root = Path(data_dir) if data_dir is not None else (DIR_GERADOR / "data")
    names = md.parse_names(md.read_data(str(root / "names" / "names.md")))
    rooms = md.parse_rooms(md.read_data(str(root / "maps" / "room_names.md")))
    objs, cats_p, cats_s = md.parse_objects(
        md.read_data(str(root / "objects" / "objects.md")))

    if spatial_scope == "rooms":
        locs = list(rooms)
        plcmts = list(rooms)
    elif spatial_scope == "full":
        locs, plcmts = md.parse_locations(
            md.read_data(str(root / "maps" / "location_names.md")))
    else:
        raise ValueError(
            f"spatial_scope inválido: {spatial_scope!r} "
            "(esperado 'rooms' ou 'full')")

    generator = CommandGenerator(
        names, locs, plcmts, rooms, objs, cats_p, cats_s)
    meta: Dict[str, Any] = {
        "spatial_scope": spatial_scope,
        "n_locs": len(locs),
        "n_plcmts": len(plcmts),
        "n_rooms": len(rooms),
        "rooms": list(rooms),
    }
    return generator, meta


# Compatibilidade com chamadas antigas.
def _build_command_generator(
    spatial_scope: SpatialScope = DEFAULT_SPATIAL_SCOPE,
):
    generator, _meta = build_command_generator(spatial_scope=spatial_scope)
    return generator


def gerar_comandos(
    num: int,
    txt_path: Path,
    spatial_scope: SpatialScope = DEFAULT_SPATIAL_SCOPE,
) -> None:
    """Gera ``num`` comandos GPSR e grava uma linha por comando em ``txt_path``.

    Args:
        num: Quantidade de comandos.
        txt_path: Arquivo texto (sobrescrito).
        spatial_scope: Ver :func:`build_command_generator`.

    Note:
        Exige ``CommandGenerator/src`` e ``CommandGenerator/data`` presentes
        (geralmente fora do git por ``.gitignore``).
    """
    if not DIR_GERADOR.is_dir():
        print(
            f"Erro: diretório do gerador não encontrado: {DIR_GERADOR}\n"
            "Instale ou monte CommandGenerator ao lado deste script.",
            file=sys.stderr,
        )
        return
    if not DIR_GERADOR_SRC.is_dir():
        print(
            f"Erro: esperado ``src`` do gerador em: {DIR_GERADOR_SRC}",
            file=sys.stderr,
        )
        return

    try:
        generator, meta = build_command_generator(spatial_scope=spatial_scope)
    except Exception as e:
        print(
            "Erro ao carregar dados do gerador (verifique ``CommandGenerator/data`` "
            f"e o pacote em ``CommandGenerator/src``): {e}",
            file=sys.stderr,
        )
        return

    print(
        f"Gerando {num} comandos... "
        f"spatial_scope={meta['spatial_scope']} n_locs={meta['n_locs']} "
        f"n_plcmts={meta['n_plcmts']} rooms={meta['rooms']}"
    )
    print(f"Salvando em: {txt_path}")
    txt_path.parent.mkdir(parents=True, exist_ok=True)

    with open(txt_path, "w", encoding="utf-8") as f:
        for i in range(1, num + 1):
            raw = generator.generate_command_start()
            comando = (raw[0].upper() + raw[1:]) if raw else raw
            f.write(comando + "\n")
            f.flush()
            print(f"[{i:02d}/{num}] Gerado: {comando}")

    print("Fase de geração concluída.")


def converter_para_jsonl(txt_path: Path, jsonl_path: Path) -> None:
    """Converte cada linha não vazia do TXT em um registro JSONL de treino.

    Args:
        txt_path: Arquivo de comandos (um por linha).
        jsonl_path: Saída JSONL com ``instruction`` e ``output_yasmin`` vazio.

    Note:
        ``output_yasmin`` é ``"{}"`` até preenchimento manual ou outro pipeline.
    """
    print(f"Convertendo para JSONL em: {jsonl_path}")
    if not txt_path.is_file() or txt_path.stat().st_size == 0:
        print(
            "Erro: O arquivo .txt está vazio ou não existe!\n"
            f"  Esperado: {txt_path}",
            file=sys.stderr,
        )
        return

    contagem = 0
    jsonl_path.parent.mkdir(parents=True, exist_ok=True)
    with open(txt_path, "r", encoding="utf-8") as f_in, open(
        jsonl_path, "w", encoding="utf-8"
    ) as f_out:
        for linha in f_in:
            comando = linha.strip()
            if comando:
                dado = {"instruction": comando, "output_yasmin": "{}"}
                f_out.write(json.dumps(dado, ensure_ascii=False) + "\n")
                contagem += 1

    print(f"Sucesso! {contagem} comandos prontos no JSONL.")


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Gera comandos GPSR e/ou JSONL no diretório data/.",
    )
    p.add_argument(
        "-n",
        "--num",
        type=int,
        default=NUM_COMANDOS,
        metavar="N",
        help=f"Quantidade de comandos (padrão: {NUM_COMANDOS}).",
    )
    p.add_argument(
        "--txt",
        default=DEFAULT_TXT_NAME,
        help=f"Nome do .txt dentro de data/ (padrão: {DEFAULT_TXT_NAME}).",
    )
    p.add_argument(
        "--jsonl",
        default=DEFAULT_JSONL_NAME,
        help=f"Nome do .jsonl dentro de data/ (padrão: {DEFAULT_JSONL_NAME}).",
    )
    p.add_argument(
        "--so-txt",
        action="store_true",
        help="Apenas gera o arquivo .txt.",
    )
    p.add_argument(
        "--so-jsonl",
        action="store_true",
        help="Apenas converte o .txt existente para JSONL.",
    )
    p.add_argument(
        "--spatial-scope",
        choices=("rooms", "full"),
        default=DEFAULT_SPATIAL_SCOPE,
        help=(
            "Vocabulário espacial do gerador: 'rooms' = só cômodos de "
            f"room_names.md (padrão: {DEFAULT_SPATIAL_SCOPE}); "
            "'full' = location_names.md completo."
        ),
    )
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    args = _parse_args(argv)
    if args.so_txt and args.so_jsonl:
        print("Erro: use apenas uma de --so-txt ou --so-jsonl.", file=sys.stderr)
        sys.exit(2)

    txt_path, jsonl_path = _resolve_data_paths(args.txt, args.jsonl)

    if not args.so_jsonl:
        gerar_comandos(args.num, txt_path, spatial_scope=args.spatial_scope)

    if not args.so_txt:
        if not txt_path.is_file() or txt_path.stat().st_size == 0:
            sys.exit(1)
        converter_para_jsonl(txt_path, jsonl_path)


if __name__ == "__main__":
    main()
