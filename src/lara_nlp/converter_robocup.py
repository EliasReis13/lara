"""Modulo converter_robocup.

Este modulo faz parte da implementacao do projeto LARA.
"""
import os
import subprocess
import json
import sys

# Configurações de Caminhos Automáticos
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DIR_GERADOR = os.path.join(BASE_DIR, "CommandGenerator")
TXT_SAIDA = os.path.join(BASE_DIR, "comandos_robocup.txt")
JSONL_SAIDA = os.path.join(BASE_DIR, "dataset_robocup_novo.jsonl")

NUM_COMANDOS = 100

def gerar_comandos():
    """Executa gerar_comandos.
    
    Returns:
        Retorno da funcao, quando aplicavel.
    """
    print(f"📡 Gerando {NUM_COMANDOS} comandos...")
    print(f"📂 Salvando em: {TXT_SAIDA}")
    
    # Abrimos o arquivo com 'w+' e garantimos o fechamento
    with open(TXT_SAIDA, "w", encoding="utf-8") as f:
        for i in range(1, NUM_COMANDOS + 1):
            try:
                data_path = os.path.join(DIR_GERADOR, "data")
                cmd = ['python3', '-c', 'from robocupathome_generator.generator import main; main()', '-d', data_path]
                
                env = os.environ.copy()
                env["PYTHONPATH"] = os.path.join(DIR_GERADOR, "src")
                
                processo = subprocess.run(
                    cmd, 
                    cwd=DIR_GERADOR, 
                    env=env, 
                    input='1\nq\n', 
                    text=True, 
                    capture_output=True,
                    timeout=10 # Evita travamentos infinitos
                )

                linhas = [l.strip() for l in processo.stdout.split('\n') if l.strip()]
                comando_limpo = ""
                for linha in reversed(linhas):
                    if len(linha) > 15 and ':' not in linha and '---' not in linha:
                        comando_limpo = linha
                        break

                if comando_limpo:
                    f.write(comando_limpo + "\n")
                    f.flush() # Força a gravação no disco IMEDIATAMENTE
                    print(f"🤖 [{i:02d}/{NUM_COMANDOS}] Gerado: {comando_limpo}")
                
            except Exception as e:
                print(f"❌ Erro no comando {i}: {e}")

    print("✅ Fase de geração concluída.")

def converter_para_jsonl():
    """Executa converter_para_jsonl.
    
    Returns:
        Retorno da funcao, quando aplicavel.
    """
    print(f"🔄 Convertendo para JSONL em: {JSONL_SAIDA}")
    if not os.path.exists(TXT_SAIDA) or os.path.getsize(TXT_SAIDA) == 0:
        print("❌ Erro: O arquivo .txt está vazio ou não existe!")
        return

    contagem = 0
    with open(TXT_SAIDA, 'r', encoding="utf-8") as f_in, \
         open(JSONL_SAIDA, 'w', encoding="utf-8") as f_out:
        for linha in f_in:
            comando = linha.strip()
            if comando:
                dado = {"instruction": comando, "output_yasmin": "{}"}
                f_out.write(json.dumps(dado) + '\n')
                contagem += 1
    
    print(f"🚀 Sucesso! {contagem} comandos prontos no JSONL.")

if __name__ == "__main__":
    gerar_comandos()
    converter_para_jsonl()