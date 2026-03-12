import rclpy
import json
import os
import google.generativeai as genai
from rclpy.node import Node
import py_trees
from .bt_json_loader import AcaoGenerica # Usando a classe que criamos antes

# --- CONFIGURAÇÃO DO LLM ---
CHAVE_API = os.environ.get("GEMINI_API_KEY")
genai.configure(api_key=CHAVE_API)
modelo_llm = genai.GenerativeModel('gemini-2.5-flash')

def gerar_bt_json(comando_usuario):
    print(f"\n[CÉREBRO-BT] Analisando: '{comando_usuario}'...")
    
    prompt = f"""
    Você é o arquiteto de Behavior Trees do robô BILL.
    Converta o comando em uma árvore no formato JSON.
    
    Ações disponíveis: "NavegarCozinha", "VerificarPessoa", "DizerOla", "VoltarBase".
    Tipos de Nós: "Sequence" (roda todos), "Fallback" (roda até um dar certo).
    
    Comando: "{comando_usuario}"
    
    Retorne APENAS o JSON puro:
    {{
      "tipo": "Sequence/Fallback",
      "filhos": [
        {{"tipo": "Acao", "nome": "NomeDaAcao"}},
        {{"tipo": "Sequence", "filhos": [...]}}
      ]
    }}
    """
    resposta = modelo_llm.generate_content(prompt)
    return json.loads(resposta.text.replace('```json', '').replace('```', '').strip())

def montar_arvore_recursiva(dados):
    if dados["tipo"] == "Acao":
        return AcaoGenerica(name=dados["nome"])
    
    no = py_trees.composites.Sequence(name="Seq") if dados["tipo"] == "Sequence" else py_trees.composites.Selector(name="Sel")
    for filho in dados["filhos"]:
        no.add_child(montar_arvore_recursiva(filho))
    return no

def main():
    rclpy.init()
    comando = "Vá na cozinha e procure alguém. Se achar, diga oi. Se não achar ninguém, volte para a base."
    
    try:
        arvore_json = gerar_bt_json(comando)
        raiz = montar_arvore_recursiva(arvore_json)
        arvore = py_trees.trees.BehaviourTree(raiz)
        
        print("--- EXECUTANDO BEHAVIOR TREE ---")
        for i in range(10): # Simula alguns ticks
            arvore.tick()
            if raiz.status == py_trees.common.Status.SUCCESS: break
            
    except Exception as e:
        print(f"Erro: {e}")
    finally:
        rclpy.shutdown()