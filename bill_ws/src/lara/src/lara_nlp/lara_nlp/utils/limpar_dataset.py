"""Normalização textual in-place de um dataset JSONL RoboCup/BILL.

Aplica substituições ortográficas e de idioma definidas em ``correcoes`` sobre
``dataset_robocup_bill.jsonl`` usando ``fileinput`` em modo inplace.

Environment:
    LARA_WORKSPACE: Raiz do workspace (default ``/root/lara``).

Warning:
    Modifica o arquivo de dados diretamente; faça backup antes de executar.
"""
import fileinput
import os
from pathlib import Path

correcoes = {
    'oficce': 'office',
    'Localizar Cozinha': 'Locate Kitchen',
    'Identificar Pessoas na Cozinha': 'Identify People in Kitchen',
    'Filtrar Pessoas com Casaco Amarelo': 'Filter People with Yellow Jacket',
    'cor_casaco': 'jacket_color',
    'amarelo': 'yellow',
    'quantidade_pessoas_casaco_amarelo': 'yellow_jacket_people_count',
    'Na cozinha há': 'In the kitchen there are',
    'pessoas usando casacos amarelos': 'people wearing yellow jackets',
    'Anunciar Resultado': 'Announce Result',
    'Anunciar Falha': 'Announce Failure',
    'Não foi possível contar': 'Could not count',
    'O robô BILL diz o dia do mês': 'The robot BILL says the day of the month',
    'Guia uma pessoa em pé': 'Guide a standing person',
    'cadeira do escritório': 'office chair',
    'sala de estar': 'living room',
    'Conta o número de frutas': 'Count the number of fruits',
    'presentes na cama': 'present on the bed',
    'Detectar Objetos na Cama': 'Detect Objects on Bed',
    'objeto': 'object',
    'fruta': 'fruit',
    'local': 'location',
    'cama': 'bed',
    'Contar Objetos Detectados': 'Count Detected Objects',
    'nome_variavel_contagem': 'count_variable_name',
    'numero_frutas_na_cama': 'fruit_count_on_bed',
    'Informar Resultado': 'Report Result',
    'Existem': 'There are',
    'frutas na cama': 'fruits on the bed',
}

workspace = Path(os.environ.get("LARA_WORKSPACE", "/root/lara"))
caminho = str(
    workspace / "src" / "lara_nlp" / "data" / "dataset_robocup_bill.jsonl")


def limpar_dataset() -> None:
    """Aplica ``correcoes`` linha a linha no arquivo ``caminho`` (in-place)."""
    print("Iniciando limpeza profunda do dataset...")
    with fileinput.FileInput(caminho, inplace=True) as file:
        for line in file:
            for busca, substituto in correcoes.items():
                line = line.replace(busca, substituto)
            print(line, end="")
    print("Limpeza concluida.")


if __name__ == "__main__":
    limpar_dataset()
