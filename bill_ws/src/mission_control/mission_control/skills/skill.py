from abc import ABC, abstractmethod

class Skill(ABC):
    """
    Interface base para habilidades (skills).
    Cada skill deve implementar:
      - execute(reset: bool, *args) -> bool
      - is_ready(*args) -> bool
      - description: str  (atributo ou propriedade)
    """
    def __init__(self, skills_manager):
        from mission_control.skills_manager import SkillsManager #type hinting
        from mission_control.mission_control_node import MissionControlNode #type hinting
        
        self.skills_manager: SkillsManager = skills_manager
        self.node: MissionControlNode = self.skills_manager.node
        self.logger = self.skills_manager.logger
        self.get_logger = lambda: self.logger

    @property
    @abstractmethod
    def description(self) -> str:
        """Descrição textual da skill."""
        raise NotImplementedError("Property 'description' precisa ser implementada na Skill.")

    @abstractmethod
    def execute(self, reset: bool, *args, **kwargs) -> bool:
        """
        Executa um passo da skill.

        Parameters
        ----------
        reset : bool
            Indica se é a primeira invocação desta skill (deve reiniciar estado interno).
        *args
            Argumentos específicos da skill.

        Returns
        -------
        finished : bool
            True se a skill finalizou sua execução.
        """
        raise NotImplementedError("Método 'execute' precisa ser implementado na Skill.")

    @abstractmethod
    def is_ready(self, *args) -> bool:
        """
        Verifica se as condições atuais permitem iniciar a skill.

        Returns
        -------
        ready : bool
        """
        raise NotImplementedError("Método 'is_ready' precisa ser implementado na Skill.")