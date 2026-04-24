"""Agente de Behavior Tree orientado por LLM.

Este modulo demonstra como converter um comando em linguagem natural para
uma representacao JSON de BT e montar a arvore executavel localmente.
"""
import rclpy
import json
import os
import google.generativeai as genai
import py_trees


class AcaoGenerica(py_trees.behaviour.Behaviour):
    """Nodo de acao generica para compor a BT dinamica."""

    def __init__(self, name: str = "AcaoGenerica"):
        super().__init__(name=name)

    def update(self):
        """Executa um tick de sucesso para acao mock.

        Returns:
            py_trees.common.Status: Resultado do tick.
        """
        return py_trees.common.Status.SUCCESS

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


def gerar_bt_json(comando_usuario: str) -> dict:
    """Gera JSON de Behavior Tree a partir de comando natural.

    Args:
        comando_usuario: Comando do usuario em linguagem natural.

    Returns:
        dict: Arvore em formato JSON.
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
    """Monta recursivamente a BT executavel a partir do JSON.

    Args:
        dados: Dicionario representando um nodo da arvore.

    Returns:
        py_trees.behaviour.Behaviour: Nodo da BT correspondente.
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
    """Executa geracao e simulacao local de Behavior Tree."""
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