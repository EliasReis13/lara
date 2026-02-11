import rclpy
import time
from rclpy.node import Node
from yasmin import State, StateMachine

# --- Estados ---
class NavegarCozinha(State):
    def __init__(self):
        super().__init__(outcomes=["chegou", "falhou"])
    def execute(self, blackboard):
        print(">> [YASMIN] Navegando para a Cozinha...")
        time.sleep(1.5) 
        return "chegou"

class VerificarPessoa(State):
    def __init__(self):
        super().__init__(outcomes=["viu_pessoa", "ninguem"])
    def execute(self, blackboard):
        print(">> [YASMIN] Escaneando ambiente...")
        time.sleep(1)
        # SINTONIA DO TESTE: Mude para "ninguem" para testar a falha
        return "viu_pessoa"

class DizerOla(State):
    def __init__(self):
        super().__init__(outcomes=["concluido"])
    def execute(self, blackboard):
        print(">> [YASMIN] BILL diz: 'Olá, humano!'")
        return "concluido"

class VoltarBase(State):
    def __init__(self):
        super().__init__(outcomes=["concluido"])
    def execute(self, blackboard):
        print(">> [YASMIN] Voltando para a base...")
        return "concluido"

# --- Main ---
def main():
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