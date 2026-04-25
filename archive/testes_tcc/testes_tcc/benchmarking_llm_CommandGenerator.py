"""Benchmark legado: comandos GPSR sintéticos + validação JSON YASMIN/BT.

Usa ``CommandGenerator`` local e Gemini; caminhos de dados apontam para layout
Docker histórico (``/root/tcc_ws/...``).

Environment:
    GEMINI_API_KEY: Cliente Google Generative AI.
"""
import os
import json
import google.generativeai as genai
# Importação correta do subpacote
from .robocupathome_generator.gpsr_commands import CommandGenerator
from .robocupathome_generator.generator import parse_names, parse_locations, parse_rooms, parse_objects, read_data

def main():
    """Carrega dados do gerador, produz comandos e imprime métricas YASMIN/BT."""
    CHAVE_API = os.environ.get("GEMINI_API_KEY")
    genai.configure(api_key=CHAVE_API)
    modelo = genai.GenerativeModel('gemini-2.5-flash')

    # Caminho absoluto para os dados (focado no ambiente Docker)
    data_dir = "/root/tcc_ws/src/testes_tcc/testes_tcc/data"
    
    try:
        names = parse_names(read_data(f"{data_dir}/names/names.md"))
        locs, plcmts = parse_locations(read_data(f"{data_dir}/maps/location_names.md"))
        rooms = parse_rooms(read_data(f"{data_dir}/maps/room_names.md"))
        objs, cats_p, cats_s = parse_objects(read_data(f"{data_dir}/objects/objects.md"))

        gen_oficial = CommandGenerator(names, locs, plcmts, rooms, objs, cats_p, cats_s)
        
        print(f"\n{'Comando RoboCup (GPSR)':<60} | {'YASMIN':<10} | {'BT':<10}")
        print("-" * 85)

        for _ in range(10):
            cmd = gen_oficial.generate_command_start()
            res_yas = avaliar_prompt(modelo, "YASMIN (FSM)", cmd)
            res_bt = avaliar_prompt(modelo, "Behavior Tree", cmd)
            print(f"{cmd[:58]:<60} | {res_yas:<10} | {res_bt:<10}")
    except Exception as e:
        print(f"Erro ao carregar gerador: {e}")

def avaliar_prompt(modelo, arquitetura, comando):
    """Gera JSON com few-shot por arquitetura e retorna SUCESSO/FALHA após parse.

    Args:
        modelo: Instância ``GenerativeModel`` configurada.
        arquitetura: ``YASMIN`` ou Behavior Tree (substring no prompt).
        comando: Comando GPSR em texto.

    Returns:
        ``"SUCESSO"`` ou ``"FALHA"`` conforme ``json.loads`` na resposta limpa.
    """
    acoes = "ir, pegar, encontrar, entregar, falar, responder, cumprimentar, seguir, guiar"
    
    # Criando exemplos de estrutura (Few-Shot)
    if "YASMIN" in arquitetura:
        exemplo = """
        Exemplo: "find a fruit in the bedroom then deliver it to me"
        JSON: {
          "initial_state": "EncontrarFrutaQuarto",
          "states": {
            "EncontrarFrutaQuarto": {"transitions": {"sucesso": "PegarObjeto"}},
            "PegarObjeto": {"transitions": {"sucesso": "NavegarOperador"}},
            "NavegarOperador": {"transitions": {"chegou": "EntregarObjeto"}},
            "EntregarObjeto": {"transitions": {"concluido": "final"}}
          }
        }
        """
        
    else:
        exemplo = """
        Exemplo: "Vá para a cozinha e pegue a maçã."
        JSON: {
          "tipo": "Sequence",
          "filhos": [
            {"tipo": "Acao", "nome": "NavegarCozinha"},
            {"tipo": "Acao", "nome": "PegarObjeto"}
          ]
        }
        """

    prompt = f"""
    Analise o comando de robótica passo a passo:
    1. Identifique a localização mencionada.
    2. Identifique o objeto ou pessoa alvo.
    3. Mapeie para as ações: {acoes}.
    
    Com base nisso, gere o JSON para {arquitetura}.
    
    Comando: '{comando}'
    Retorne APENAS o JSON puro.
    """
    
    try:
        response = modelo.generate_content(prompt)
        # Limpeza de markdown caso o LLM retorne blocos de código
        raw = response.text.replace('```json', '').replace('```', '').strip()
        json.loads(raw)
        return "SUCESSO"
    except Exception:
        return "FALHA"

if __name__ == "__main__":
    main()