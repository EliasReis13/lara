"""Lista modelos Google Generative AI com suporte a ``generateContent``.

Útil para depurar a chave ``GEMINI_API_KEY`` e descobrir IDs de modelo válidos.

Environment:
    GEMINI_API_KEY: Obrigatória; sem ela o script imprime erro e encerra.
"""
import os

import google.generativeai as genai


def main() -> None:
    """Configura a API e imprime nomes de modelos com ``generateContent``."""
    chave_secreta = os.environ.get("GEMINI_API_KEY")

    if not chave_secreta:
        print("Erro: Chave não encontrada no .env!")
        return

    genai.configure(api_key=chave_secreta)
    print("--- LISTA DE MODELOS DISPONÍVEIS ---")
    for m in genai.list_models():
        if 'generateContent' in m.supported_generation_methods:
            print(m.name)
    print("------------------------------------")


if __name__ == "__main__":
    main()
