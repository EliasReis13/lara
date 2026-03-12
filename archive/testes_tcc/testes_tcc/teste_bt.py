import time

# --- Engine BT Simples ---
class Node:
    def tick(self): raise NotImplementedError

class Action(Node):
    def __init__(self, name, func):
        self.name = name; self.func = func
    def tick(self):
        print(f">> [BT Action] {self.name}")
        return self.func()

class Sequence(Node): # E Lógico
    def __init__(self, children): self.children = children
    def tick(self):
        for c in self.children:
            if c.tick() != "SUCCESS": return "FAILURE"
        return "SUCCESS"

class Selector(Node): # OU Lógico (Fallback)
    def __init__(self, children): self.children = children
    def tick(self):
        for c in self.children:
            if c.tick() == "SUCCESS": return "SUCCESS"
        return "FAILURE"

# --- Ações ---
def nav(): time.sleep(1); return "SUCCESS"
def ver(): 
    print("   (Sensor: Nenhuma pessoa!)"); 
    return "FAILURE" # Forçando falha para testar reatividade
def falar(): print("   BILL: Olá!"); return "SUCCESS"
def base(): print("   BILL: Voltando pra base..."); return "SUCCESS"

# --- Main ---
def main():
    # Montando a Árvore (Hierárquica)
    # Lógica: Navegar E (Falar OU Voltar pra Base)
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