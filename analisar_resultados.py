import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns

# 1. Carregar os dados
try:
    df = pd.read_csv('resultados_tcc_lara.csv')
    print("✅ CSV carregado com sucesso!")
except FileNotFoundError:
    print("❌ Erro: resultados_tcc_lara.csv não encontrado na raiz.")
    exit()

# Configuração UNEB
sns.set_theme(style="whitegrid")
plt.rcParams['figure.figsize'] = [10, 6]

# --- GRÁFICO 1: SUCESSO ---
if 'sucesso_planejamento' in df.columns:
    counts = df['sucesso_planejamento'].value_counts()
    plt.figure()
    plt.pie(counts, labels=counts.index.map({1: 'Sucesso', 0: 'Falha'}), 
            autopct='%1.1f%%', startangle=140, colors=['#2ecc71', '#e74c3c'])
    plt.title('TCC UNEB - Sucesso de Planejamento (Exact Match)')
    plt.savefig('pizza_sucesso.png')
    print("📊 Gráfico salvo: pizza_sucesso.png")

# --- GRÁFICO 2: LATÊNCIA ---
if 'latencia_ms' in df.columns:
    plt.figure()
    media = df['latencia_ms'].mean()
    sns.histplot(df['latencia_ms'], kde=True, color='royalblue')
    plt.axvline(media, color='red', linestyle='--', label=f'Média: {media:.2f}ms')
    plt.title('Distribuição de Latência (RTX 5060 Ti)')
    plt.xlabel('Tempo (ms)')
    plt.legend()
    plt.savefig('grafico_latencia.png')
    print("📊 Gráfico salvo: grafico_latencia.png")

print("\n--- ESTATÍSTICAS FINAIS ---")
print(df[['latencia_ms', 'sucesso_planejamento']].describe().loc[['mean', 'min', 'max']])
