from mission_control.skills.skill import Skill

class SkillsManager:

    def __init__(self, logger, node) -> None:
        self.current_skill_name:        str | None = None
        self.previous_skill_name:       str | None = None
        self.current_sub_skill_name:    str | None = None
        self.skills:                    dict[str, Skill] = {}
        self.logger = logger
        self.node = node

        self.create_skills()

    def create_skills(self):
        """
        Carrega manualmente as classes de Skill:
          1. Adicione o import da sua Skill abaixo
          2. Inclua a classe na lista `classes`
        """

        # Exemplo:
        # from my_skills import WalkSkill, GrabSkill

        from mission_control.skills.hear import Hear
        from mission_control.skills.speak import Speak
        from mission_control.skills.register_face import RegisterFace
        from mission_control.skills.recognize_faces import RecognizeFaces
        from mission_control.skills.recognize_object import RecognizeObject
        from mission_control.skills.recognize_empty_seats import RecognizeEmptySeat
        from mission_control.skills.recognize_object_position import RecognizeObjectPosition
        from mission_control.skills.spin import Spin
        from mission_control.skills.point import Point
        from mission_control.skills.go_to_location import GoToLocation
        from mission_control.skills.recognize_relative_position import RecognizeRelativePosition
        from mission_control.skills.go_to_person import GoToPerson
        # from mission_control.skills.initial_pose import InitPose
        # from mission_control.skills.system_manager import ManageSystem
        from mission_control.skills.recognize_pose import RecognizePose
        from mission_control.skills.follow_person import FollowPerson
        from mission_control.skills.move_arm import MoveArm
        from mission_control.skills.pick import Pick
        from mission_control.skills.place import Place
        from mission_control.skills.move_camera import MoveCamera
        from mission_control.skills.sim_text_hear import SimTextHear


        classes: list[type[Skill]] = [
            Hear,
            Speak,
            RegisterFace,
            RecognizeFaces,
            RecognizeObject,
            RecognizeEmptySeat,
            RecognizeObjectPosition,
            Spin,
            Point,
            GoToLocation,
            GoToPerson,
            RecognizeRelativePosition,
            # InitPose,
            # ManageSystem,
            RecognizePose,
            FollowPerson,
            MoveArm,
            Pick,
            Place,
            MoveCamera,
            SimTextHear,
        ]

        # instancia cada Skill e indexa por nome de classe
        self.skills = { cls.__name__: cls(skills_manager=self) for cls in classes }

    def get_skill_object(self, name: str) -> Skill:
        """Retorna a instância de Skill cujo nome é `name`."""
        if name not in self.skills:
            raise KeyError(f"Não existe skill chamada '{name}'")
        return self.skills[name]

    def get_all_skills_names_and_descriptions(self) -> tuple[list[str], list[str]]:
        """
        Retorna duas listas paralelas:
          - nomes das skills
          - descrições (campo `.description`) de cada skill
        """
        names = list(self.skills.keys())
        descriptions = [ skill.description for skill in self.skills.values() ]
        return names, descriptions

    def get_current_skill_name(self) -> str | None:
        """Nome da skill que está em execução (ou None)."""
        return self.current_skill_name

    def get_previous_skill_name(self) -> str | None:
        """Nome da última skill que terminou ou foi interrompida."""
        return self.previous_skill_name

    def execute(self, skill_name: str, *args, **kwargs) -> bool:
        """
        Executa um passo da skill `name`.
        - Na primeira chamada de uma skill, envia reset=True.
        - Retorna True quando a skill termina.
        """
        skill = self.get_skill_object(skill_name)

        # detecta troca de skill para reset automático
        reset = (self.current_skill_name != skill_name)
        if reset:
            # skill anterior interrompida
            if self.current_skill_name is not None:
                self.previous_skill_name = self.current_skill_name
            self.current_skill_name = skill_name

        # chama o método execute da própria Skill
        finished = skill.execute(reset, *args, **kwargs)
        if not finished:
            return False

        # skill terminou
        self.previous_skill_name = self.current_skill_name
        self.current_skill_name = None
        return True

    def execute_sub_skill(self, skill_name: str, reset: bool, *args, **kwargs) -> bool:
        """
        Executa um passo de uma sub-skill dentro de outra skill.
        - não altera current_skill_name
        - current_sub_skill_name reflete a sub-skill em execução
        """
        skill = self.get_skill_object(skill_name)
        self.current_sub_skill_name = skill_name
        return skill.execute(reset, *args, **kwargs)

    def is_ready(self, skill_name: str, *args) -> bool:
        """
        Consulta se a skill `name` está nas condições adequadas para começar.
        """
        skill = self.get_skill_object(skill_name)
        return skill.is_ready(*args)
