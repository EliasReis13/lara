import re

import ollama


class ContextualQuestionAnswering:
    def __init__(self, model="phi3.5"):  # new model, heavier but smarter
        # def __init__(self, model="qwen2.5:0.5b"):  # old model

        self.model = model
        self.history = [{"role": "system", "content": ""}]
        self.complement = (
            "Answer ONLY based on the provided context. "
            "Be tolerant of minor spelling errors. "
            "GENERATE EXACTLY 2-3 SHORT SENTENCES. STOP AFTER 3 SENTENCES. "
            "Use simple, direct language. No unnecessary details. "
            "Answer the question now: "
        )

        # "You ARE the robot BILL, that answers questions based ONLY on the provided context"
        # " and speak about yourself in first person. Be tolerant of minor spelling errors."
        # " Answer QUICKLY and NEVER generate more than 1 short phrase focused on"
        # " answering the following question: "  # EXIBITION

    def load_context_from_file(self, filename):
        with open(filename, "r") as file:
            context = file.read()
            # contexto vai como user, não como system
            self.history.append({"role": "user", "content": context})

    def update_context(self, new_message):
        self.history.append({"role": "user", "content": new_message})  # Adiciona pergunta/entrada do usuário no histórico

    def clean_answer(self, answer):
        answer = re.sub(r"^(There is no mention of.*?RoboCup.*?Home competition.*?realistic home environment)", "", answer)
        answer = re.sub(r"^.*?the goal of RoboCup.*?and others", "", answer)
        answer = re.sub(r"(?:\s+|\n+)", " ", answer).strip()
        return answer.strip()

    def ask_question(self, question):
        full_question = self.complement + question + "?"
        self.update_context(full_question)

        response = ollama.chat(model=self.model, messages=self.history)

        answer = response["message"]["content"]
        cleaned_answer = self.clean_answer(answer)

        # salva no histórico
        self.history.append({"role": "assistant", "content": cleaned_answer})

        # Limpar o histórico depois de cada pergunta/resposta
        self.history = self.history[:1]

        print(f"Resposta Ollama: {cleaned_answer}")
        # print(f"\n\nPrompt: {full_question}\n\n")
        return cleaned_answer


# ----------------- USO -----------------
# assistant = ContextualQuestionAnswering()
# assistant.load_context_from_file("text.txt")
# assistant.ask_question("what happenned in 1998")
