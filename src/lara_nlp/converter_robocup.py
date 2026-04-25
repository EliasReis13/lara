"""Gera arquivo de comandos RoboCup@Home e converte para JSONL de treino.

``gerar_comandos`` invoca o gerador externo sob ``CommandGenerator/`` via
``subprocess`` (o código desse diretório não faz parte deste módulo). Em
seguida ``converter_para_jsonl`` produz linhas ``instruction`` /
``output_yasmin`` para o pipeline LARA.

Paths:
    Saídas ficam ao lado deste script: ``comandos_robocup.txt`` e
    ``dataset_robocup_novo.jsonl``.
"""
import json
import os
import subprocess

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DIR_GERADOR = os.path.join(BASE_DIR, "CommandGenerator")
TXT_SAIDA = os.path.join(BASE_DIR, "comandos_robocup.txt")
JSONL_SAIDA = os.path.join(BASE_DIR, "dataset_robocup_novo.jsonl")

NUM_COMANDOS = 100
_SUBPROCESS_TIMEOUT_S = 10


def gerar_comandos() -> None:
    """Chama o gerador RoboCup em loop e acumula comandos em ``TXT_SAIDA``.

    Para cada iteração, executa o ``main`` do pacote
    ``robocupathome_generator`` com ``PYTHONPATH`` apontando para
    ``CommandGenerator/src``, interpreta ``stdout`` heuristicamente e grava
    uma linha por comando válido.

    Note:
        Erros por iteração são impressos e o loop continua.
    """
    print(f"📡 Gerando {NUM_COMANDOS} comandos...")
    print(f"📂 Salvando em: {TXT_SAIDA}")

    with open(TXT_SAIDA, "w", encoding="utf-8") as f:
        for i in range(1, NUM_COMANDOS + 1):
            try:
                data_path = os.path.join(DIR_GERADOR, "data")
                cmd = [
                    'python3', '-c',
                    'from robocupathome_generator.generator import main; main()',
                    '-d', data_path,
                ]

                env = os.environ.copy()
                env["PYTHONPATH"] = os.path.join(DIR_GERADOR, "src")

                processo = subprocess.run(
                    cmd,
                    cwd=DIR_GERADOR,
                    env=env,
                    input='1\nq\n',
                    text=True,
                    capture_output=True,
                    timeout=_SUBPROCESS_TIMEOUT_S,
                )

                linhas = [
                    l.strip() for l in processo.stdout.split('\n') if l.strip()]
                comando_limpo = ""
                for linha in reversed(linhas):
                    if len(linha) > 15 and ':' not in linha and '---' not in linha:
                        comando_limpo = linha
                        break

                if comando_limpo:
                    f.write(comando_limpo + "\n")
                    f.flush()
                    print(f"🤖 [{i:02d}/{NUM_COMANDOS}] Gerado: {comando_limpo}")

            except (OSError, subprocess.SubprocessError, ValueError) as e:
                print(f"❌ Erro no comando {i}: {e}")

    print("✅ Fase de geração concluída.")


def converter_para_jsonl() -> None:
    """Lê ``TXT_SAIDA`` e grava ``JSONL_SAIDA`` com placeholder ``output_yasmin``.

    Cada linha não vazia vira um objeto JSON com ``instruction`` e
    ``output_yasmin`` igual a ``"{}"`` até anotação manual ou outro pipeline.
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
