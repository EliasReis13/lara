import google.generativeai as genai
import os

# Puxa a chave oculta do seu arquivo .env
chave_secreta = os.environ.get("GEMINI_API_KEY")

if not chave_secreta:
    print("Erro: Chave não encontrada no .env!")
else:
    genai.configure(api_key=chave_secreta)
    print("--- LISTA DE MODELOS DISPONÍVEIS ---")
    for m in genai.list_models():
        if 'generateContent' in m.supported_generation_methods:
            print(m.name)
    print("------------------------------------")
