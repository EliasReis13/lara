"""Demonstração mínima de Behavior Tree em Python puro (console).

Usado como entry point ``bt_test`` no pacote legado ``testes_tcc``.
"""
import time

# --- Engine BT Simples ---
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
        print(f">> [BT Action] {self.name}")
        return self.func()

class Sequence(Node): # E Lógico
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

class Selector(Node): # OU Lógico (Fallback)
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

# --- Ações ---
def nav():
    """Executa acao de navegacao."""
    time.sleep(1)
    return "SUCCESS"

def ver(): 
    """Executa verificacao de pessoa no ambiente."""
    print("   (Sensor: Nenhuma pessoa!)"); 
    return "FAILURE" # Forçando falha para testar reatividade

def falar():
    """Executa acao de fala do robo."""
    print("   BILL: Olá!")
    return "SUCCESS"

def base():
    """Executa retorno do robo para base."""
    print("   BILL: Voltando pra base...")
    return "SUCCESS"

# --- Main ---
def main():
    # Montando a Árvore (Hierárquica)
    # Lógica: Navegar E (Falar OU Voltar pra Base)
    """Executa main.
    
    Returns:
        Retorno da funcao, quando aplicavel.
    """
    root = Sequence([
        Action("Navegar", nav),
        Selector([
            Sequence([Action("Ver", ver), Action("Falar", falar)]),
            Action("Voltar Base", base)
        ])
    ])

    print("--- INICIANDO BEHAVIOR TREE ---")
    root.tick()

if __name__ == "__main__":
    main()