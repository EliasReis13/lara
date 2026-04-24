"""Agente YASMIN orientado por LLM.

Este modulo demonstra a geracao de uma FSM YASMIN a partir de linguagem
natural usando Gemini, seguida da execucao local dos estados mapeados.
"""
import rclpy
import json
import time
import os
import google.generativeai as genai
from rclpy.node import Node
from yasmin import State, StateMachine

CHAVE_API = os.environ.get("GEMINI_API_KEY")

if not CHAVE_API:
    raise ValueError("GEMINI_API_KEY nao encontrada no ambiente.")

genai.configure(api_key=CHAVE_API)
MODELO_LLM = genai.GenerativeModel("gemini-2.5-flash")


def extrair_json_resposta(texto: str) -> dict:
    """Normaliza resposta do LLM e converte para dicionario.

    Args:
        texto: Texto bruto retornado pelo modelo.

    Returns:
        dict: Conteudo JSON decodificado.
    """
    texto_limpo = texto.replace("```json", "").replace("```", "").strip()
    return json.loads(texto_limpo)


class NavegarCozinha(State):
    """Estado que simula navegacao para cozinha."""

    def __init__(self):
        super().__init__(outcomes=["chegou", "falhou"])

    def execute(self, blackboard):
        """Executa o estado de navegacao.

        Args:
            blackboard: Quadro compartilhado de estados YASMIN.

        Returns:
            str: Resultado da transicao do estado.
        """
        print(">> [BILL] Navegando para a Cozinha...")
        time.sleep(1)
        return "chegou"


class VerificarPessoa(State):
    """Estado que simula verificacao de pessoa no ambiente."""

    def __init__(self):
        super().__init__(outcomes=["viu_pessoa", "ninguem"])

    def execute(self, blackboard):
        """Executa o estado de verificacao.

        Args:
            blackboard: Quadro compartilhado de estados YASMIN.

        Returns:
            str: Resultado da transicao do estado.
        """
        print(">> [BILL] Escaneando ambiente...")
        time.sleep(1)
        return "ninguem"


class DizerOla(State):
    """Estado que simula fala do robo."""

    def __init__(self):
        super().__init__(outcomes=["concluido"])

    def execute(self, blackboard):
        """Executa o estado de fala.

        Args:
            blackboard: Quadro compartilhado de estados YASMIN.

        Returns:
            str: Resultado da transicao do estado.
        """
        print(">> [BILL] Dizendo: 'Ola!'")
        return "concluido"


class VoltarBase(State):
    """Estado que simula retorno para base."""

    def __init__(self):
        super().__init__(outcomes=["concluido"])

    def execute(self, blackboard):
        """Executa o estado de retorno.

        Args:
            blackboard: Quadro compartilhado de estados YASMIN.

        Returns:
            str: Resultado da transicao do estado.
        """
        print(">> [BILL] Voltando para a base...")
        return "concluido"


MAPA_DE_CLASSES = {
    "NavegarCozinha": NavegarCozinha,
    "VerificarPessoa": VerificarPessoa,
    "DizerOla": DizerOla,
    "VoltarBase": VoltarBase,
}


def gerar_json_do_llm(comando_usuario: str) -> dict:
    """Gera estrutura JSON de FSM a partir de comando natural.

    Args:
        comando_usuario: Comando em linguagem natural.

    Returns:
        dict: Estrutura da FSM no formato esperado pelo YASMIN.
    """
    print(f"\n[CEREBRO] Pensando sobre o comando: '{comando_usuario}'...")

    prompt_sistema = f"""
    Voce e o cerebro do robo BILL rodando ROS 2.
    Transforme o comando natural do usuario em uma Maquina de Estados YASMIN no formato JSON.

    Acoes (classes) disponiveis:
    - NavegarCozinha (retorna: "chegou", "falhou")
    - VerificarPessoa (retorna: "viu_pessoa", "ninguem")
    - DizerOla (retorna: "concluido")
    - VoltarBase (retorna: "concluido")

    Comando do usuario: "{comando_usuario}"

    Retorne APENAS o JSON puro, sem blocos markdown.
    Formato estrito:
    {{
      "initial_state": "NomeDoEstado",
      "machine_outcomes": ["missao_finalizada"],
      "states": {{
        "NomeDoEstado": {{
          "transitions": {{"retorno_da_acao": "ProximoEstado"}}
        }}
      }}
    }}
    """

    resposta = MODELO_LLM.generate_content(prompt_sistema)
    return extrair_json_resposta(resposta.text)


def main() -> None:
    """Executa fluxo de geracao e execucao de FSM dinamica."""
    rclpy.init()

    Node("agente_yasmin")
    comando_teste = (
        "Va para a cozinha verificar se tem alguem. Se tiver, de um oi. "
        "Se falhar na ida ou se nao tiver ninguem, aborte e volte pra base."
    )

    try:
        dados_json = gerar_json_do_llm(comando_teste)
        print("\n[CEREBRO] JSON gerado com sucesso. Montando FSM...\n")

        sm = StateMachine(outcomes=dados_json.get("machine_outcomes", ["missao_finalizada"]))
        estado_inicial = dados_json.get("initial_state")
        dicionario_estados = dados_json.get("states", {})

        def adicionar_estado(nome: str, info: dict) -> None:
            """Adiciona estado ao StateMachine dinamico.

            Args:
                nome: Nome do estado no mapa.
                info: Definicao do estado com transicoes.
            """
            instancia = MAPA_DE_CLASSES[nome]()
            sm.add_state(nome, instancia, transitions=info.get("transitions", {}))

        if estado_inicial in dicionario_estados:
            adicionar_estado(estado_inicial, dicionario_estados[estado_inicial])
            
        for nome, info in dicionario_estados.items():
            if nome != estado_inicial:
                adicionar_estado(nome, info)

        print("--- INICIANDO MISSAO ---")
        resultado = sm()
        print(f"--- MISSAO CONCLUIDA: {resultado} ---")

    except json.JSONDecodeError:
        print("\n[ERRO] O LLM nao retornou JSON valido.")
    except Exception as e:
        print(f"\n[ERRO CRITICO]: {e}")

    finally:
        rclpy.shutdown()


if __name__ == "__main__":
    main()