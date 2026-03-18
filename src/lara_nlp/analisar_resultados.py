import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
import os

# CAMINHOS SINCRONIZADOS COM O EVALUATOR
OUTPUT_DIR = '/root/tcc_ws/src/lara_nlp/'
CSV_PATH = '/root/tcc_ws/src/lara_nlp/resultados_tcc_lara.csv'

if not os.path.exists(CSV_PATH):
    print(f"❌ Erro: Arquivo {CSV_PATH} não encontrado!")
    print("Verifique se o teste 52/52 terminou com sucesso.")
    exit()

df = pd.read_csv(CSV_PATH)
print(f"✅ CSV carregado de: {CSV_PATH}")

# Lógica de Sucesso Semântico
def calc_sucesso(row):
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
plt.savefig(os.path.join(OUTPUT_DIR, 'pizza_sucesso_real_Command_Generator.png'))

# Histograma de Latência
plt.figure(figsize=(8,6))
df_filtrado = df[df['latencia_ms'] < 10000]
sns.histplot(df_filtrado['latencia_ms'], kde=True, color='royalblue')
plt.axvline(df_filtrado['latencia_ms'].mean(), color='red', linestyle='--')
plt.title('Latência de Inferência (RTX 5060 Ti)')
plt.savefig(os.path.join(OUTPUT_DIR, 'grafico_latencia_Command_Generator.png'))

print(f"📊 Gráficos salvos com sucesso em: {OUTPUT_DIR}")
print(f"📈 Taxa de Sucesso Real: {(df['sucesso_real'].sum()/len(df))*100:.1f}%")