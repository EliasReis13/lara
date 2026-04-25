"""Agente YASMIN (FSM) orientado por LLM e execução local via biblioteca ``yasmin``.

Gera JSON de máquina de estados com Gemini, instancia estados Python pré-definidos
e executa um ``StateMachine``. Depende do pacote externo ``yasmin`` (não confundir
com o diretório excluído da revisão do repositório).

Environment:
    GEMINI_API_KEY: Chave para chamadas ao modelo Gemini.
"""
import json
import os
import time
from typing import Any, Dict

import google.generativeai as genai
import rclpy
from rclpy.node import Node
from yasmin import State, StateMachine

CHAVE_API = os.environ.get("GEMINI_API_KEY")

if not CHAVE_API:
    raise ValueError("GEMINI_API_KEY nao encontrada no ambiente.")

genai.configure(api_key=CHAVE_API)
MODELO_LLM = genai.GenerativeModel("gemini-2.5-flash")


def extrair_json_resposta(texto: str) -> dict:
    """Remove cercas Markdown e decodifica o JSON retornado pelo modelo.

    Args:
        texto: Resposta textual bruta do Gemini.

    Returns:
        Objeto Python correspondente ao JSON da FSM.

    Raises:
        json.JSONDecodeError: Se o texto não for JSON válido após limpeza.
    """
    texto_limpo = texto.replace("```json", "").replace("```", "").strip()
    return json.loads(texto_limpo)


class NavegarCozinha(State):
    """Estado que simula navegação para a cozinha."""

    def __init__(self) -> None:
        super().__init__(outcomes=["chegou", "falhou"])

    def execute(self, blackboard: Any) -> str:
        """Aguarda brevemente e retorna ``chegou``.

        Args:
            blackboard: Quadro compartilhado YASMIN (não usado aqui).

        Returns:
            Nome do outcome ``chegou``.
        """
        print(">> [ROBOT] Navegando para a Cozinha...")
        time.sleep(1)
        return "chegou"


class VerificarPessoa(State):
    """Estado que simula verificação de pessoa no ambiente."""

    def __init__(self) -> None:
        super().__init__(outcomes=["viu_pessoa", "ninguem"])

    def execute(self, blackboard: Any) -> str:
        """Aguarda brevemente e retorna ``ninguem`` (cenário fixo de demo).

        Args:
            blackboard: Quadro compartilhado YASMIN.

        Returns:
            Outcome ``ninguem`` neste protótipo.
        """
        print(">> [ROBOT] Escaneando ambiente...")
        time.sleep(1)
        return "ninguem"


class DizerOla(State):
    """Estado que simula fala do robô."""

    def __init__(self) -> None:
        super().__init__(outcomes=["concluido"])

    def execute(self, blackboard: Any) -> str:
        """Registra fala e conclui.

        Args:
            blackboard: Quadro compartilhado YASMIN.

        Returns:
            Outcome ``concluido``.
        """
        print(">> [ROBOT] Dizendo: 'Ola!'")
        return "concluido"


class VoltarBase(State):
    """Estado que simula retorno à base."""

    def __init__(self) -> None:
        super().__init__(outcomes=["concluido"])

    def execute(self, blackboard: Any) -> str:
        """Registra retorno à base.

        Args:
            blackboard: Quadro compartilhado YASMIN.

        Returns:
            Outcome ``concluido``.
        """
        print(">> [ROBOT] Voltando para a base...")
        return "concluido"


MAPA_DE_CLASSES: Dict[str, type] = {
    "NavegarCozinha": NavegarCozinha,
    "VerificarPessoa": VerificarPessoa,
    "DizerOla": DizerOla,
    "VoltarBase": VoltarBase,
}


def gerar_json_do_llm(comando_usuario: str) -> dict:
    """Gera a especificação JSON da FSM a partir do comando em linguagem natural.

    Args:
        comando_usuario: Instrução descrevendo a missão.

    Returns:
        Dicionário com ``initial_state``, ``machine_outcomes`` e ``states``.

    Raises:
        json.JSONDecodeError: Se a resposta do modelo não for JSON válido.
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
    """Gera FSM via LLM, monta ``StateMachine`` e executa uma passagem."""
    rclpy.init()

    Node("agente_yasmin")
    comando_teste = (
        "Va para a cozinha verificar se tem alguem. Se tiver, de um oi. "
        "Se falhar na ida ou se nao tiver ninguem, aborte e volte pra base."
    )

    try:
        dados_json = gerar_json_do_llm(comando_teste)
        print("\n[CEREBRO] JSON gerado com sucesso. Montando FSM...\n")

        sm = StateMachine(
            outcomes=dados_json.get("machine_outcomes", ["missao_finalizada"]))
        estado_inicial = dados_json.get("initial_state")
        dicionario_estados = dados_json.get("states", {})

        def adicionar_estado(nome: str, info: dict) -> None:
            """Registra um estado e suas transições na máquina.

            Args:
                nome: Chave do estado em ``MAPA_DE_CLASSES``.
                info: Bloco JSON com pelo menos ``transitions``.

            Raises:
                KeyError: Se ``nome`` não existir em ``MAPA_DE_CLASSES``.
            """
            instancia = MAPA_DE_CLASSES[nome]()
            sm.add_state(
                nome, instancia, transitions=info.get("transitions", {}))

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
