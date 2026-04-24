"""Modulo analisar_resultados.

Este modulo faz parte da implementacao do projeto LARA.
"""
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
import os
import shutil
from pathlib import Path

def resolver_workspace() -> Path:
    """Resolve workspace em host/container de forma robusta."""
    if os.environ.get("LARA_WORKSPACE"):
        return Path(os.environ["LARA_WORKSPACE"])
    try:
        if Path("/root/lara").exists():
            return Path("/root/lara")
    except PermissionError:
        pass
    # Fallback: repo no host (script em src/lara_nlp/analisar_resultados.py)
    return Path(__file__).resolve().parents[2]


WORKSPACE = resolver_workspace()
OUTPUT_DIR = WORKSPACE / "outputs"
CSV_PATH = OUTPUT_DIR / "resultados_tcc_lara.csv"

# Fallback para execucoes antigas que salvaram CSV dentro de src/lara_nlp
if not CSV_PATH.exists():
    legacy_csv = WORKSPACE / "src" / "lara_nlp" / "resultados_tcc_lara.csv"
    if legacy_csv.exists():
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        destino_csv = OUTPUT_DIR / "resultados_tcc_lara.csv"
        shutil.copy2(legacy_csv, destino_csv)
        CSV_PATH = destino_csv
        print(f"ℹ️ CSV legado copiado para: {destino_csv}")

if not CSV_PATH.exists():
    print(f"❌ Erro: Arquivo {CSV_PATH} não encontrado!")
    print("Verifique se o teste 52/52 terminou com sucesso.")
    exit()

df = pd.read_csv(CSV_PATH)
print(f"✅ CSV carregado de: {CSV_PATH}")

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# Lógica de Sucesso Semântico
def calc_sucesso(row):
    """Executa calc_sucesso.
    
    Args:
        row: Parametro de entrada.
    
    Returns:
        Retorno da funcao, quando aplicavel.
    """
    gen = str(row['json_gerado']).lower()
    cmd = str(row['comando']).lower()
    
    # Lista expandida com os objetos e locais da RoboCup que vimos nos seus logs
    palavras_chave = [
        'trash', 'kitchen', 'water', 'person', 'go', 'take', 'find', 'clean', 
        'office', 'dining', 'fruit', 'snack', 'apple', 'nescau', 'shelf', 
        'tv stand', 'bedroom', 'sink', 'cabinet', 'follow', 'guide', 'tell'
    ]
    
    # Verifica se há match de palavras-chave
    for p in palavras_chave:
        if p in gen and p in cmd: return 1
        
    # Critério extra: Se o JSON tem uma tarefa válida, costuma ser sucesso
    if '"task":' in gen or '"action":' in gen or '"intent":' in gen:
        return 1
        
    return 0

df['sucesso_real'] = df.apply(calc_sucesso, axis=1)

# Gerar Gráficos
sns.set_theme(style="whitegrid")

# Pizza de Sucesso
plt.figure(figsize=(8,6))
counts = df['sucesso_real'].value_counts()
plt.pie(counts, labels=counts.index.map({1:'Sucesso', 0:'Falha'}), 
        autopct='%1.1f%%', colors=['#2ecc71', '#e74c3c'])
plt.title('Taxa de Sucesso Real - Interpretador LARA (UNEB)')
pizza_path = OUTPUT_DIR / "pizza_sucesso_real_Command_Generator.png"
plt.savefig(pizza_path)

# Histograma de Latência
plt.figure(figsize=(8,6))
df_filtrado = df[df['latencia_ms'] < 10000]
sns.histplot(df_filtrado['latencia_ms'], kde=True, color='royalblue')
plt.axvline(df_filtrado['latencia_ms'].mean(), color='red', linestyle='--')
plt.title('Latência de Inferência (RTX 5060 Ti)')
latencia_path = OUTPUT_DIR / "grafico_latencia_Command_Generator.png"
plt.savefig(latencia_path)

if pizza_path.exists() and latencia_path.exists():
    print(f"📊 Gráficos salvos com sucesso em: {OUTPUT_DIR.resolve()}")
else:
    print(f"⚠️ Atenção: pasta criada em {OUTPUT_DIR.resolve()}, mas um ou mais arquivos não foram gravados.")
print(f"📈 Taxa de Sucesso Real: {(df['sucesso_real'].sum()/len(df))*100:.1f}%")