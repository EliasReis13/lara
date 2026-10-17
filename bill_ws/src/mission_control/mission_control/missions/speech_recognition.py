from enum import Enum, auto
from mission_control.missions.mission import Mission
from mission_control.context.answer_qwen import ContextualQuestionAnswering
from ament_index_python.packages import get_package_share_directory
from mission_control.generate_pdf.save_pdf import SavePDF
import os

class SpeechRecognition(Mission):
    QUESTION_LIMIT = 6

    class Steps(Enum):
        START = 0
        ASK_FOR_QUESTION = auto()
        HEAR_QUESTION = auto()
        ELABORATE_ANSWER = auto()
        SPEAK_ANSWER = auto()
        END = auto()

    @property
    def required_services(self) -> list[str]:
        return ['hear', 'speak']
    
    def __init__(self, logger, node):
        super().__init__(logger=logger, node=node)
        self.current_step = self.Steps.START
        self.flow_finished = False
        self.question_counter = 0 

        self.share_directory = get_package_share_directory('mission_control')
        self.qna = ContextualQuestionAnswering()
        self.pdf_saver = SavePDF(mission_name="Verbal Interaction")

        self.reset_flow()

    def reset_flow(self):
        self.question = None
        self.answer = None
        self.qna.load_context_from_file(f"{self.share_directory}/vitoria.txt")
        # self.qna.load_context_from_file(f"{self.share_directory}/bill.txt") # EXIBITION

    def execute(self):
        if self.flow_finished:
            return True

        match self.current_step:
            case self.Steps.START:
                if self.skills_manager.execute('Speak', text='Hello, my name is Bill.'):
                    self.current_step = self.Steps.ASK_FOR_QUESTION

            case self.Steps.ASK_FOR_QUESTION:
                if self.skills_manager.execute('Speak', text='Please ask me a question.'):
                    self.current_step = self.Steps.HEAR_QUESTION

            case self.Steps.HEAR_QUESTION:
                if self.skills_manager.execute('Hear'):
                    self.question = self.skills_manager.get_skill_object('Hear').get_heard_text()
                    self.current_step = self.Steps.ELABORATE_ANSWER
                        
            case self.Steps.ELABORATE_ANSWER:
                self.answer = self.qna.ask_question(self.question)
                self.pdf_saver.add_qna(self.question, self.answer)
                self.current_step = self.Steps.SPEAK_ANSWER

            case self.Steps.SPEAK_ANSWER:
                if self.skills_manager.execute('Speak', text=self.answer):
                    self.reset_flow()
                    self.question_counter += 1
                    if self.question_counter < self.QUESTION_LIMIT:
                        self.current_step = self.Steps.ASK_FOR_QUESTION
                    else:
                        self.current_step = self.Steps.END

            case self.Steps.END:
                if self.skills_manager.execute('Speak', text='Mission complete.'):
                    self.pdf_saver.generate_pdf()
                    self.flow_finished = True
                    return True

        return False
