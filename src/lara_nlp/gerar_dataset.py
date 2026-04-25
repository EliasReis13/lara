"""Gera comandos RoboCup (GPSR) e converte para JSONL no diretório ``data/``.

Usa o pacote ``robocupathome_generator`` dentro de ``CommandGenerator/src`` de
forma **direta** (instância de ``CommandGenerator`` e
``generate_command_start``). Isso evita o subprocesso que chamava ``main()``:
aquele fluxo é interativo, imprime um menu onde **todas** as linhas contêm
``':'`` (filtradas pela heurística antiga) e, em alguns ambientes, o stdout
via pipe pode chegar vazio mesmo com sucesso aparente.

Uso típico a partir da raiz do workspace::

    python3 src/lara_nlp/gerar_dataset.py
    python3 src/lara_nlp/gerar_dataset.py -n 30 --txt comandos_validacao.txt \\
        --jsonl dataset_validacao.jsonl

Environment:
    Nenhuma obrigatória; caminhos são relativos a este arquivo.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Garante imports locais (``robocup_markdown_loader`` ao lado deste script).
_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

# Quantidade padrão de comandos (sobrescrita por ``-n`` / ``--num``).
NUM_COMANDOS = 30

BASE_DIR = _SCRIPT_DIR
DATA_DIR = BASE_DIR / "data"
DIR_GERADOR = BASE_DIR / "CommandGenerator"
DIR_GERADOR_SRC = DIR_GERADOR / "src"

DEFAULT_TXT_NAME = "comandos_validacao.txt"
DEFAULT_JSONL_NAME = "dataset_validacao.jsonl"

_SUBPROCESS_TIMEOUT_S = 120


def _resolve_data_paths(txt_name: str, jsonl_name: str) -> tuple[Path, Path]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    return DATA_DIR / txt_name, DATA_DIR / jsonl_name


def _insert_generator_path() -> None:
    s = str(DIR_GERADOR_SRC)
    if s not in sys.path:
        sys.path.insert(0, s)


def _build_command_generator():
    """Instancia ``CommandGenerator`` com os Markdown em ``CommandGenerator/data``."""
    import robocup_markdown_loader as md
    from robocupathome_generator.gpsr_commands import CommandGenerator

    data_dir = DIR_GERADOR / "data"
    names = md.parse_names(md.read_data(str(data_dir / "names" / "names.md")))
    locs, plcmts = md.parse_locations(
        md.read_data(str(data_dir / "maps" / "location_names.md")))
    rooms = md.parse_rooms(md.read_data(str(data_dir / "maps" / "room_names.md")))
    objs, cats_p, cats_s = md.parse_objects(
        md.read_data(str(data_dir / "objects" / "objects.md")))
    return CommandGenerator(names, locs, plcmts, rooms, objs, cats_p, cats_s)


def gerar_comandos(num: int, txt_path: Path) -> None:
    """Gera ``num`` comandos GPSR e grava uma linha por comando em ``txt_path``.

    Args:
        num: Quantidade de comandos.
        txt_path: Arquivo texto (sobrescrito).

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

    _insert_generator_path()
    try:
        generator = _build_command_generator()
    except Exception as e:
        print(
            "Erro ao carregar dados do gerador (verifique ``CommandGenerator/data`` "
            f"e o pacote em ``CommandGenerator/src``): {e}",
            file=sys.stderr,
        )
        return

    print(f"Gerando {num} comandos...")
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
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    args = _parse_args(argv)
    if args.so_txt and args.so_jsonl:
        print("Erro: use apenas uma de --so-txt ou --so-jsonl.", file=sys.stderr)
        sys.exit(2)

    txt_path, jsonl_path = _resolve_data_paths(args.txt, args.jsonl)

    if not args.so_jsonl:
        gerar_comandos(args.num, txt_path)

    if not args.so_txt:
        if not txt_path.is_file() or txt_path.stat().st_size == 0:
            sys.exit(1)
        converter_para_jsonl(txt_path, jsonl_path)


if __name__ == "__main__":
    main()
