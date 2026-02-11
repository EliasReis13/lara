import json
import os

def testar_amostra():
    caminho = "/root/tcc_ws/dataset_robocup_bill.jsonl"
    
    if not os.path.exists(caminho):
        print("Arquivo não encontrado!")
        return

    with open(caminho, "r", encoding="utf-8") as f:
        exemplos = [json.loads(linha) for linha in f]

    print(f"--- Testando {len(exemplos)} Gabaritos do BILL ---")
    
    for i, ex in enumerate(exemplos):
        print(f"\n[{i+1}] Comando: {ex['instruction']}")
        try:
            # Tenta carregar os JSONs para garantir que são válidos
            json.loads(ex['output_yasmin'])
            json.loads(ex['output_bt'])
            print("  ✅ JSONs de YASMIN e BT: Válidos!")
        except Exception as e:
            print(f"  ❌ Erro no JSON do exemplo {i+1}: {e}")

if __name__ == "__main__":
    testar_amostra()