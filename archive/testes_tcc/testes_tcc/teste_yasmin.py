"""Demonstração de máquina de estados YASMIN com ROS 2 (console).

Entry point ``yasmin_test`` do pacote legado.
"""
import rclpy
import time
from rclpy.node import Node
from yasmin import State, StateMachine

# --- Estados ---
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
        time.sleep(1.5) 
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
        # SINTONIA DO TESTE: Mude para "ninguem" para testar a falha
        return "viu_pessoa"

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

# --- Main ---
def main():
    """Executa main.
    
    Returns:
        Retorno da funcao, quando aplicavel.
    """
    rclpy.init()
    node = Node("teste_yasmin")
    
    sm = StateMachine(outcomes=["missao_finalizada"])

    # A ESTRUTURA RÍGIDA (FSM)
    sm.add_state("NAVEGAR", NavegarCozinha(), 
                 transitions={"chegou": "VERIFICAR", "falhou": "VOLTAR_BASE"})
    sm.add_state("VERIFICAR", VerificarPessoa(), 
                 transitions={"viu_pessoa": "FALAR", "ninguem": "VOLTAR_BASE"})
    sm.add_state("FALAR", DizerOla(), 
                 transitions={"concluido": "missao_finalizada"})
    sm.add_state("VOLTAR_BASE", VoltarBase(), 
                 transitions={"concluido": "missao_finalizada"})

    print("--- INICIANDO YASMIN (FSM) ---")
    outcome = sm()
    print(f"--- FIM: {outcome} ---")
    rclpy.shutdown()

if __name__ == "__main__":
    main()