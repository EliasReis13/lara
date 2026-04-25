"""Carrega JSON de Behavior Tree do share do pacote e executa ticks locais.

Implementação educacional de Sequence/Selector/Action espelhando o fluxo ROS
sem ``py_trees``.
"""
import json
import time
import os
from ament_index_python.packages import get_package_share_directory

# --- 1. A Engine da BT (Mesma do teste anterior) ---
class Node:
    """Classe Node.
    
    Representa comportamento da implementacao legado.
    """
    def tick(self):
        """Executa um ciclo do nodo."""
        raise NotImplementedError

class Action(Node):
    """Classe Action.
    
    Representa comportamento da implementacao legado.
    """
    def __init__(self, name, func):
        self.name = name; self.func = func
    def tick(self):
        """Executa tick.
        
        Returns:
            Retorno da funcao, quando aplicavel.
        """
        print(f">> [BT JSON] Executando: {self.name}")
        return self.func()

class Sequence(Node):
    """Classe Sequence.
    
    Representa comportamento da implementacao legado.
    """
    def __init__(self, children): self.children = children
    def tick(self):
        """Executa tick.
        
        Returns:
            Retorno da funcao, quando aplicavel.
        """
        for c in self.children:
            if c.tick() != "SUCCESS": return "FAILURE"
        return "SUCCESS"

class Selector(Node):
    """Classe Selector.
    
    Representa comportamento da implementacao legado.
    """
    def __init__(self, children): self.children = children
    def tick(self):
        """Executa tick.
        
        Returns:
            Retorno da funcao, quando aplicavel.
        """
        for c in self.children:
            if c.tick() == "SUCCESS": return "SUCCESS"
        return "FAILURE"

# --- 2. As Ações Reais do Robô ---
# Mapeamos o TEXTO do JSON para a FUNÇÃO Python
def acao_navegar():
    """Executa a acao de navegacao."""
    time.sleep(1)
    return "SUCCESS"

def acao_ver(): 
    """Executa a verificacao visual de pessoa."""
    print("   (Sensor: Ninguém detectado!)")
    return "FAILURE" # Falha simulada para testar o fallback

def acao_falar():
    """Executa a acao de fala do robo."""
    print("[ROBOT]: Olá!")
    return "SUCCESS"

def acao_voltar():
    """Executa o retorno para base."""
    print("[ROBOT]]: Voltando base...")
    return "SUCCESS"

ACTION_MAP = {
    "NAVEGAR_COZINHA": acao_navegar,
    "VERIFICAR_PESSOA": acao_ver,
    "DIZER_OLA": acao_falar,
    "VOLTAR_BASE": acao_voltar
}

# --- 3. O Interpretador (O Segredo do TCC) ---
def json_to_bt(data):
    """Executa json_to_bt.
    
    Args:
        data: Parametro de entrada.
    
    Returns:
        Retorno da funcao, quando aplicavel.
    """
    tipo = data.get("type", "").upper()
    
    if tipo == "ACTION":
        nome_acao = data.get("name")
        funcao = ACTION_MAP.get(nome_acao)
        if not funcao: raise ValueError(f"Ação desconhecida: {nome_acao}")
        return Action(nome_acao, funcao)
    
    elif tipo == "SEQUENCE":
        filhos = [json_to_bt(c) for c in data.get("children", [])]
        return Sequence(filhos)
    
    elif tipo == "SELECTOR":
        filhos = [json_to_bt(c) for c in data.get("children", [])]
        return Selector(filhos)
    
    else:
        raise ValueError(f"Tipo de nodo desconhecido: {tipo}")

def main():
    # Caminho do arquivo JSON (estamos lendo da pasta local para facilitar o teste)
    # No Docker mapeado, o caminho é /root/tcc_ws/src/...
    """Executa main.
    
    Returns:
        Retorno da funcao, quando aplicavel.
    """
    json_path = "/root/tcc_ws/src/testes_tcc/testes_tcc/missao.json"
    
    print(f"--- LENDO ARQUIVO JSON: {json_path} ---")
    
    try:
        with open(json_path, 'r') as f:
            dados = json.load(f)
        
        # Constrói a árvore dinamicamente
        root = json_to_bt(dados)
        
        print("--- ÁRVORE MONTADA COM SUCESSO. EXECUTANDO... ---")
        root.tick()
        print("--- FIM DA EXECUÇÃO ---")
        
    except Exception as e:
        print(f"ERRO CRÍTICO AO LER JSON: {e}")

if __name__ == "__main__":
    main()