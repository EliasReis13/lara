"""Constrói e executa uma FSM YASMIN a partir de JSON empacotado no share.

Estados concretos simulam navegação, verificação de pessoa e retorno à base.
"""
import rclpy
import json
import time
from rclpy.node import Node
from yasmin import State, StateMachine

# --- 1. As Classes Base do Robô ---
class NavegarCozinha(State):
    """Classe NavegarCozinha.
    
    Representa comportamento da implementacao legado.
    """
    def __init__(self):
        super().__init__(outcomes=["chegou", "falhou"])
    def execute(self, blackboard):
        """Executa execute.
        
        Args:
            blackboard: Parametro de entrada.
        
        Returns:
            Retorno da funcao, quando aplicavel.
        """
        print(">> [YASMIN] Navegando para a Cozinha...")
        time.sleep(1) 
        return "chegou"

class VerificarPessoa(State):
    """Classe VerificarPessoa.
    
    Representa comportamento da implementacao legado.
    """
    def __init__(self):
        super().__init__(outcomes=["viu_pessoa", "ninguem"])
    def execute(self, blackboard):
        """Executa execute.
        
        Args:
            blackboard: Parametro de entrada.
        
        Returns:
            Retorno da funcao, quando aplicavel.
        """
        print(">> [YASMIN] Escaneando ambiente...")
        time.sleep(1)
        # SINTONIA: Retornando "ninguem" para testar a rota de falha
        return "ninguem" 

class DizerOla(State):
    """Classe DizerOla.
    
    Representa comportamento da implementacao legado.
    """
    def __init__(self):
        super().__init__(outcomes=["concluido"])
    def execute(self, blackboard):
        """Executa execute.
        
        Args:
            blackboard: Parametro de entrada.
        
        Returns:
            Retorno da funcao, quando aplicavel.
        """
        print(">> [YASMIN] ROBOT diz: 'Olá, humano!'")
        return "concluido"

class VoltarBase(State):
    """Classe VoltarBase.
    
    Representa comportamento da implementacao legado.
    """
    def __init__(self):
        super().__init__(outcomes=["concluido"])
    def execute(self, blackboard):
        """Executa execute.
        
        Args:
            blackboard: Parametro de entrada.
        
        Returns:
            Retorno da funcao, quando aplicavel.
        """
        print(">> [YASMIN] Voltando para a base...")
        return "concluido"

# --- 2. Dicionário de Classes ---
MAPA_DE_CLASSES = {
    "NavegarCozinha": NavegarCozinha,
    "VerificarPessoa": VerificarPessoa,
    "DizerOla": DizerOla,
    "VoltarBase": VoltarBase
}

# --- 3. O Interpretador ---
def main():
    """Executa main.
    
    Returns:
        Retorno da funcao, quando aplicavel.
    """
    rclpy.init()
    node = Node("yasmin_json_loader")
    
    caminho_json = "/root/tcc_ws/src/testes_tcc/testes_tcc/yasmin_missao.json"
    print(f"--- LENDO JSON FSM GERADO PELO LLM: {caminho_json} ---")
    
    try:
        with open(caminho_json, 'r') as f:
            dados_json = json.load(f)
            
        outcomes_finais = dados_json.get("machine_outcomes", ["missao_finalizada"])
        sm = StateMachine(outcomes=outcomes_finais)
        
        estado_inicial = dados_json.get("initial_state")
        dicionario_estados = dados_json.get("states", {})
        
        def adicionar_estado_na_fsm(nome_estado, info_estado):
            """Executa adicionar_estado_na_fsm.
            
            Args:
                nome_estado: Parametro de entrada.
                info_estado: Parametro de entrada.
            
            Returns:
                Retorno da funcao, quando aplicavel.
            """
            if nome_estado not in MAPA_DE_CLASSES:
                raise ValueError(f"Ação não reconhecida pelo ROBOT: {nome_estado}")
            
            instancia = MAPA_DE_CLASSES[nome_estado]()
            transicoes = info_estado.get("transitions", {})
            sm.add_state(nome_estado, instancia, transitions=transicoes)
            print(f"[Interpretador] Estado montado: {nome_estado} -> {transicoes}")

        # 1º Adiciona o estado inicial
        if estado_inicial and estado_inicial in dicionario_estados:
            adicionar_estado_na_fsm(estado_inicial, dicionario_estados[estado_inicial])
            
        # 2º Adiciona os restantes
        for nome_estado, info_estado in dicionario_estados.items():
            if nome_estado != estado_inicial:
                adicionar_estado_na_fsm(nome_estado, info_estado)

        print("\n--- MÁQUINA MONTADA COM SUCESSO. EXECUTANDO... ---")
        resultado = sm()
        print(f"--- FIM DA EXECUÇÃO. RESULTADO: {resultado} ---")
        
    except Exception as e:
        print(f"\nERRO AO LER OU EXECUTAR O JSON: {e}")
        
    finally:
        rclpy.shutdown()

if __name__ == "__main__":
    main()