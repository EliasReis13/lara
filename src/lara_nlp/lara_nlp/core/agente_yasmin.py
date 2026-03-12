import rclpy
import json
import time
import os
import google.generativeai as genai
from rclpy.node import Node
from yasmin import State, StateMachine

# --- 1. CONFIGURAÇÃO DA API DO LLM ---
# O ideal é usar variável de ambiente, mas para testar rápido pode colocar sua chave aqui
CHAVE_API = os.environ.get("GEMINI_API_KEY")

if not CHAVE_API:
    raise ValueError("CHAVE API NÃO ENCONTRADA! Verifique o arquivo .env")

genai.configure(api_key=CHAVE_API)

modelo_llm = genai.GenerativeModel('gemini-2.5-flash')

# --- 2. CLASSES DO ROBÔ BILL (Mesmas de antes) ---
class NavegarCozinha(State):
    def __init__(self): super().__init__(outcomes=["chegou", "falhou"])
    def execute(self, blackboard):
        print(">> [BILL] Navegando para a Cozinha..."); time.sleep(1); return "chegou"

class VerificarPessoa(State):
    def __init__(self): super().__init__(outcomes=["viu_pessoa", "ninguem"])
    def execute(self, blackboard):
        print(">> [BILL] Escaneando ambiente..."); time.sleep(1); return "ninguem" # Simulando falha

class DizerOla(State):
    def __init__(self): super().__init__(outcomes=["concluido"])
    def execute(self, blackboard):
        print(">> [BILL] Dizendo: 'Olá!'"); return "concluido"

class VoltarBase(State):
    def __init__(self): super().__init__(outcomes=["concluido"])
    def execute(self, blackboard):
        print(">> [BILL] Voltando para a base..."); return "concluido"

MAPA_DE_CLASSES = {
    "NavegarCozinha": NavegarCozinha, "VerificarPessoa": VerificarPessoa,
    "DizerOla": DizerOla, "VoltarBase": VoltarBase
}

# --- 3. FUNÇÃO QUE CHAMA O LLM ---
def gerar_json_do_llm(comando_usuario):
    print(f"\n[CÉREBRO] Pensando sobre o comando: '{comando_usuario}'...")
    
    prompt_sistema = f"""
    Você é o cérebro do robô BILL rodando ROS 2. 
    Transforme o comando natural do usuário em uma Máquina de Estados YASMIN no formato JSON.
    
    Ações (Classes) disponíveis:
    - NavegarCozinha (retorna: "chegou", "falhou")
    - VerificarPessoa (retorna: "viu_pessoa", "ninguem")
    - DizerOla (retorna: "concluido")
    - VoltarBase (retorna: "concluido")
    
    Comando do usuário: "{comando_usuario}"
    
    Retorne APENAS o JSON puro, sem blocos de código markdown (```json).
    Formato estrito:
    {{
      "initial_state": "NomeDoEstado",
      "machine_outcomes": ["missao_finalizada"],
      "states": {{
        "NomeDoEstado": {{
          "transitions": {{"retorno_da_acao": "ProximoEstado"}}
        }}
      }}
    }}
    """
    
    resposta = modelo_llm.generate_content(prompt_sistema)
    texto_limpo = resposta.text.replace('```json', '').replace('```', '').strip()
    return json.loads(texto_limpo)

# --- 4. O MOTOR PRINCIPAL ---
def main():
    rclpy.init()
    node = Node("agente_yasmin")
    
    # O comando natural que queremos testar
    comando_teste = "Vá para a cozinha verificar se tem alguém. Se tiver, dê um oi. Se falhar na ida ou se não tiver ninguém, aborte e volte pra base."
    
    try:
        # 1. Pede para o LLM gerar a lógica
        dados_json = gerar_json_do_llm(comando_teste)
        print("\n[CÉREBRO] JSON Gerado com Sucesso! Montando a FSM...\n")
        
        # 2. Monta o YASMIN dinamicamente
        sm = StateMachine(outcomes=dados_json.get("machine_outcomes", ["missao_finalizada"]))
        estado_inicial = dados_json.get("initial_state")
        dicionario_estados = dados_json.get("states", {})
        
        def adicionar_estado(nome, info):
            instancia = MAPA_DE_CLASSES[nome]()
            sm.add_state(nome, instancia, transitions=info.get("transitions", {}))

        if estado_inicial in dicionario_estados:
            adicionar_estado(estado_inicial, dicionario_estados[estado_inicial])
            
        for nome, info in dicionario_estados.items():
            if nome != estado_inicial:
                adicionar_estado(nome, info)

        # 3. Executa a máquina
        print("--- INICIANDO MISSÃO ---")
        resultado = sm()
        print(f"--- MISSÃO CONCLUÍDA: {resultado} ---")
        
    except json.JSONDecodeError:
        print("\n[ERRO] O LLM não retornou um JSON válido. Ele alucinou texto.")
    except Exception as e:
        print(f"\n[ERRO CRÍTICO]: {e}")
        
    finally:
        rclpy.shutdown()

if __name__ == "__main__":
    main()