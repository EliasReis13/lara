import rclpy
import time
from rclpy.node import Node
from yasmin import State, StateMachine

# --- PARTE 1: AS CLASSES (Que o LLM provavelmente esqueceu de incluir) ---
# Copiadas do teste anterior para que o código funcione
class NavegarCozinha(State):
    def __init__(self):
        super().__init__(outcomes=["chegou", "falhou"])
    def execute(self, blackboard):
        print(">> [YASMIN] Navegando para a Cozinha...")
        time.sleep(1) 
        return "chegou"

class VerificarPessoa(State):
    def __init__(self):
        super().__init__(outcomes=["viu_pessoa", "ninguem"])
    def execute(self, blackboard):
        print(">> [YASMIN] Escaneando ambiente...")
        time.sleep(1)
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

# --- PARTE 2: A LÓGICA DO LLM (O que o Gemini gerou) ---
def main():
    rclpy.init()
    node = Node("yasmin_llm")
    
    # Aqui entra o código que o Gemini gerou para configurar a máquina
    # Verifique se os nomes das transições batem com os outcomes acima!
    sm = StateMachine(outcomes=["missao_finalizada"])

    # --- INICIO DA GERAÇÃO DO LLM ---
    # (Estou simulando o que ele deve ter gerado, ajuste se necessário)
    sm.add_state("NAVEGAR", NavegarCozinha(), 
                 transitions={"chegou": "VERIFICAR", "falhou": "VOLTAR_BASE"})
    
    sm.add_state("VERIFICAR", VerificarPessoa(), 
                 transitions={"viu_pessoa": "FALAR", "ninguem": "VOLTAR_BASE"})
    
    sm.add_state("FALAR", DizerOla(), 
                 transitions={"concluido": "missao_finalizada"})
    
    sm.add_state("VOLTAR_BASE", VoltarBase(), 
                 transitions={"concluido": "missao_finalizada"})
    # --- FIM DA GERAÇÃO DO LLM ---

    print("--- RODANDO CÓDIGO GERADO PELO LLM ---")
    outcome = sm()
    print(f"--- RESULTADO: {outcome} ---")
    rclpy.shutdown()

if __name__ == "__main__":
    main()