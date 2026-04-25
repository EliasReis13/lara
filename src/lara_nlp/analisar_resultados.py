"""Carrega CSV do avaliador LARA, calcula sucesso heurístico e salva gráficos.

Lê ``outputs/resultados_tcc_lara.csv`` (ou copia legado de ``src/lara_nlp``),
adiciona coluna ``sucesso_real``, gera pizza de sucesso e histograma de
latência em ``outputs/``.

Environment:
    LARA_WORKSPACE: Raiz do workspace (opcional); senão tenta ``/root/lara``
    ou o repositório pai deste arquivo.
"""
import os
import shutil
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns


def resolver_workspace() -> Path:
    """Resolve o diretório raiz do projeto LARA (container ou host).

    Returns:
        Caminho absoluto do workspace usado para ``outputs/`` e dados.

    Note:
        Ordem: variável de ambiente, ``/root/lara`` se acessível, ou dois
        níveis acima deste arquivo (``.../lara``).
    """
    if os.environ.get("LARA_WORKSPACE"):
        return Path(os.environ["LARA_WORKSPACE"])
    try:
        if Path("/root/lara").exists():
            return Path("/root/lara")
    except PermissionError:
        pass
    return Path(__file__).resolve().parents[2]


def _resolve_csv_path(workspace: Path) -> Path:
    """Retorna o caminho do CSV de resultados, copiando layout legado se preciso.

    Args:
        workspace: Raiz do workspace LARA.

    Returns:
        ``Path`` para ``outputs/resultados_tcc_lara.csv`` (possivelmente
        recém-copiado de ``src/lara_nlp/resultados_tcc_lara.csv``).
    """
    output_dir = workspace / "outputs"
    csv_path = output_dir / "resultados_tcc_lara.csv"

    if not csv_path.exists():
        legacy_csv = workspace / "src" / "lara_nlp" / "resultados_tcc_lara.csv"
        if legacy_csv.exists():
            output_dir.mkdir(parents=True, exist_ok=True)
            destino_csv = output_dir / "resultados_tcc_lara.csv"
            shutil.copy2(legacy_csv, destino_csv)
            print(f"ℹ️ CSV legado copiado para: {destino_csv}")
            return destino_csv

    return csv_path


def calc_sucesso(row: pd.Series) -> int:
    """Heurística de sucesso semântico comparando comando e JSON gerado.

    Args:
        row: Linha do DataFrame com colunas ``json_gerado`` e ``comando``.

    Returns:
        ``1`` se houver sobreposição de palavras-chave RoboCup ou presença de
        chaves de tarefa no JSON; ``0`` caso contrário.
    """
    gen = str(row['json_gerado']).lower()
    cmd = str(row['comando']).lower()

    palavras_chave = [
        'trash', 'kitchen', 'water', 'person', 'go', 'take', 'find', 'clean',
        'office', 'dining', 'fruit', 'snack', 'apple', 'nescau', 'shelf',
        'tv stand', 'bedroom', 'sink', 'cabinet', 'follow', 'guide', 'tell',
    ]

    for p in palavras_chave:
        if p in gen and p in cmd:
            return 1

    if '"task":' in gen or '"action":' in gen or '"intent":' in gen:
        return 1

    return 0


def main() -> None:
    """Carrega CSV, aplica métrica, persiste figuras e imprime resumo."""
    workspace = resolver_workspace()
    output_dir = workspace / "outputs"
    csv_path = _resolve_csv_path(workspace)

    if not csv_path.exists():
        print(f"❌ Erro: Arquivo {csv_path} não encontrado!")
        print("Verifique se o teste 52/52 terminou com sucesso.")
        sys.exit(1)

    df = pd.read_csv(csv_path)
    print(f"✅ CSV carregado de: {csv_path}")

    output_dir.mkdir(parents=True, exist_ok=True)

    df['sucesso_real'] = df.apply(calc_sucesso, axis=1)

    sns.set_theme(style="whitegrid")

    plt.figure(figsize=(8, 6))
    counts = df['sucesso_real'].value_counts()
    plt.pie(
        counts,
        labels=counts.index.map({1: 'Sucesso', 0: 'Falha'}),
        autopct='%1.1f%%',
        colors=['#2ecc71', '#e74c3c'])
    plt.title('Taxa de Sucesso Real - Interpretador LARA (UNEB)')
    pizza_path = output_dir / "pizza_sucesso_real_Command_Generator.png"
    plt.savefig(pizza_path)

    plt.figure(figsize=(8, 6))
    df_filtrado = df[df['latencia_ms'] < 10000]
    sns.histplot(df_filtrado['latencia_ms'], kde=True, color='royalblue')
    plt.axvline(df_filtrado['latencia_ms'].mean(), color='red', linestyle='--')
    plt.title('Latência de Inferência (RTX 5060 Ti)')
    latencia_path = output_dir / "grafico_latencia_Command_Generator.png"
    plt.savefig(latencia_path)

    if pizza_path.exists() and latencia_path.exists():
        print(f"📊 Gráficos salvos com sucesso em: {output_dir.resolve()}")
    else:
        print(
            f"⚠️ Atenção: pasta criada em {output_dir.resolve()}, "
            "mas um ou mais arquivos não foram gravados.")
    print(
        f"📈 Taxa de Sucesso Real: "
        f"{(df['sucesso_real'].sum() / len(df)) * 100:.1f}%")


if __name__ == "__main__":
    main()
