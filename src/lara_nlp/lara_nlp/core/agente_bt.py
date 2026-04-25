"""Agente de Behavior Tree orientado por LLM (Gemini).

Demonstra conversão de linguagem natural para JSON de BT e montagem de uma
árvore executável com ``py_trees``. Requer API Gemini.

Environment:
    GEMINI_API_KEY: Chave usada na inicialização do cliente Google Generative AI.
"""
import json
import os

import google.generativeai as genai
import py_trees
import rclpy

CHAVE_API = os.environ.get("GEMINI_API_KEY")
if not CHAVE_API:
    raise ValueError("GEMINI_API_KEY nao encontrada no ambiente.")

genai.configure(api_key=CHAVE_API)
MODELO_LLM = genai.GenerativeModel("gemini-2.5-flash")


class AcaoGenerica(py_trees.behaviour.Behaviour):
    """Nó de ação genérica usada como folha na BT montada a partir do JSON."""

    def __init__(self, name: str = "AcaoGenerica") -> None:
        super().__init__(name=name)

    def update(self) -> py_trees.common.Status:
        """Retorna sucesso imediato (comportamento simulado).

        Returns:
            ``SUCCESS`` em todo tick.
        """
        return py_trees.common.Status.SUCCESS


def extrair_json_resposta(texto: str) -> dict:
    """Remove cercas Markdown e decodifica o JSON retornado pelo modelo.

    Args:
        texto: Resposta textual bruta do Gemini.

    Returns:
        Objeto Python correspondente ao JSON.

    Raises:
        json.JSONDecodeError: Se o texto não for JSON válido após limpeza.
    """
    texto_limpo = texto.replace("```json", "").replace("```", "").strip()
    return json.loads(texto_limpo)


def gerar_bt_json(comando_usuario: str) -> dict:
    """Gera a especificação JSON da Behavior Tree a partir do comando.

    Args:
        comando_usuario: Comando em linguagem natural.

    Returns:
        Dicionário com nós ``Sequence`` / ``Fallback`` / ``Acao``.

    Raises:
        json.JSONDecodeError: Se a resposta do modelo não for JSON válido.
    """
    print(f"\n[CEREBRO-BT] Analisando: '{comando_usuario}'...")

    prompt = f"""
    Voce e o arquiteto de Behavior Trees do robo BILL.
    Converta o comando em uma arvore no formato JSON.

    Acoes disponiveis: "NavegarCozinha", "VerificarPessoa", "DizerOla", "VoltarBase".
    Tipos de nos: "Sequence" (roda todos), "Fallback" (roda ate um dar certo).

    Comando: "{comando_usuario}"

    Retorne APENAS o JSON puro:
    {{
      "tipo": "Sequence/Fallback",
      "filhos": [
        {{"tipo": "Acao", "nome": "NomeDaAcao"}},
        {{"tipo": "Sequence", "filhos": [...]}}
      ]
    }}
    """
    resposta = MODELO_LLM.generate_content(prompt)
    return extrair_json_resposta(resposta.text)


def montar_arvore_recursiva(dados: dict) -> py_trees.behaviour.Behaviour:
    """Monta recursivamente a BT executável a partir do JSON.

    Args:
        dados: Dicionário com chave ``tipo`` (``Acao``, ``Sequence`` ou
            ``Fallback``) e, quando aplicável, ``filhos`` ou ``nome``.

    Returns:
        Instância de ``py_trees`` correspondente ao subárvore.

    Raises:
        KeyError: Se faltar ``tipo`` ou estrutura esperada para o tipo dado.
    """
    if dados["tipo"] == "Acao":
        return AcaoGenerica(name=dados["nome"])

    no = (
        py_trees.composites.Sequence(name="Seq")
        if dados["tipo"] == "Sequence"
        else py_trees.composites.Selector(name="Sel")
    )
    for filho in dados["filhos"]:
        no.add_child(montar_arvore_recursiva(filho))
    return no


def main() -> None:
    """Gera uma BT via LLM, faz ticks locais e encerra o contexto ROS."""
    rclpy.init()
    comando = (
        "Va na cozinha e procure alguem. Se achar, diga oi. "
        "Se nao achar ninguem, volte para a base."
    )

    try:
        arvore_json = gerar_bt_json(comando)
        raiz = montar_arvore_recursiva(arvore_json)
        arvore = py_trees.trees.BehaviourTree(raiz)

        print("--- EXECUTANDO BEHAVIOR TREE ---")
        for _ in range(10):
            arvore.tick()
            if raiz.status == py_trees.common.Status.SUCCESS:
                break

    except Exception as e:
        print(f"Erro: {e}")
    finally:
        rclpy.shutdown()


if __name__ == "__main__":
    main()
