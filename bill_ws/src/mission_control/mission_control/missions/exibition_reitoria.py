from enum import Enum, auto
from mission_control.missions.mission import Mission

class ExibitionReitoria(Mission):
    class Steps(Enum):
        INTRODUCE = auto()
        RECOGNIZE_FACE = auto()
        GREET_PERSON = auto()
        FINISH = auto()

    def __init__(self, logger, node):
        super().__init__(logger=logger, node=node)
        self.current_step = self.Steps.INTRODUCE

        self.person_name = None
        self.recognized_names: list[str] = None
        self.current_name_counter = 0
        self.custom_messages = CustomMessages()
    

    def execute(self):
        match(self.current_step):
            case self.Steps.INTRODUCE:
                custom_message = "Olá! Meu nome é Bill! Sejam muito bem-vindos! É um prazer recebê-los."
                has_spoken = self.skills_manager.execute('Speak', text=custom_message)
                if has_spoken:
                    self.current_step = self.Steps.RECOGNIZE_FACE  # Próximo passo é RECOGNIZE_FACE

            case self.Steps.RECOGNIZE_FACE:
                has_recognized = self.skills_manager.execute('RecognizeFaces')
                if has_recognized:
                    self.recognized_faces = self.skills_manager.get_skill_object('RecognizeFaces').get_recognized_faces()
                    self.recognized_names = [i.name for i in self.recognized_faces if i.name != "Unknown"]
                    self.current_step = self.Steps.GREET_PERSON

            case self.Steps.GREET_PERSON:
                if len(self.recognized_faces) > 0:
                    if self.current_name_counter < len(self.recognized_names):
                        custom_message = self.custom_messages.get_message(self.recognized_names[self.current_name_counter])
                        has_spoken = self.skills_manager.execute('Speak', text=custom_message)
                        if has_spoken:
                            self.current_name_counter += 1
                    else:
                        self.current_step = self.Steps.FINISH
                else:
                    has_spoken = self.skills_manager.execute('Speak', text=f'Não consegui reconhecer ninguém')
                    if has_spoken:
                        self.current_step = self.Steps.RECOGNIZE_FACE

            case self.Steps.FINISH:
                has_spoken = self.skills_manager.execute('Speak', text='Obrigado! Para mais informações, fale com os estudantes do ACSO!')
                if has_spoken:
                    exit(0)


class CustomMessages():
    def __init__(self):
        pass

    def get_message(self, nome: str):

        if nome in "Adriana Marmori":
            return "Olá Magnífica Reitora Professora Doutora Adriana Marmori!"
        
        elif nome in "Antonio Atta":
            return "Olá excelentíssimo professor doutor Antônio Atta!"
        
        elif nome in "Josemar Rodrigues":
            return "Olá professor doutor Josemar Rodrigues"
        
        elif nome in "Ana Patricia":
            return "Olá professora doutora Ana Patrícia!"
        
        elif nome in "Jeronimo Rodrigues":
            return "Olá vosso excelêntissímo governador do estado da Bahia Jerônimo Rodrigues!"
        
        elif nome in "Pedro Daniel": 
            return "Olá vossa senhoria chefe de gabinete da reitoria da UNEB Pedro Daniel!"
        
        elif nome in "Luciana Santos":
            return "Olá excelentíssima senhora ministra da ciência tecnologia e inovação!"
        
        elif nome in "André Joazeiro":
            return "Olá excelentíssimo secretário da ciência tecnologia e inovação da Bahia André Joazeiro!"
        
        elif nome in "Dayse Lago":
            return "Olá excelentíssima senhora vice reitora Dayse Lago!"

        elif nome in "Tania Hetkowski": 
            return "Olá senhora pró reitora Tania Hetkowski!"

    